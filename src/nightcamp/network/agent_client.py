"""Outbound worker agent: WebSocket control channel with reconnect/backoff."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import platform
import random
import socket
from typing import Any, Protocol

import websockets

from ..core.config import NetworkSettings
from ..core.models import CommandError, utcnow
from .discovery import DiscoveryError, discover_hubs
from .protocol import ProtocolError, ws_url

_log = logging.getLogger("nightcamp.agent")


class AgentRuntime(Protocol):
    worker_id: str
    worker_name: str
    version: str

    def snapshot(self) -> dict[str, Any]: ...

    async def dispatch_command(
        self, action: str, account_id: str | None = None, payload: dict[str, Any] | None = None
    ) -> Any: ...


class AgentClient:
    """Maintains an outbound authenticated WS connection to the Control Hub."""

    def __init__(
        self,
        *,
        settings: NetworkSettings,
        runtime: AgentRuntime,
        pairing_token: str,
    ) -> None:
        self._settings = settings
        self._runtime = runtime
        self._pairing_token = pairing_token.strip()
        self._queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue(maxsize=256)
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self._ws: Any | None = None
        self._send_lock = asyncio.Lock()
        self._connected = asyncio.Event()
        self._last_connect_ok = False
        self._dropped_frames = 0
        self._dropped_events = 0
        self._ws_url: str | None = None

    @property
    def connected(self) -> bool:
        return self._connected.is_set()

    @property
    def ws_endpoint(self) -> str | None:
        return self._ws_url

    def enqueue_event(self, item: dict[str, Any] | bytes) -> None:
        """Runtime sink: JSON events/binary frames, never blocking the caller."""

        if isinstance(item, (bytes, bytearray, memoryview)):
            try:
                self._queue.put_nowait(("binary", bytes(item)))
            except asyncio.QueueFull:
                self._dropped_frames += 1
            return
        try:
            self._queue.put_nowait(("json", item))
        except asyncio.QueueFull:
            # Make room by dropping the oldest queued item; fresh snapshots win.
            try:
                self._queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
            self._dropped_events += 1
            try:
                self._queue.put_nowait(("json", item))
            except asyncio.QueueFull:
                pass

    async def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self.run_forever(), name="nightcamp-agent-client")

    async def stop(self) -> None:
        self._stop_event.set()
        task, self._task = self._task, None
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        ws, self._ws = self._ws, None
        if ws is not None:
            with contextlib.suppress(Exception):
                await ws.close()
        self._connected.clear()

    async def _send_json(self, ws: Any, message: dict[str, Any]) -> None:
        async with self._send_lock:
            await ws.send(json.dumps(message, ensure_ascii=False, separators=(",", ":")))

    async def _resolve_hub_url(self) -> str:
        if self._settings.hub_url:
            return ws_url(self._settings.hub_url, "/ws/agent")
        if not self._settings.discovery_enabled:
            raise RuntimeError(
                "ยังไม่ได้ตั้ง network.hub_url และ discovery ถูกปิด — ตั้ง hub_url เช่น http://192.168.1.10:8765"
            )
        try:
            hubs = await discover_hubs(
                port=self._settings.discovery_port,
                broadcast_address=self._settings.discovery_broadcast,
                timeout=self._settings.discovery_timeout_seconds,
            )
        except DiscoveryError as exc:
            raise RuntimeError(str(exc)) from exc
        if not hubs:
            raise RuntimeError(
                f"ไม่พบ Hub ผ่าน UDP discovery port {self._settings.discovery_port} — "
                "ตรวจ Wi-Fi/LAN, firewall UDP, discovery_enabled หรือตั้ง network.hub_url"
            )
        hub = hubs[0]
        return ws_url(f"http://{hub.host}:{hub.port}", "/ws/agent")

    async def _send_loop(self, ws: Any) -> None:
        while True:
            kind, payload = await self._queue.get()
            async with self._send_lock:
                if kind == "binary":
                    await ws.send(payload)
                else:
                    await ws.send(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))

    async def _handle_command(self, ws: Any, message: dict[str, Any]) -> None:
        request_id = message.get("request_id")
        try:
            action = message.get("action")
            account_id = message.get("account_id")
            payload = message.get("payload") or {}
            if not isinstance(action, str) or not action or len(action) > 64:
                raise CommandError("action ไม่ถูกต้อง")
            if account_id is not None and not isinstance(account_id, str):
                raise CommandError("account_id ต้องเป็น string หรือ null")
            if not isinstance(payload, dict):
                raise CommandError("payload ต้องเป็น object")
            data = await self._runtime.dispatch_command(action, account_id, payload)
            response: dict[str, Any] = {"type": "response", "request_id": request_id, "ok": True, "data": data}
        except CommandError as exc:
            response = {
                "type": "response",
                "request_id": request_id,
                "ok": False,
                "error": str(exc)[:800],
            }
        except Exception as exc:
            _log.exception("คำสั่งจาก Hub ล้มเหลว: %s", type(exc).__name__)
            response = {
                "type": "response",
                "request_id": request_id,
                "ok": False,
                "error": f"internal error: {type(exc).__name__}",
            }
        try:
            await self._send_json(ws, response)
        except Exception as exc:
            _log.debug("ส่ง command response ไม่สำเร็จ: %s", type(exc).__name__)

    async def _receive_loop(self, ws: Any, ack_event: asyncio.Event) -> None:
        async for raw in ws:
            if isinstance(raw, (bytes, bytearray, memoryview)):
                _log.debug("Hub ส่ง binary ที่ agent ไม่ได้คาดไว้ — ข้าม")
                continue
            try:
                message = json.loads(raw)
            except (TypeError, ValueError):
                continue
            if not isinstance(message, dict):
                continue
            msg_type = message.get("type")
            if msg_type == "hello_ack":
                ack_event.set()
                self._connected.set()
                _log.info(
                    "เชื่อมต่อ Hub สำเร็จ: %s (server %s)",
                    self._ws_url,
                    message.get("version", "?"),
                )
                continue
            if msg_type == "command":
                # Execute concurrently so a long macro does not block telemetry.
                asyncio.create_task(self._handle_command(ws, message))
                continue
            if msg_type == "ping":
                await self._send_json(ws, {"type": "pong", "ts": utcnow().isoformat()})
                continue
            if msg_type == "error":
                _log.warning("Hub แจ้ง error: %s", str(message.get("error", ""))[:200])

    async def run_forever(self) -> None:
        """Connect → pump events/commands → reconnect with exponential backoff."""

        cfg = self._settings
        attempt = 0
        while not self._stop_event.is_set():
            ack_event = asyncio.Event()
            self._last_connect_ok = False
            ws: Any | None = None
            recv_task: asyncio.Task[None] | None = None
            send_task: asyncio.Task[None] | None = None
            try:
                if not self._pairing_token:
                    raise RuntimeError(
                        "ยังไม่ได้ตั้ง network.pairing_token — คัดลอก pairing token จาก Hub "
                        "(launcher.py token --role pairing) มาใส่ worker หรือใช้ env NIGHTCAMP_PAIRING_TOKEN"
                    )
                self._ws_url = await self._resolve_hub_url()
                _log.info("กำลังเชื่อมต่อ Hub: %s", self._ws_url)
                async with websockets.connect(
                    self._ws_url,
                    max_size=max(cfg.ws_max_frame_bytes + 65_536, 1_000_000),
                    ping_interval=20,
                    ping_timeout=20,
                    close_timeout=3,
                    open_timeout=10,
                ) as ws:
                    self._ws = ws
                    hello = {
                        "type": "hello",
                        "token": self._pairing_token,
                        "worker_id": self._runtime.worker_id,
                        "name": self._runtime.worker_name,
                        "version": self._runtime.version,
                        "hostname": socket.gethostname(),
                        "platform": platform.platform()[:100],
                    }
                    await self._send_json(ws, hello)
                    # Seed fresh state after reconnects; queued live updates follow.
                    self.enqueue_event({"type": "snapshot", "data": self._runtime.snapshot()})
                    recv_task = asyncio.create_task(self._receive_loop(ws, ack_event), name="nightcamp-agent-recv")
                    send_task = asyncio.create_task(self._send_loop(ws), name="nightcamp-agent-send")
                    done, pending = await asyncio.wait(
                        {recv_task, send_task}, return_when=asyncio.FIRST_EXCEPTION
                    )
                    for task in pending:
                        task.cancel()
                    await asyncio.gather(*pending, return_exceptions=True)
                    for task in done:
                        if task.cancelled():
                            continue
                        exc = task.exception()
                        if exc is not None:
                            raise exc
                    # A loop ended without exception (unusual): reconnect.
            except asyncio.CancelledError:
                raise
            except websockets.exceptions.InvalidStatus as exc:
                status = getattr(getattr(exc, "response", None), "status_code", "?")
                _log.warning("Hub ปฏิเสธการเชื่อมต่อ (HTTP %s): %s", status, self._ws_url)
            except websockets.exceptions.ConnectionClosed as exc:
                code = getattr(exc, "code", None) or getattr(getattr(exc, "rcvd", None), "code", None)
                if code == 4401:
                    _log.warning("pairing token ไม่ถูกต้อง — Hub ปฏิเสธ agent (ตรวจ token ให้ตรงกัน)")
                else:
                    _log.warning("agent หลุดจาก Hub (code %s) — จะเชื่อมต่อใหม่", code)
            except (TimeoutError, OSError, ProtocolError, RuntimeError, websockets.exceptions.WebSocketException) as exc:
                _log.warning("เชื่อมต่อ Hub ไม่สำเร็จ: %s", str(exc)[:300])
            except Exception as exc:
                _log.exception("agent connection error: %s", type(exc).__name__)
            finally:
                for task in (recv_task, send_task):
                    if task is not None and not task.done():
                        task.cancel()
                if recv_task is not None or send_task is not None:
                    await asyncio.gather(
                        *(task for task in (recv_task, send_task) if task is not None), return_exceptions=True
                    )
                ws, self._ws = self._ws, None
                self._connected.clear()
                if ws is not None:
                    with contextlib.suppress(Exception):
                        await ws.close()
                # Snapshot items generated while disconnected are still fine to send later.
            if ack_event.is_set():
                attempt = 0
            else:
                attempt = min(attempt + 1, 12)
            base = min(cfg.reconnect_max_seconds, cfg.reconnect_min_seconds * (2**attempt))
            delay = max(0.3, base * (1.0 + random.uniform(-0.2, 0.2)))
            if self._stop_event.is_set():
                break
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=delay)
            except TimeoutError:
                pass


__all__ = ["AgentClient", "AgentRuntime"]
