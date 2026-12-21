"""Control Hub: aggregates LAN workers, routes manual commands and relays views."""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import json
import logging
import platform
import re
import socket
from collections import deque
from collections.abc import Callable
from contextlib import asynccontextmanager
from typing import Any

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect

from .. import __version__
from ..core.config import LoadedConfig, load_macros
from ..core.logger import setup_logging
from ..core.models import (
    CommandError,
    CommandRequest,
    CommandResponse,
    LogEntry,
    UpdateStatus,
    WorkerSummary,
    utcnow,
)
from ..core.secrets import resolve_secret
from ..updater.update_manager import UpdateManager
from .discovery import DiscoveryError, HubDiscoveryResponder
from .http_common import (
    WsViewer,
    add_public_routes,
    install_security_headers,
    make_api_auth,
    serve_ui_socket,
    verify_secret,
)
from .protocol import (
    ACCOUNT_ACTIONS,
    HUB_UPDATE_ACTIONS,
    WORKER_ACTIONS,
    ProtocolError,
    decode_frame,
    encode_frame,
)

_log = logging.getLogger("nightcamp.hub")
_WORKER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")


def _sanitize_text(value: Any, limit: int) -> str:
    return str(value if value is not None else "")[:limit]


class AgentConnection:
    """One authenticated worker WebSocket connection."""

    def __init__(self, hub: HubRuntime, websocket: WebSocket, worker_id: str, hello: dict[str, Any]) -> None:
        self.hub = hub
        self.websocket = websocket
        self.worker_id = worker_id
        self.name = _sanitize_text(hello.get("name") or worker_id, 80)
        self.version = _sanitize_text(hello.get("version"), 40)
        self.hostname = _sanitize_text(hello.get("hostname"), 100)
        self.platform = _sanitize_text(hello.get("platform"), 120)
        self.online = True
        self.last_seen = utcnow()
        self.accounts: list[dict[str, Any]] = []
        self.update: UpdateStatus | None = None
        self.conflicts: list[str] = []
        self._pending: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._counter = itertools.count(1)
        self._send_lock = asyncio.Lock()
        self._view_lock = asyncio.Lock()
        self._last_view_sent: dict[str, int] = {}
        self._sync_task: asyncio.Task[None] | None = None

    @property
    def account_ids(self) -> set[str]:
        return {
            account["id"]
            for account in self.accounts
            if isinstance(account, dict) and isinstance(account.get("id"), str)
        }

    async def send_json(self, message: dict[str, Any]) -> None:
        async with self._send_lock:
            await self.websocket.send_json(message)

    async def close(self, code: int = 1000) -> None:
        with contextlib.suppress(Exception):
            await self.websocket.close(code=code)

    def mark_offline(self, reason: str = "worker disconnected") -> None:
        self.online = False
        self.last_seen = utcnow()
        for future in list(self._pending.values()):
            if not future.done():
                future.set_exception(CommandError(reason))
        self._pending.clear()
        self._last_view_sent.clear()

    async def request(self, action: str, account_id: str | None = None, payload: dict[str, Any] | None = None) -> Any:
        """Send one command to this worker and await its correlated response."""

        if not self.online:
            raise CommandError(f"worker {self.name!r} ออฟไลน์อยู่")
        request_id = f"{self.worker_id}-{next(self._counter)}"
        loop = asyncio.get_running_loop()
        future: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._pending[request_id] = future
        timeout = self.hub.settings.network.request_timeout_seconds
        try:
            await self.send_json(
                {
                    "type": "command",
                    "request_id": request_id,
                    "action": action,
                    "account_id": account_id,
                    "payload": payload or {},
                }
            )
            try:
                response = await asyncio.wait_for(future, timeout=timeout)
            except TimeoutError as exc:
                raise CommandError(f"worker {self.name!r} ไม่ตอบกลับภายใน {timeout:.0f}s") from exc
        except CommandError:
            raise
        except Exception as exc:
            raise CommandError(f"ส่งคำสั่งไป worker {self.name!r} ไม่สำเร็จ: {type(exc).__name__}") from exc
        finally:
            self._pending.pop(request_id, None)
            if not future.done():
                future.cancel()
        if not isinstance(response, dict) or not response.get("ok"):
            error = response.get("error") if isinstance(response, dict) else "invalid response"
            raise CommandError(_sanitize_text(error or "worker command failed", 800))
        return response.get("data")

    def resolve_response(self, message: dict[str, Any]) -> None:
        request_id = message.get("request_id")
        if not isinstance(request_id, str):
            return
        future = self._pending.get(request_id)
        if future is not None and not future.done():
            future.set_result(message)

    def summary(self) -> dict[str, Any]:
        return WorkerSummary(
            worker_id=self.worker_id,
            name=self.name,
            online=self.online,
            version=self.version,
            hostname=self.hostname,
            platform=self.platform,
            last_seen=self.last_seen,
            account_count=len(self.accounts),
            update=self.update,
            conflicts=self.conflicts,
        ).model_dump(mode="json")


class HubRuntime:
    """In-memory Control Hub state — no game process runs on the hub machine."""

    def __init__(self, loaded: LoadedConfig) -> None:
        self.loaded = loaded
        self.settings = loaded.settings
        self.paths = loaded.paths
        self.version = __version__
        self.name = self.settings.network.name
        self.api_token = resolve_secret(self.settings.server.auth_token, self.paths.api_token_file)
        self.pairing_token = resolve_secret(
            self.settings.network.pairing_token, self.paths.pairing_token_file
        )
        self.quick_macros = load_macros(self.paths.macros_file).macros
        self.restart_requested = False
        self._restart_handler: Callable[[], None] | None = None
        self._agents: dict[str, AgentConnection] = {}
        self._account_owner: dict[str, AgentConnection] = {}
        self._account_snapshots: dict[str, dict[str, Any]] = {}
        self._ui_viewers: set[WsViewer] = set()
        self._subs: dict[str, dict[str, int]] = {}
        self._sub_viewers: dict[str, dict[str, WsViewer]] = {}
        self._logs: deque[LogEntry] = deque(maxlen=self.settings.runtime.max_log_entries)
        self._log_counter = itertools.count(1)
        self._dirty = asyncio.Event()
        self._tasks: list[asyncio.Task[Any]] = []
        self._started = False
        self._discovery: HubDiscoveryResponder | None = None
        self._conflict_warned: set[tuple[str, str]] = set()
        self._updater = UpdateManager(
            settings=self.settings.updater,
            current_version=self.version,
            state_dir=self.paths.update_state_dir,
            staging_dir=self.paths.update_staging_dir,
            backup_dir=self.paths.update_backup_dir,
            install_root=self.paths.install_root,
        )

    @property
    def updater(self) -> UpdateManager:
        return self._updater

    def set_restart_handler(self, handler: Callable[[], None]) -> None:
        self._restart_handler = handler

    # ------------------------------------------------------------------ lifecycle

    async def startup(self) -> None:
        if self._started:
            return
        self._started = True
        self._dirty = asyncio.Event()
        self._updater.confirm_healthy()
        if self.settings.network.discovery_enabled:
            responder = HubDiscoveryResponder(
                port=self.settings.network.discovery_port,
                hub_name=self.name,
                hub_port=self.settings.server.port,
                version=self.version,
            )
            try:
                await responder.start()
                self._discovery = responder
                _log.info("UDP discovery responder ทำงานที่ port %s", self.settings.network.discovery_port)
            except DiscoveryError as exc:
                _log.warning("%s — จะทำงานต่อโดยไม่ใช้ discovery (ใช้ hub_url แทนได้)", exc)
        self._tasks = [
            asyncio.create_task(self._broadcast_loop(), name="nightcamp-hub-broadcast"),
            asyncio.create_task(self._update_loop(), name="nightcamp-hub-updater"),
        ]
        _log.info("Nightcamp Assistant Hub พร้อมอยู่ที่ http://%s:%s", self.settings.server.host, self.settings.server.port)
        self._dirty.set()

    async def shutdown(self) -> None:
        if not self._started:
            return
        self._started = False
        tasks, self._tasks = self._tasks, []
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        responder, self._discovery = self._discovery, None
        if responder is not None:
            with contextlib.suppress(Exception):
                await responder.stop()
        for viewer in list(self._ui_viewers):
            viewer.closed = True
        self._ui_viewers.clear()
        agents, self._agents = list(self._agents.values()), {}
        for agent in agents:
            agent.mark_offline("hub shutting down")
            await agent.close(1001)
        self._account_owner.clear()
        self._account_snapshots.clear()

    async def _broadcast_loop(self) -> None:
        while True:
            try:
                await asyncio.wait_for(self._dirty.wait(), timeout=1.0)
            except TimeoutError:
                pass
            self._dirty.clear()
            self._broadcast_to_ui({"type": "snapshot", "data": self.snapshot()})

    async def _update_loop(self) -> None:
        cfg = self.settings.updater
        if not cfg.manifest_url:
            return
        first = True
        while True:
            try:
                if not first or cfg.check_on_startup:
                    status = await self._updater.check(force=False)
                    if status.available and cfg.auto_download and not status.downloaded:
                        await self._updater.download()
                    self._dirty.set()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                _log.warning("ตรวจ/ดาวน์โหลดอัปเดตของ Hub ล้มเหลว: %s", type(exc).__name__)
            first = False
            await asyncio.sleep(max(60.0, cfg.check_interval_minutes * 60.0))

    # ------------------------------------------------------------------ viewers

    def register_viewer(self, viewer: WsViewer) -> None:
        self._ui_viewers.add(viewer)
        viewer.enqueue_json({"type": "snapshot", "data": self.snapshot()})
        self._dirty.set()

    async def remove_viewer(self, viewer: WsViewer) -> None:
        self._ui_viewers.discard(viewer)
        for account_id in list(viewer.subscriptions):
            self._sub_viewers.get(account_id, {}).pop(viewer.id, None)
            self._subs.get(account_id, {}).pop(viewer.id, None)
            viewer.subscriptions.discard(account_id)
            await self._apply_account_view(account_id)
        self._dirty.set()

    async def handle_ui_message(self, viewer: WsViewer, message: dict[str, Any]) -> None:
        msg_type = message.get("type")
        if msg_type == "view":
            account_id = message.get("account_id")
            if not isinstance(account_id, str):
                raise CommandError("view ต้องมี account_id")
            await self._set_subscription(viewer, account_id, bool(message.get("enabled", False)), message.get("fps"))
            return
        if msg_type == "request_snapshot":
            viewer.enqueue_json({"type": "snapshot", "data": self.snapshot()})
            return
        if msg_type == "ping":
            viewer.enqueue_json({"type": "pong", "ts": utcnow().isoformat()})
            return
        raise CommandError(f"ไม่รู้จักข้อความ UI type={msg_type!r}")

    async def _set_subscription(self, viewer: WsViewer, account_id: str, enabled: bool, fps_value: Any) -> None:
        if account_id not in self._account_snapshots:
            raise CommandError(f"ไม่พบบัญชี {account_id!r} บน Hub")
        subs = self._subs.setdefault(account_id, {})
        viewers = self._sub_viewers.setdefault(account_id, {})
        if enabled:
            try:
                fps = int(fps_value if fps_value is not None else self.settings.screencast.default_fps)
            except (TypeError, ValueError):
                fps = self.settings.screencast.default_fps
            subs[viewer.id] = max(2, min(fps, self.settings.screencast.max_fps))
            viewers[viewer.id] = viewer
            viewer.subscriptions.add(account_id)
        else:
            subs.pop(viewer.id, None)
            viewers.pop(viewer.id, None)
            viewer.subscriptions.discard(account_id)
        self._dirty.set()
        await self._apply_account_view(account_id)

    async def _apply_account_view(self, account_id: str) -> None:
        conn = self._account_owner.get(account_id)
        if conn is None or not conn.online:
            return
        desired = max(self._subs.get(account_id, {}).values(), default=0)
        await self._request_view_fps(conn, account_id, desired)

    async def _request_view_fps(self, conn: AgentConnection, account_id: str, fps: int) -> None:
        if not conn.online or conn is not self._account_owner.get(account_id):
            return
        async with conn._view_lock:
            if conn._last_view_sent.get(account_id) == fps:
                return
            try:
                await conn.request("set_view", account_id, {"fps": fps})
                conn._last_view_sent[account_id] = fps
            except CommandError as exc:
                _log.debug("ส่ง set_view(%s,%s) ไม่สำเร็จ: %s", account_id, fps, exc)
                conn._last_view_sent.pop(account_id, None)

    def _schedule_view_sync(self, conn: AgentConnection) -> None:
        if conn._sync_task is None or conn._sync_task.done():
            conn._sync_task = asyncio.create_task(self._sync_worker_views(conn))

    async def _sync_worker_views(self, conn: AgentConnection) -> None:
        await asyncio.sleep(0.2)
        if not conn.online or self._agents.get(conn.worker_id) is not conn:
            return
        for account_id in list(conn.account_ids):
            if self._account_owner.get(account_id) is not conn:
                continue
            desired = max(self._subs.get(account_id, {}).values(), default=0)
            await self._request_view_fps(conn, account_id, desired)

    # ------------------------------------------------------------------ agent lifecycle/messages

    async def register_agent(self, conn: AgentConnection) -> None:
        old = self._agents.get(conn.worker_id)
        self._agents[conn.worker_id] = conn
        if old is not None and old is not conn:
            old.mark_offline("worker connection ถูกแทนที่ด้วย connection ใหม่")
            with contextlib.suppress(Exception):
                await old.close(4409)
        _log.info("worker เชื่อมต่อ: %s (%s) id=%s version=%s", conn.name, conn.hostname, conn.worker_id, conn.version)
        self._dirty.set()
        await conn.send_json({"type": "hello_ack", "version": self.version, "ts": utcnow().isoformat()})

    async def unregister_agent(self, conn: AgentConnection) -> None:
        conn.mark_offline("worker disconnected")
        if self._agents.get(conn.worker_id) is conn:
            _log.info("worker หลุด: %s (%s)", conn.name, conn.worker_id)
            self._rebuild_accounts()
        self._dirty.set()

    async def handle_agent_text(self, conn: AgentConnection, raw: str | bytes) -> None:
        conn.last_seen = utcnow()
        try:
            message = json.loads(raw)
        except (TypeError, ValueError):
            return
        if not isinstance(message, dict):
            return
        msg_type = message.get("type")
        if msg_type == "response":
            conn.resolve_response(message)
        elif msg_type == "snapshot":
            self.update_worker_snapshot(conn, message.get("data"))
        elif msg_type == "log":
            self.ingest_log(conn, message.get("data"))
        elif msg_type == "broadcast":
            data = message.get("data")
            if isinstance(data, dict):
                self._broadcast_to_ui({"type": "broadcast", "data": data})
        elif msg_type == "ping":
            with contextlib.suppress(Exception):
                await conn.send_json({"type": "pong", "ts": utcnow().isoformat()})

    async def handle_agent_binary(self, conn: AgentConnection, data: bytes) -> None:
        conn.last_seen = utcnow()
        try:
            header, frame = decode_frame(data)
        except ProtocolError:
            return
        account_id = header.get("account_id")
        if not isinstance(account_id, str):
            return
        owner = self._account_owner.get(account_id)
        if owner is not conn or not conn.online:
            return
        relay = encode_frame(
            {
                "t": "frame",
                "account_id": account_id,
                "ts": header.get("ts"),
                "width": header.get("width"),
                "height": header.get("height"),
                "format": header.get("format", "jpeg"),
            },
            frame,
        )
        for viewer in list(self._sub_viewers.get(account_id, {}).values()):
            viewer.enqueue_binary(relay)

    def update_worker_snapshot(self, conn: AgentConnection, data: Any) -> None:
        if not isinstance(data, dict) or self._agents.get(conn.worker_id) is not conn:
            return
        accounts = data.get("accounts")
        if not isinstance(accounts, list):
            return
        conn.accounts = [
            account
            for account in accounts
            if isinstance(account, dict) and isinstance(account.get("id"), str) and len(account["id"]) <= 32
        ]
        raw_update = data.get("update")
        if isinstance(raw_update, dict):
            try:
                conn.update = UpdateStatus.model_validate(raw_update)
            except Exception:
                pass
        node = data.get("node")
        if isinstance(node, dict):
            conn.name = _sanitize_text(node.get("name") or conn.name, 80)
            conn.hostname = _sanitize_text(node.get("hostname") or conn.hostname, 100)
        conn.last_seen = utcnow()
        self._rebuild_accounts()
        self._dirty.set()
        self._schedule_view_sync(conn)

    def ingest_log(self, conn: AgentConnection, raw: Any) -> None:
        if not isinstance(raw, dict) or self._agents.get(conn.worker_id) is not conn:
            return
        account_id = raw.get("account_id")
        if not isinstance(account_id, str) or not account_id:
            account_id = None
        level = _sanitize_text(raw.get("level") or "INFO", 16).upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            level = "INFO"
        entry = LogEntry(
            id=next(self._log_counter),
            ts=utcnow(),
            level=level,
            account_id=account_id,
            source=_sanitize_text(raw.get("source") or "worker", 24),
            message=_sanitize_text(raw.get("message"), 1000),
        )
        self._logs.append(entry)
        self._broadcast_to_ui({"type": "log", "data": entry.model_dump(mode="json")})

    def _rebuild_accounts(self) -> None:
        owner: dict[str, AgentConnection] = {}
        snapshots: dict[str, dict[str, Any]] = {}
        conflicts: dict[str, list[str]] = {worker_id: [] for worker_id in self._agents}
        for conn in self._agents.values():
            if not conn.online:
                continue
            for raw in conn.accounts:
                account_id = raw.get("id")
                if not isinstance(account_id, str):
                    continue
                if account_id in snapshots:
                    conflicts[conn.worker_id].append(account_id)
                    pair = (conn.worker_id, account_id)
                    if pair not in self._conflict_warned:
                        self._conflict_warned.add(pair)
                        _log.error(
                            "account id ซ้ำใน Hub: %s มีอยู่ใน worker %s และ %s — worker หลังจะไม่ถูก route",
                            account_id,
                            owner[account_id].worker_id,
                            conn.worker_id,
                        )
                    continue
                snapshot = dict(raw)
                snapshot["worker_id"] = conn.worker_id
                snapshot["worker_name"] = conn.name
                snapshot["worker_online"] = True
                owner[account_id] = conn
                snapshots[account_id] = snapshot
        for conn in self._agents.values():
            if conn.online:
                continue
            for raw in conn.accounts:
                account_id = raw.get("id")
                if not isinstance(account_id, str) or account_id in snapshots:
                    continue
                snapshot = dict(raw)
                snapshot["worker_id"] = conn.worker_id
                snapshot["worker_name"] = conn.name
                snapshot["worker_online"] = False
                snapshot["viewers"] = 0
                snapshot["view_fps"] = 0
                owner[account_id] = conn
                snapshots[account_id] = snapshot
        for conn in self._agents.values():
            conn.conflicts = conflicts.get(conn.worker_id, [])
            conn._last_view_sent = {
                account_id: fps
                for account_id, fps in conn._last_view_sent.items()
                if account_id in conn.account_ids
            }
        self._account_owner = owner
        self._account_snapshots = snapshots
        for account_id in list(self._subs):
            if account_id not in snapshots:
                self._subs.pop(account_id, None)
                self._sub_viewers.pop(account_id, None)

    # ------------------------------------------------------------------ snapshot / logs

    def snapshot(self) -> dict[str, Any]:
        accounts: list[dict[str, Any]] = []
        for account_id, raw in self._account_snapshots.items():
            conn = self._account_owner.get(account_id)
            snapshot = dict(raw)
            subs = self._subs.get(account_id, {})
            snapshot["viewers"] = len(subs)
            snapshot["view_fps"] = max(subs.values()) if subs and conn is not None and conn.online else 0
            snapshot["worker_online"] = bool(conn is not None and conn.online)
            accounts.append(snapshot)
        workers = [conn.summary() for conn in self._agents.values()]
        return {
            "version": self.version,
            "mode": "hub",
            "generated_at": utcnow().isoformat(),
            "node": {
                "worker_id": "hub",
                "name": self.name,
                "version": self.version,
                "hostname": socket.gethostname(),
                "platform": platform.platform()[:100],
                "online": True,
            },
            "accounts": accounts,
            "workers": workers,
            "quick_macros": [macro.model_dump(mode="json") for macro in self.quick_macros],
            "update": self._updater.status().model_dump(mode="json"),
            "limits": {
                "max_view_fps": self.settings.screencast.max_fps,
                "default_view_fps": self.settings.screencast.default_fps,
            },
        }

    def _broadcast_to_ui(self, message: dict[str, Any]) -> None:
        for viewer in list(self._ui_viewers):
            viewer.enqueue_json(message)

    def get_logs(self, limit: int) -> list[dict[str, Any]]:
        return [entry.model_dump(mode="json") for entry in list(self._logs)[-limit:]]

    # ------------------------------------------------------------------ update commands

    async def _update_action(self, kind: str) -> Any:
        try:
            if kind == "check":
                status = await self._updater.check(force=True)
            elif kind == "download":
                status = await self._updater.download()
            elif kind == "apply":
                status = await self._updater.request_apply()
                if self._restart_handler is None:
                    raise CommandError("ต้องเริ่ม Hub ผ่าน `python launcher.py serve` เพื่อติดตั้งอัปเดตและรีสตาร์ตได้")
                self.restart_requested = True
                asyncio.get_running_loop().call_later(0.7, self._call_restart_handler)
                return {"scheduled": True, "version": status.latest_version, "state": status.state}
            else:
                raise CommandError("unknown update action")
        except CommandError:
            raise
        except Exception as exc:
            raise CommandError(f"จัดการอัปเดตไม่สำเร็จ: {str(exc)[:300]}") from exc
        self._dirty.set()
        return status.model_dump(mode="json")

    def _call_restart_handler(self) -> None:
        try:
            if self._restart_handler is not None:
                self._restart_handler()
        except Exception as exc:
            _log.warning("เรียก restart handler ไม่สำเร็จ: %s", type(exc).__name__)

    # ------------------------------------------------------------------ broadcast routing across workers

    def _accounts_for_target(self, target: Any) -> list[str]:
        if not isinstance(target, dict):
            raise CommandError("target ต้องเป็น object")
        target_type = target.get("type")
        if target_type == "accounts":
            raw_ids = target.get("account_ids")
            if not isinstance(raw_ids, list) or any(not isinstance(item, str) for item in raw_ids):
                raise CommandError("target.type=accounts ต้องมี account_ids เป็น list")
            return [account_id for account_id in raw_ids if account_id in self._account_snapshots]
        if target_type in {"focused", "account"}:
            account_id = target.get("account_id")
            if not isinstance(account_id, str) or account_id not in self._account_snapshots:
                raise CommandError(f"ไม่พบบัญชี {account_id!r} บน Hub")
            owner = self._account_owner.get(account_id)
            if owner is None or not owner.online:
                raise CommandError("worker ของบัญชีนี้ขาดการเชื่อมต่อ")
            return [account_id]

        def available(account_id: str) -> bool:
            owner = self._account_owner.get(account_id)
            snapshot = self._account_snapshots[account_id]
            return owner is not None and owner.online and snapshot.get("lifecycle", "offline") != "offline"

        if target_type == "tag":
            tag = target.get("tag")
            if not isinstance(tag, str) or not tag:
                raise CommandError("target.type=tag ต้องมี tag")
            return [
                account_id
                for account_id, snapshot in self._account_snapshots.items()
                if available(account_id) and tag in (snapshot.get("tags") or [])
            ]
        if target_type == "all_online":
            return [
                account_id
                for account_id, snapshot in self._account_snapshots.items()
                if available(account_id) and snapshot.get("state") == "ONLINE"
            ]
        if target_type == "all_visible":
            return [
                account_id
                for account_id, snapshot in self._account_snapshots.items()
                if available(account_id) and int(snapshot.get("viewers") or 0) > 0
            ]
        raise CommandError(f"ไม่รู้จัก target type: {target_type!r}")

    async def _route_broadcast(self, payload: dict[str, Any]) -> dict[str, Any]:
        target = payload.get("target")
        account_ids = self._accounts_for_target(target)
        if not account_ids:
            raise CommandError("ไม่พบบัญชีเป้าหมายที่พร้อมรับ input (ตรวจสถานะออนไลน์/การ์ดที่มองเห็น)")
        # Validate the rest locally so obviously invalid requests fail once, not per worker.
        if payload.get("kind") not in {"key", "click", "move", "macro"}:
            raise CommandError("kind ต้องเป็น key | click | move | macro")
        grouped: dict[AgentConnection, list[str]] = {}
        for account_id in account_ids:
            owner = self._account_owner.get(account_id)
            if owner is not None and owner.online:
                grouped.setdefault(owner, []).append(account_id)
        jobs: list[dict[str, Any]] = []
        errors: list[str] = []
        for conn, ids in grouped.items():
            forwarded = dict(payload)
            forwarded["target"] = {"type": "accounts", "account_ids": ids}
            try:
                result = await conn.request("broadcast", None, forwarded)
                jobs.append({"worker_id": conn.worker_id, "target_count": len(ids), **(result if isinstance(result, dict) else {})})
            except CommandError as exc:
                errors.append(f"{conn.name}: {exc}")
        if not jobs:
            raise CommandError(errors[0] if errors else "ไม่สามารถส่งคำสั่งไป worker ได้")
        return {"target_count": sum(len(ids) for ids in grouped.values()), "jobs": jobs, "errors": errors}

    async def _route_reload_accounts(self, worker_id: str | None, payload: dict[str, Any]) -> dict[str, Any]:
        if worker_id is not None:
            conn = self._agents.get(worker_id)
            if conn is None:
                raise CommandError(f"ไม่พบ worker {worker_id!r}")
            if not conn.online:
                raise CommandError(f"worker {conn.name!r} ออฟไลน์อยู่")
            return {"workers": [{"worker_id": worker_id, "result": await conn.request("reload_accounts", None, payload)}]}
        online = [conn for conn in self._agents.values() if conn.online]
        if not online:
            raise CommandError("ยังไม่มี worker ออนไลน์ให้โหลด accounts")
        results: list[dict[str, Any]] = []
        errors: list[str] = []
        for conn in online:
            try:
                results.append({"worker_id": conn.worker_id, "result": await conn.request("reload_accounts", None, payload)})
            except CommandError as exc:
                errors.append(f"{conn.name}: {exc}")
        if not results and errors:
            raise CommandError(errors[0])
        return {"workers": results, "errors": errors}

    # ------------------------------------------------------------------ command dispatch

    async def dispatch_command(
        self,
        action: str,
        account_id: str | None = None,
        payload: dict[str, Any] | None = None,
        *,
        worker_id: str | None = None,
    ) -> Any:
        payload = payload or {}
        if action in HUB_UPDATE_ACTIONS:
            return await self._update_action(action.removeprefix("hub_").removesuffix("_update"))
        if action == "broadcast":
            return await self._route_broadcast(payload)
        if action == "reload_accounts":
            return await self._route_reload_accounts(worker_id, payload)
        if action in WORKER_ACTIONS:
            if not worker_id:
                raise CommandError(f"action {action!r} ต้องระบุ worker_id (เลือก Worker ปลายทาง)")
            conn = self._agents.get(worker_id)
            if conn is None:
                raise CommandError(f"ไม่พบ worker {worker_id!r}")
            if not conn.online:
                raise CommandError(f"worker {conn.name!r} ออฟไลน์อยู่")
            return await conn.request(action, None, payload)
        if action in ACCOUNT_ACTIONS:
            if not account_id:
                raise CommandError("ต้องระบุ account_id")
            owner = self._account_owner.get(account_id)
            if owner is None:
                raise CommandError(f"ไม่พบบัญชี {account_id!r} ในระบบ")
            if worker_id is not None and owner.worker_id != worker_id:
                raise CommandError(f"บัญชี {account_id!r} ไม่ได้อยู่บน worker {worker_id!r}")
            if not owner.online:
                raise CommandError(f"worker {owner.name!r} ของบัญชีนี้ขาดการเชื่อมต่อ")
            return await owner.request(action, account_id, payload)
        raise CommandError(f"ไม่รู้จักคำสั่ง: {action!r}")


def create_hub_app(runtime: HubRuntime) -> FastAPI:
    """Create the Hub FastAPI app (dashboard, REST gateway, UI WS and agent WS)."""

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await runtime.startup()
        try:
            yield
        finally:
            await runtime.shutdown()

    app = FastAPI(title="Nightcamp Assistant Hub", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    install_security_headers(app)
    add_public_routes(app, version=runtime.version, health_extra=lambda: {"mode": "hub"})
    auth = make_api_auth(runtime.api_token)

    @app.get("/api/auth/verify")
    async def verify(_: None = Depends(auth)) -> dict[str, Any]:
        return {"ok": True, "mode": "hub", "version": runtime.version, "name": runtime.name}

    @app.get("/api/snapshot")
    async def snapshot(_: None = Depends(auth)) -> dict[str, Any]:
        return runtime.snapshot()

    @app.get("/api/logs")
    async def logs(limit: int = Query(200, ge=1, le=500), _: None = Depends(auth)) -> list[dict[str, Any]]:
        return runtime.get_logs(limit)

    @app.post("/api/command", response_model=CommandResponse)
    async def command(request: CommandRequest, _: None = Depends(auth)) -> CommandResponse:
        try:
            data = await runtime.dispatch_command(
                request.action,
                request.account_id,
                request.payload,
                worker_id=request.worker_id,
            )
        except CommandError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            _log.exception("Hub command ล้มเหลว")
            raise HTTPException(status_code=500, detail=f"internal error: {type(exc).__name__}") from exc
        return CommandResponse(ok=True, data=data)

    @app.websocket("/ws/ui")
    async def ws_ui(websocket: WebSocket) -> None:
        await serve_ui_socket(
            websocket,
            expected_token=runtime.api_token,
            on_connect=runtime.register_viewer,
            on_message=runtime.handle_ui_message,
            on_disconnect=runtime.remove_viewer,
            meta={"mode": "hub", "version": runtime.version},
        )

    @app.websocket("/ws/agent")
    async def ws_agent(websocket: WebSocket) -> None:
        await websocket.accept()
        conn: AgentConnection | None = None
        try:
            try:
                hello = await asyncio.wait_for(websocket.receive_json(), timeout=8.0)
            except (TimeoutError, WebSocketDisconnect, ValueError, RuntimeError):
                with contextlib.suppress(Exception):
                    await websocket.close(code=4408)
                return
            if not isinstance(hello, dict) or hello.get("type") != "hello":
                with contextlib.suppress(Exception):
                    await websocket.send_json({"type": "error", "error": "hello required"})
                    await websocket.close(code=4400)
                return
            if not verify_secret(hello.get("token") if isinstance(hello.get("token"), str) else None, runtime.pairing_token):
                with contextlib.suppress(Exception):
                    await websocket.send_json({"type": "error", "error": "pairing token ไม่ถูกต้อง"})
                    await websocket.close(code=4401)
                return
            worker_id = hello.get("worker_id")
            if not isinstance(worker_id, str) or not _WORKER_ID_RE.fullmatch(worker_id):
                with contextlib.suppress(Exception):
                    await websocket.send_json({"type": "error", "error": "worker_id ไม่ถูกต้อง"})
                    await websocket.close(code=4400)
                return
            conn = AgentConnection(runtime, websocket, worker_id, hello)
            await runtime.register_agent(conn)
            while True:
                raw_message = await websocket.receive()
                if raw_message.get("type") == "websocket.disconnect":
                    break
                if raw_message.get("text") is not None:
                    await runtime.handle_agent_text(conn, raw_message["text"])
                elif raw_message.get("bytes") is not None:
                    await runtime.handle_agent_binary(conn, raw_message["bytes"])
        except WebSocketDisconnect:
            pass
        except Exception as exc:
            _log.debug("agent websocket จบลง: %s", type(exc).__name__)
        finally:
            if conn is not None:
                await runtime.unregister_agent(conn)
            with contextlib.suppress(Exception):
                await websocket.close()

    return app


def _make_restart_handler(server: uvicorn.Server) -> Callable[[], None]:
    def request_shutdown() -> None:
        server.should_exit = True

    return request_shutdown


async def serve_hub(loaded: LoadedConfig) -> int:
    """Run the hub under uvicorn; returns 75 when an update restart was requested."""

    setup_logging(loaded.settings.logging, loaded.paths.logs_dir)
    runtime = HubRuntime(loaded)
    app = create_hub_app(runtime)
    config = uvicorn.Config(
        app,
        host=loaded.settings.server.host,
        port=loaded.settings.server.port,
        log_level=loaded.settings.logging.level.lower(),
        access_log=False,
        lifespan="on",
        timeout_graceful_shutdown=8,
    )
    server = uvicorn.Server(config)
    runtime.set_restart_handler(_make_restart_handler(server))
    await server.serve()
    return 75 if runtime.restart_requested else 0


__all__ = ["AgentConnection", "HubRuntime", "create_hub_app", "serve_hub"]
