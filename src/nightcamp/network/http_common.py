"""FastAPI helpers, token auth, static UI routes and authenticated UI sockets."""

from __future__ import annotations

import asyncio
import inspect
import logging
import secrets
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from ..core.models import CommandError, utcnow

_log = logging.getLogger("nightcamp.http")
_log_ws = logging.getLogger("nightcamp.ws")

STATIC_DIR = Path(__file__).resolve().parent.parent / "ui" / "static"
VIEWER_QUEUE_SIZE = 96

_CSP = (
    "default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; "
    "img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
    "script-src 'self'; connect-src 'self' ws: wss:; font-src 'self' data:"
)


def verify_secret(provided: str | None, expected: str) -> bool:
    """Constant-time token comparison that rejects empty values."""

    if not provided or not expected:
        return False
    try:
        return secrets.compare_digest(provided, expected)
    except TypeError:
        return False


def bearer_from_header(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1].strip() or None


def make_api_auth(api_token: str) -> Callable[..., Awaitable[None]]:
    """FastAPI dependency: requires ``Authorization: Bearer <api token>``."""

    async def require_token(request: Request) -> None:
        if not verify_secret(bearer_from_header(request.headers.get("authorization")), api_token):
            raise HTTPException(
                status_code=401,
                detail="ต้องยืนยันตัวตนด้วย API token (Authorization: Bearer …)",
                headers={"WWW-Authenticate": "Bearer"},
            )

    return require_token


def install_security_headers(app: FastAPI) -> None:
    @app.middleware("http")
    async def _security_headers(request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.headers.setdefault("Content-Security-Policy", _CSP)
        if request.url.path.startswith("/api/") or request.url.path in {"/", "/simulator"}:
            response.headers.setdefault("Cache-Control", "no-store")
        return response


def add_public_routes(app: FastAPI, *, version: str, health_extra: Callable[[], dict[str, Any]] | None = None) -> None:
    """Serve the bundled UI/simulator and a minimal unauthenticated health check."""

    @app.get("/api/health", include_in_schema=False)
    async def health() -> dict[str, Any]:
        payload: dict[str, Any] = {"status": "ok", "version": version, "ts": utcnow().isoformat()}
        if health_extra is not None:
            payload.update(health_extra())
        return payload

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "dashboard.html")

    @app.get("/simulator", include_in_schema=False)
    async def simulator() -> FileResponse:
        return FileResponse(STATIC_DIR / "simulator.html")

    @app.get("/favicon.svg", include_in_schema=False)
    async def favicon() -> FileResponse:
        return FileResponse(STATIC_DIR / "favicon.svg", media_type="image/svg+xml")

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class WsViewer:
    """Bounded outgoing queue so a slow browser tab never stalls the runtime."""

    def __init__(self, websocket: WebSocket) -> None:
        self.websocket = websocket
        self.id = secrets.token_hex(8)
        self.subscriptions: set[str] = set()
        self.closed = False
        self._queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue(maxsize=VIEWER_QUEUE_SIZE)
        self.dropped_frames = 0

    def enqueue_json(self, message: dict[str, Any]) -> None:
        if self.closed:
            return
        try:
            self._queue.put_nowait(("json", message))
        except asyncio.QueueFull:
            # Drop the oldest item to make space for fresh state.
            try:
                self._queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
            try:
                self._queue.put_nowait(("json", message))
            except asyncio.QueueFull:
                pass

    def enqueue_binary(self, packet: bytes) -> None:
        if self.closed:
            return
        try:
            self._queue.put_nowait(("binary", packet))
        except asyncio.QueueFull:
            self.dropped_frames += 1

    async def writer(self) -> None:
        try:
            while True:
                kind, payload = await self._queue.get()
                if kind == "json":
                    await self.websocket.send_json(payload)
                else:
                    await self.websocket.send_bytes(payload)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            _log.debug("UI websocket writer จบลง: %s", type(exc).__name__)
            self.closed = True
            try:
                await self.websocket.close()
            except Exception:
                pass


async def _safe_close(websocket: WebSocket, code: int = 1000) -> None:
    try:
        await websocket.close(code=code)
    except Exception:
        pass


async def serve_ui_socket(
    websocket: WebSocket,
    *,
    expected_token: str,
    on_connect: Callable[[WsViewer], Awaitable[None]],
    on_message: Callable[[WsViewer, dict[str, Any]], Awaitable[None]],
    on_disconnect: Callable[[WsViewer], Awaitable[None]],
    meta: dict[str, Any] | None = None,
) -> None:
    """Authenticate the first WS message, then pump JSON commands and queued output."""

    await websocket.accept()
    viewer: WsViewer | None = None
    writer_task: asyncio.Task[None] | None = None
    try:
        try:
            first = await asyncio.wait_for(websocket.receive_json(), timeout=8.0)
        except (TimeoutError, WebSocketDisconnect, ValueError, RuntimeError):
            await _safe_close(websocket, 4408)
            return
        token = first.get("token") if isinstance(first, dict) and first.get("type") == "auth" else None
        if not verify_secret(token if isinstance(token, str) else None, expected_token):
            try:
                await websocket.send_json({"type": "error", "error": "unauthorized"})
            except Exception:
                pass
            await _safe_close(websocket, 4401)
            return
        await websocket.send_json({"type": "auth_ok", "data": meta or {}})
        viewer = WsViewer(websocket)
        connected = on_connect(viewer)
        if inspect.isawaitable(connected):
            await connected
        writer_task = asyncio.create_task(viewer.writer(), name=f"nightcamp-ws-writer-{viewer.id}")
        while not viewer.closed:
            try:
                message = await websocket.receive_json()
            except WebSocketDisconnect:
                break
            if viewer.closed:
                break
            if not isinstance(message, dict):
                viewer.enqueue_json({"type": "error", "error": "message ต้องเป็น JSON object"})
                continue
            message_type = message.get("type")
            if message_type == "ping":
                viewer.enqueue_json({"type": "pong", "ts": utcnow().isoformat()})
                continue
            try:
                await on_message(viewer, message)
            except CommandError as exc:
                viewer.enqueue_json({"type": "error", "error": str(exc)})
            except Exception as exc:
                _log_ws.warning("จัดการข้อความ UI ไม่สำเร็จ: %s", type(exc).__name__)
                viewer.enqueue_json({"type": "error", "error": f"internal error: {type(exc).__name__}"})
    except WebSocketDisconnect:
        pass
    except (ValueError, RuntimeError, KeyError):
        pass
    finally:
        if viewer is not None:
            viewer.closed = True
            try:
                disconnected = on_disconnect(viewer)
                if inspect.isawaitable(disconnected):
                    await disconnected
            except Exception as exc:
                _log_ws.warning("on_disconnect ล้มเหลว: %s", type(exc).__name__)
        if writer_task is not None:
            writer_task.cancel()
            await asyncio.gather(writer_task, return_exceptions=True)
        await _safe_close(websocket, 1000)


def safe_public_host(url: str) -> str:
    """Return host:port for display without credentials/query."""

    parts = urlsplit(url)
    return parts.netloc


__all__ = [
    "STATIC_DIR",
    "WsViewer",
    "add_public_routes",
    "bearer_from_header",
    "install_security_headers",
    "make_api_auth",
    "serve_ui_socket",
    "verify_secret",
]
