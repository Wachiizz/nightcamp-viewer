"""Worker runtime + local Control UI API (standalone or LAN worker mode)."""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import logging
import platform
import re
import socket
import uuid
from collections import deque
from collections.abc import Callable
from contextlib import asynccontextmanager
from typing import Any

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Query, WebSocket
from pydantic import ValidationError

from .. import __version__
from ..browser.input_broadcaster import InputBroadcaster
from ..browser.profile_manager import (
    AccountSession,
    ProfileManager,
)
from ..core.accounts import AccountStore, AccountStoreError
from ..core.config import (
    AccountConfig,
    ConfigError,
    LoadedConfig,
    load_macros,
    load_selectors,
)
from ..core.logger import setup_logging
from ..core.models import (
    STATE_LABELS,
    AccountState,
    BroadcastError,
    CommandError,
    CommandRequest,
    CommandResponse,
    LogEntry,
    utcnow,
)
from ..core.secrets import atomic_write_text, resolve_secret
from ..core.vault import Credential, CredentialVault, VaultError
from ..updater.update_manager import UpdateManager
from .agent_client import AgentClient
from .http_common import (
    WsViewer,
    add_public_routes,
    install_security_headers,
    make_api_auth,
    serve_ui_socket,
)
from .protocol import WORKER_ACTIONS, ProtocolError, encode_frame

_log = logging.getLogger("nightcamp.runtime")
_LEVELS = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}
_ACCOUNT_ACTIONS = frozenset(
    {"start_account", "stop_account", "restart_account", "update_account", "delete_account"}
)


def _load_or_create_worker_id(path) -> str:
    try:
        existing = path.read_text(encoding="utf-8").strip()
    except OSError:
        existing = ""
    if existing and 8 <= len(existing) <= 64 and all(ch.isalnum() or ch in "-_" for ch in existing):
        return existing
    value = uuid.uuid4().hex
    atomic_write_text(path, value + "\n")
    return value


def _validation_message(exc: ValidationError, prefix: str) -> str:
    first = exc.errors(include_url=False)[0]
    location = ".".join(str(part) for part in first.get("loc", ())) or "<root>"
    return f"{prefix}ที่ {location}: {first.get('msg', 'invalid value')}"


def _tags_from_payload(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(item) for item in raw]
    if isinstance(raw, str):
        return [part.strip() for part in re.split(r"[,|;]", raw) if part.strip()]
    return []


class WorkerRuntime:
    """Owns account sessions, browser profiles, vault, broadcast queue and updater."""

    def __init__(self, loaded: LoadedConfig) -> None:
        self.loaded = loaded
        self.settings = loaded.settings
        self.paths = loaded.paths
        self.version = __version__
        self.mode = "worker" if self.settings.network.mode == "worker" else "standalone"
        self.worker_id = _load_or_create_worker_id(self.paths.worker_id_file)
        self.worker_name = self.settings.network.name
        self.api_token = resolve_secret(self.settings.server.auth_token, self.paths.api_token_file)
        self.pairing_token = self.settings.network.pairing_token.strip()
        self._dirty = asyncio.Event()
        self._log_counter = itertools.count(1)
        self._logs: deque[LogEntry] = deque(maxlen=self.settings.runtime.max_log_entries)
        self._viewers: set[WsViewer] = set()
        self._local_demand: dict[str, dict[str, int]] = {}
        self._external_view_fps: dict[str, int] = {}
        self._tasks: list[asyncio.Task[Any]] = []
        self._started = False
        self._session_lock = asyncio.Lock()
        self._restart_handler: Callable[[], None] | None = None
        self.restart_requested = False
        self._agent: AgentClient | None = None
        self.event_sink: Callable[[dict[str, Any] | bytes], None] | None = None
        self._last_update_notice: str | None = None

        self.vault = CredentialVault(
            self.paths.vault_db,
            self.paths.vault_key,
            key_env=self.settings.vault.key_env,
        )
        try:
            self.store = AccountStore(self.paths.accounts_file, self.vault)
            self.macros = load_macros(self.paths.macros_file)
            self.selectors = load_selectors(self.paths.selectors_file)
        except (AccountStoreError, ConfigError) as exc:
            self.vault.close()
            raise ConfigError(str(exc)) from exc

        self.manager = ProfileManager(self.settings, self.paths.profiles_dir)
        self.manager.on_profile_lost = self._handle_profile_lost
        self.sessions: dict[str, AccountSession] = {}
        for account in self.store.list_accounts():
            self._create_session(account)
        self.broadcaster = InputBroadcaster(
            settings=self.settings.input,
            macros=self.macros,
            sessions=lambda: self.sessions,
            log_callback=self.emit_log,
            event_callback=self._emit_json,
            on_change=self._mark_dirty,
        )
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

    def _mark_dirty(self) -> None:
        self._dirty.set()

    # ------------------------------------------------------------------ session construction/helpers

    def _create_session(self, account: AccountConfig) -> AccountSession:
        session = AccountSession(
            account,
            self.manager,
            self.vault,
            self.settings,
            self.selectors,
            log_callback=self.emit_log,
            frame_callback=self._on_frame,
            on_change=self._mark_dirty,
        )
        self.sessions[account.id] = session
        self._local_demand.setdefault(account.id, {})
        self._external_view_fps.setdefault(account.id, 0)
        return session

    def _handle_profile_lost(self, account_id: str, crashed: bool) -> None:
        session = self.sessions.get(account_id)
        if session is not None:
            session.handle_profile_lost(crashed)
        self._dirty.set()

    # ------------------------------------------------------------------ logs / events

    def emit_log(
        self,
        account_id: str | None,
        level: str,
        message: str,
        source: str = "runtime",
    ) -> None:
        safe_level = level.upper()
        if safe_level not in _LEVELS:
            safe_level = "INFO"
        entry = LogEntry(
            id=next(self._log_counter),
            ts=utcnow(),
            level=safe_level,
            account_id=account_id,
            source=str(source)[:32],
            message=str(message)[:1000],
        )
        self._logs.append(entry)
        _log.log(_LEVELS[safe_level], "[%s] %s", account_id or "-", entry.message)
        self._emit_json({"type": "log", "data": entry.model_dump(mode="json")})
        self._dirty.set()

    def _emit_json(self, message: dict[str, Any]) -> None:
        for viewer in list(self._viewers):
            viewer.enqueue_json(message)
        sink = self.event_sink
        if sink is not None:
            try:
                sink(message)
            except Exception as exc:
                _log.debug("event_sink(json) ล้มเหลว: %s", type(exc).__name__)

    def _on_frame(self, account_id: str, data: bytes, metadata: dict[str, Any]) -> None:
        header = {
            "t": "frame",
            "account_id": account_id,
            "ts": metadata.get("ts"),
            "width": metadata.get("width"),
            "height": metadata.get("height"),
            "format": metadata.get("format", "jpeg"),
        }
        try:
            packet = encode_frame(header, data)
        except ProtocolError:
            return
        for viewer in list(self._viewers):
            if account_id in viewer.subscriptions:
                viewer.enqueue_binary(packet)
        sink = self.event_sink
        if sink is not None:
            try:
                sink(packet)
            except Exception as exc:
                _log.debug("event_sink(binary) ล้มเหลว: %s", type(exc).__name__)

    def get_logs(self, limit: int) -> list[dict[str, Any]]:
        return [entry.model_dump(mode="json") for entry in list(self._logs)[-limit:]]

    # ------------------------------------------------------------------ lifecycle

    async def startup(self) -> None:
        if self._started:
            return
        self._started = True
        self._dirty = asyncio.Event()
        self._updater.confirm_healthy()
        await self.broadcaster.start()
        self._tasks = [
            asyncio.create_task(self._broadcast_loop(), name="nightcamp-worker-broadcast"),
            asyncio.create_task(self._telemetry_loop(), name="nightcamp-worker-telemetry"),
            asyncio.create_task(self._update_loop(), name="nightcamp-worker-updater"),
        ]
        if self.mode == "worker":
            self._agent = AgentClient(
                settings=self.settings.network,
                runtime=self,
                pairing_token=self.pairing_token,
            )
            self.event_sink = self._agent.enqueue_event
            await self._agent.start()
        _log.info(
            "Worker %s (%s) พร้อม — mode=%s, accounts=%d, API=http://%s:%s",
            self.worker_name,
            self.worker_id[:8],
            self.mode,
            len(self.sessions),
            self.settings.server.host,
            self.settings.server.port,
        )
        self._dirty.set()

    async def shutdown(self) -> None:
        if not self._started:
            return
        self._started = False
        agent, self._agent = self._agent, None
        if agent is not None:
            with contextlib.suppress(Exception):
                await agent.stop()
        self.event_sink = None
        tasks, self._tasks = self._tasks, []
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        with contextlib.suppress(Exception):
            await self.broadcaster.stop()
        for viewer in list(self._viewers):
            viewer.closed = True
            viewer.enqueue_json({"type": "error", "error": "worker กำลังปิด"})
        if self.sessions:
            await asyncio.gather(*(session.stop() for session in list(self.sessions.values())), return_exceptions=True)
        await self.manager.shutdown()
        with contextlib.suppress(Exception):
            self.vault.close()

    # ------------------------------------------------------------------ snapshot / viewer demand

    def snapshot(self) -> dict[str, Any]:
        accounts: list[dict[str, Any]] = []
        for session in self.sessions.values():
            accounts.append(session.to_snapshot(worker_id=self.worker_id, worker_name=self.worker_name).model_dump(mode="json"))
        quick_macros = [macro.model_dump(mode="json") for macro in self.macros.macros]
        return {
            "version": self.version,
            "mode": self.mode,
            "generated_at": utcnow().isoformat(),
            "node": {
                "worker_id": self.worker_id,
                "name": self.worker_name,
                "version": self.version,
                "hostname": socket.gethostname(),
                "platform": platform.platform()[:100],
                "online": True,
            },
            "accounts": accounts,
            "workers": [],
            "quick_macros": quick_macros,
            "update": self._updater.status().model_dump(mode="json"),
            "limits": {
                "max_view_fps": self.settings.screencast.max_fps,
                "default_view_fps": self.settings.screencast.default_fps,
            },
        }

    def register_viewer(self, viewer: WsViewer) -> None:
        self._viewers.add(viewer)
        viewer.enqueue_json({"type": "snapshot", "data": self.snapshot()})
        self._dirty.set()

    async def remove_viewer(self, viewer: WsViewer) -> None:
        self._viewers.discard(viewer)
        for account_id in list(viewer.subscriptions):
            self._local_demand.get(account_id, {}).pop(viewer.id, None)
            viewer.subscriptions.discard(account_id)
            await self._apply_view_fps(account_id)
        self._dirty.set()

    async def handle_ui_message(self, viewer: WsViewer, message: dict[str, Any]) -> None:
        msg_type = message.get("type")
        if msg_type == "view":
            account_id = message.get("account_id")
            if not isinstance(account_id, str) or account_id not in self.sessions:
                raise CommandError(f"ไม่พบบัญชี {account_id!r}")
            await self._set_local_view(viewer, account_id, bool(message.get("enabled", False)), message.get("fps"))
            return
        if msg_type == "request_snapshot":
            viewer.enqueue_json({"type": "snapshot", "data": self.snapshot()})
            return
        if msg_type == "ping":
            viewer.enqueue_json({"type": "pong", "ts": utcnow().isoformat()})
            return
        raise CommandError(f"ไม่รู้จักข้อความ UI type={msg_type!r}")

    async def _set_local_view(self, viewer: WsViewer, account_id: str, enabled: bool, fps_value: Any) -> None:
        if account_id not in self.sessions:
            raise CommandError(f"ไม่พบบัญชี {account_id!r}")
        demand = self._local_demand.setdefault(account_id, {})
        if not enabled:
            demand.pop(viewer.id, None)
            viewer.subscriptions.discard(account_id)
        else:
            try:
                fps = int(fps_value if fps_value is not None else self.settings.screencast.default_fps)
            except (TypeError, ValueError):
                fps = self.settings.screencast.default_fps
            fps = max(2, min(fps, self.settings.screencast.max_fps))
            demand[viewer.id] = fps
            viewer.subscriptions.add(account_id)
        await self._apply_view_fps(account_id)
        self._dirty.set()

    async def _apply_view_fps(self, account_id: str) -> None:
        session = self.sessions.get(account_id)
        if session is None:
            return
        local = self._local_demand.get(account_id, {})
        local_max = max(local.values(), default=0)
        external = int(self._external_view_fps.get(account_id, 0))
        session.viewers = len(local) + (1 if external > 0 else 0)
        await session.set_view_fps(max(local_max, external))
        self._dirty.set()

    # ------------------------------------------------------------------ background loops

    async def _broadcast_loop(self) -> None:
        while True:
            try:
                await asyncio.wait_for(self._dirty.wait(), timeout=1.0)
            except TimeoutError:
                pass
            self._dirty.clear()
            self._emit_json({"type": "snapshot", "data": self.snapshot()})

    async def _telemetry_loop(self) -> None:
        interval = self.settings.runtime.telemetry_interval_seconds
        while True:
            await asyncio.sleep(interval)
            try:
                usage = await self.manager.sample_resources()
            except Exception as exc:
                _log.debug("sample_resources ล้มเหลว: %s", type(exc).__name__)
                continue
            for account_id, session in self.sessions.items():
                session.apply_resource_usage(usage.get(account_id))
            self._dirty.set()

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
                        status = await self._updater.download()
                    if status.available and status.latest_version != self._last_update_notice:
                        self._last_update_notice = status.latest_version
                        _log.info("มีอัปเดต v%s พร้อมติดตั้ง", status.latest_version)
                    self._dirty.set()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                _log.warning("ตรวจ/ดาวน์โหลดอัปเดตของ worker ล้มเหลว: %s", type(exc).__name__)
            first = False
            await asyncio.sleep(max(60.0, cfg.check_interval_minutes * 60.0))

    # ------------------------------------------------------------------ commands: updates/views/broadcast

    async def _update_action(self, kind: str) -> Any:
        try:
            if kind == "check":
                status = await self._updater.check(force=True)
            elif kind == "download":
                status = await self._updater.download()
            elif kind == "apply":
                status = await self._updater.request_apply()
                if self._restart_handler is None:
                    raise CommandError(
                        "ต้องเริ่ม worker ผ่าน `python launcher.py serve` เพื่อติดตั้งอัปเดตและรีสตาร์ตได้"
                    )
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

    # ------------------------------------------------------------------ commands: account management

    async def _cmd_add_account(self, payload: dict[str, Any]) -> dict[str, Any]:
        password = payload.get("password")
        if password is not None and not isinstance(password, str):
            raise CommandError("password ต้องเป็น string")
        if "enabled" in payload and not isinstance(payload["enabled"], bool):
            raise CommandError("enabled ต้องเป็น true/false")
        credential_ref = payload.get("credential_ref") or None
        game_url = payload.get("game_url") or None
        try:
            account = AccountConfig.model_validate(
                {
                    "id": payload.get("id"),
                    "display_name": payload.get("display_name") or "",
                    "enabled": payload.get("enabled", True),
                    "role": payload.get("role") or "alt",
                    "username": payload.get("username") or "",
                    "credential_ref": credential_ref,
                    "game_url": game_url,
                    "tags": _tags_from_payload(payload.get("tags", [])),
                }
            )
        except ValidationError as exc:
            raise CommandError(_validation_message(exc, "ข้อมูลบัญชีไม่ถูกต้อง")) from exc
        if not account.username.strip():
            raise CommandError("ต้องระบุ username")
        if any(existing.id.casefold() == account.id.casefold() for existing in self.store.list_accounts()):
            raise CommandError(f"มีบัญชี id {account.id!r} อยู่แล้ว")
        credential = Credential(username=account.username, password=password) if password else None
        try:
            saved = self.store.upsert(account, credential)
        except AccountStoreError as exc:
            raise CommandError(str(exc)) from exc
        async with self._session_lock:
            session = self._create_session(saved)
        started = False
        if bool(payload.get("start", False)):
            started = session.request_start()
        self.emit_log(None, "INFO", f"เพิ่มบัญชี {saved.id} ({saved.username}){' + เริ่มเปิด' if started else ''}", "accounts")
        self._dirty.set()
        return {"account_id": saved.id, "started": started, "has_credentials": session._has_credentials}

    async def _cmd_update_account(self, account_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        session = self.sessions.get(account_id)
        if session is None:
            raise CommandError(f"ไม่พบบัญชี {account_id!r}")
        old = session.account
        raw = old.model_dump(mode="json")
        if "username" in payload and not str(payload.get("username") or "").strip():
            raise CommandError("username ว่างไม่ได้")
        for field in ("display_name", "username", "role", "enabled", "game_url", "credential_ref"):
            if field in payload:
                value = payload[field]
                if field == "enabled" and not isinstance(value, bool):
                    raise CommandError("enabled ต้องเป็น true/false")
                if field in {"game_url", "credential_ref"} and value == "":
                    value = None
                raw[field] = value
        if "tags" in payload:
            raw["tags"] = _tags_from_payload(payload["tags"])
        try:
            new_account = AccountConfig.model_validate(raw)
        except ValidationError as exc:
            raise CommandError(_validation_message(exc, "ข้อมูลบัญชีไม่ถูกต้อง")) from exc
        if not new_account.username.strip():
            raise CommandError("username ว่างไม่ได้")
        password = payload.get("password")
        if password is not None and not isinstance(password, str):
            raise CommandError("password ต้องเป็น string")
        credential: Credential | None = None
        if password:
            credential = Credential(username=new_account.username, password=password)
        elif new_account.credential_name != old.credential_name or new_account.username != old.username:
            try:
                previous = self.vault.get(old.credential_name)
                credential = previous.model_copy(update={"username": new_account.username})
            except VaultError:
                credential = None
        try:
            saved = self.store.upsert(new_account, credential)
        except AccountStoreError as exc:
            raise CommandError(str(exc)) from exc
        session.refresh_account(saved)
        restart_required = session.is_busy or (session.profile is not None and session.profile.is_alive())
        self.emit_log(
            account_id,
            "INFO",
            f"แก้ไขบัญชี {account_id}" + (" — การเปลี่ยนบางค่ามีผลหลังรีสตาร์ต" if restart_required else ""),
            "accounts",
        )
        self._dirty.set()
        return {"account_id": account_id, "updated": True, "restart_required": restart_required}

    async def _cmd_delete_account(self, account_id: str) -> dict[str, Any]:
        session = self.sessions.get(account_id)
        if session is None:
            raise CommandError(f"ไม่พบบัญชี {account_id!r}")
        await session.stop()
        async with self._session_lock:
            self.sessions.pop(account_id, None)
            self._local_demand.pop(account_id, None)
            self._external_view_fps.pop(account_id, None)
        try:
            removed = self.store.delete(account_id, delete_credential=True)
        except AccountStoreError as exc:
            raise CommandError(str(exc)) from exc
        self.emit_log(None, "INFO", f"ลบบัญชี {account_id} และ credential ที่ไม่ถูกใช้แล้ว", "accounts")
        self._dirty.set()
        return {"account_id": account_id, "deleted": removed is not None}

    async def _cmd_import_accounts_csv(self, payload: dict[str, Any]) -> dict[str, Any]:
        csv_text = payload.get("csv")
        if not isinstance(csv_text, str):
            raise CommandError("ต้องส่ง csv เป็นข้อความ")
        try:
            summary = self.store.import_csv(csv_text, default_game_url=self.settings.runtime.game_url)
        except AccountStoreError as exc:
            raise CommandError(str(exc)) from exc
        async with self._session_lock:
            for account in self.store.list_accounts():
                existing = self.sessions.get(account.id)
                if existing is None:
                    self._create_session(account)
                else:
                    existing.refresh_account(account)
        message = (
            f"นำเข้า CSV: เพิ่ม {summary.imported}, อัปเดต {summary.updated}, ข้าม {summary.skipped}, "
            f"บันทึก credential {summary.credentials_saved}"
        )
        self.emit_log(None, "INFO" if not summary.errors else "WARNING", message, "accounts")
        self._dirty.set()
        result = summary.model_dump()
        result["summary"] = message
        return result

    async def _sync_accounts_from_store(self, accounts: list[AccountConfig]) -> dict[str, int]:
        wanted = {account.id for account in accounts}
        added = updated = removed = 0
        async with self._session_lock:
            for account in accounts:
                existing = self.sessions.get(account.id)
                if existing is None:
                    self._create_session(account)
                    added += 1
                elif existing.account != account:
                    existing.refresh_account(account)
                    updated += 1
            for account_id in [key for key in self.sessions if key not in wanted]:
                session = self.sessions[account_id]
                await session.stop()
                self.sessions.pop(account_id, None)
                self._local_demand.pop(account_id, None)
                self._external_view_fps.pop(account_id, None)
                removed += 1
        return {"added": added, "updated": updated, "removed": removed, "total": len(self.sessions)}

    async def _cmd_reload_accounts(self) -> dict[str, Any]:
        try:
            accounts = self.store.reload()
        except AccountStoreError as exc:
            raise CommandError(str(exc)) from exc
        counts = await self._sync_accounts_from_store(accounts)
        self.emit_log(None, "INFO", f"โหลด accounts จาก YAML ใหม่: {counts}", "accounts")
        self._dirty.set()
        return counts

    async def _cmd_account_action(self, action: str, account_id: str | None, payload: dict[str, Any]) -> Any:
        if action == "add_account":
            return await self._cmd_add_account(payload)
        if action == "import_accounts_csv":
            return await self._cmd_import_accounts_csv(payload)
        if action == "reload_accounts":
            return await self._cmd_reload_accounts()
        if not account_id or account_id not in self.sessions:
            raise CommandError(f"ไม่พบบัญชี {account_id!r}")
        session = self.sessions[account_id]
        if action == "start_account":
            started = session.request_start()
            self._dirty.set()
            return {"account_id": account_id, "started": started, "state": session.state.value}
        if action == "stop_account":
            await session.stop()
            self._dirty.set()
            return {"account_id": account_id, "stopped": True, "state": session.state.value}
        if action == "restart_account":
            await session.stop()
            started = session.request_start()
            self._dirty.set()
            return {"account_id": account_id, "restarted": started, "state": session.state.value}
        if action == "update_account":
            return await self._cmd_update_account(account_id, payload)
        if action == "delete_account":
            return await self._cmd_delete_account(account_id)
        raise CommandError(f"ไม่รู้จักคำสั่งบัญชี: {action!r}")

    async def dispatch_command(
        self,
        action: str,
        account_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> Any:
        payload = payload or {}
        if action in WORKER_ACTIONS:
            if action in {"add_account", "import_accounts_csv", "reload_accounts"}:
                return await self._cmd_account_action(action, account_id, payload)
            kind = action.removesuffix("_update")
            return await self._update_action(kind)
        if action == "set_view":
            if not account_id or account_id not in self.sessions:
                raise CommandError(f"ไม่พบบัญชี {account_id!r}")
            try:
                fps = int(payload.get("fps", 0))
            except (TypeError, ValueError):
                fps = 0
            fps = max(0, min(fps, self.settings.screencast.max_fps))
            if 0 < fps < 2:
                fps = 2
            self._external_view_fps[account_id] = fps
            await self._apply_view_fps(account_id)
            self._dirty.set()
            return {"account_id": account_id, "fps": fps}
        if action == "broadcast":
            try:
                return self.broadcaster.submit(payload)
            except BroadcastError as exc:
                raise CommandError(str(exc)) from exc
        if action in _ACCOUNT_ACTIONS:
            return await self._cmd_account_action(action, account_id, payload)
        raise CommandError(f"ไม่รู้จักคำสั่ง: {action!r}")


def create_worker_app(runtime: WorkerRuntime) -> FastAPI:
    """Create the worker FastAPI app (local Control UI + optional worker WS client)."""

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await runtime.startup()
        try:
            yield
        finally:
            await runtime.shutdown()

    app = FastAPI(title="Nightcamp Assistant Worker", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    install_security_headers(app)
    add_public_routes(
        app,
        version=runtime.version,
        health_extra=lambda: {"mode": runtime.mode, "worker_id": runtime.worker_id},
    )
    auth = make_api_auth(runtime.api_token)

    @app.get("/api/auth/verify")
    async def verify(_: None = Depends(auth)) -> dict[str, Any]:
        return {
            "ok": True,
            "mode": runtime.mode,
            "version": runtime.version,
            "name": runtime.worker_name,
            "worker_id": runtime.worker_id,
        }

    @app.get("/api/snapshot")
    async def snapshot(_: None = Depends(auth)) -> dict[str, Any]:
        return runtime.snapshot()

    @app.get("/api/logs")
    async def logs(limit: int = Query(200, ge=1, le=500), _: None = Depends(auth)) -> list[dict[str, Any]]:
        return runtime.get_logs(limit)

    @app.post("/api/command", response_model=CommandResponse)
    async def command(request: CommandRequest, _: None = Depends(auth)) -> CommandResponse:
        try:
            data = await runtime.dispatch_command(request.action, request.account_id, request.payload)
        except CommandError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            _log.exception("Worker command ล้มเหลว")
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
            meta={"mode": runtime.mode, "version": runtime.version},
        )

    return app


def _make_restart_handler(server: uvicorn.Server) -> Callable[[], None]:
    def request_shutdown() -> None:
        server.should_exit = True

    return request_shutdown


async def serve_worker(loaded: LoadedConfig) -> int:
    """Run the worker under uvicorn; returns 75 when an update restart was requested."""

    setup_logging(loaded.settings.logging, loaded.paths.logs_dir)
    runtime = WorkerRuntime(loaded)
    app = create_worker_app(runtime)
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


__all__ = ["AccountState", "STATE_LABELS", "WorkerRuntime", "create_worker_app", "serve_worker"]
