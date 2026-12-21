"""On-demand CDP page screencast with JPEG/WebP frames and FPS limiting."""

from __future__ import annotations

import asyncio
import base64
import inspect
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from ..core.config import ScreencastSettings

_log = logging.getLogger("nightcamp.screencast")

FrameCallback = Callable[[bytes, dict[str, Any]], Awaitable[None] | None]


class ScreencastError(RuntimeError):
    """Could not start a CDP screencast."""


class CdpScreencast:
    """A single page's CDP ``Page.startScreencast`` session.

    The browser emits frames as the compositor updates.  We always ACK promptly
    (otherwise Chromium stops sending) and forward at most ``fps`` frames per
    second.  Stopping the session removes the CDP listener and detaches it.
    """

    def __init__(
        self,
        page: Any,
        *,
        settings: ScreencastSettings,
        fps: int,
        viewport: tuple[int, int],
        on_frame: FrameCallback,
    ) -> None:
        self._page = page
        self._settings = settings
        self._fps = max(2, min(int(fps), settings.max_fps))
        self._viewport = viewport
        self._on_frame = on_frame
        self._cdp: Any | None = None
        self._running = False
        self._lock = asyncio.Lock()
        self._last_sent = 0.0
        self._format = settings.format
        self.frames_forwarded = 0
        self.frames_limited = 0

    @property
    def running(self) -> bool:
        return self._running

    @property
    def fps(self) -> int:
        return self._fps

    @property
    def format(self) -> str:
        return self._format

    def update_fps(self, fps: int) -> None:
        """Change the forwarding cap without restarting Chromium's stream."""

        self._fps = max(2, min(int(fps), self._settings.max_fps))

    def _scaled_dimensions(self) -> tuple[int, int]:
        width, height = self._viewport
        scale = min(self._settings.max_width / max(1, width), self._settings.max_height / max(1, height), 1.0)
        return max(2, int(width * scale) // 2 * 2), max(2, int(height * scale) // 2 * 2)

    async def _send_start(self, fmt: str) -> None:
        assert self._cdp is not None
        width, height = self._scaled_dimensions()
        await self._cdp.send(
            "Page.startScreencast",
            {
                "format": fmt,
                "quality": self._settings.quality,
                "maxWidth": width,
                "maxHeight": height,
                "everyNthFrame": self._settings.every_nth_frame,
            },
        )
        self._format = fmt

    async def start(self) -> None:
        async with self._lock:
            if self._running:
                return
            cdp = await self._page.context.new_cdp_session(self._page)
            cdp.on("Page.screencastFrame", self._handle_frame)
            self._cdp = cdp
            self._last_sent = 0.0
            try:
                try:
                    await self._send_start(self._format)
                except Exception:
                    if self._format == "jpeg":
                        raise
                    _log.warning("Chromium ไม่รับ screencast format=%s; fallback เป็น jpeg", self._format)
                    await self._send_start("jpeg")
            except Exception as exc:
                await self._detach_locked()
                raise ScreencastError(f"เริ่ม CDP screencast ไม่สำเร็จ: {type(exc).__name__}") from exc
            self._running = True

    async def stop(self) -> None:
        async with self._lock:
            if self._cdp is None and not self._running:
                return
            self._running = False
            if self._cdp is not None:
                try:
                    await self._cdp.send("Page.stopScreencast")
                except Exception as exc:
                    _log.debug("Page.stopScreencast ล้มเหลว (page อาจปิดแล้ว): %s", type(exc).__name__)
            await self._detach_locked()

    async def _detach_locked(self) -> None:
        cdp, self._cdp = self._cdp, None
        if cdp is None:
            return
        try:
            cdp.remove_listener("Page.screencastFrame", self._handle_frame)
        except Exception:
            pass
        try:
            await cdp.detach()
        except Exception as exc:
            _log.debug("detach CDP screencast ล้มเหลว: %s", type(exc).__name__)

    @staticmethod
    def _decode_data(data: Any) -> bytes | None:
        if data is None:
            return None
        if isinstance(data, (bytes, bytearray, memoryview)):
            return bytes(data)
        if isinstance(data, str):
            try:
                return base64.b64decode(data)
            except (ValueError, TypeError):
                return None
        return None

    async def _handle_frame(self, params: dict[str, Any]) -> None:
        cdp = self._cdp
        if cdp is None:
            return
        session_id = params.get("sessionId")
        if session_id is not None:
            try:
                await cdp.send("Page.screencastFrameAck", {"sessionId": session_id})
            except Exception as exc:
                _log.debug("screencast ack ล้มเหลว: %s", type(exc).__name__)
                return
        if not self._running:
            return
        now = time.monotonic()
        if now - self._last_sent < 1.0 / self._fps:
            self.frames_limited += 1
            return
        jpeg = self._decode_data(params.get("data"))
        if not jpeg:
            return
        self._last_sent = now
        metadata = params.get("metadata") or {}
        info = {
            "ts": time.time(),
            "width": int(metadata.get("deviceWidth") or self._viewport[0]),
            "height": int(metadata.get("deviceHeight") or self._viewport[1]),
            "format": self._format,
        }
        self.frames_forwarded += 1
        try:
            result = self._on_frame(jpeg, info)
            if inspect.isawaitable(result):
                await result
        except Exception as exc:
            _log.warning("ส่ง screencast frame ต่อไม่สำเร็จ: %s", type(exc).__name__)


__all__ = ["CdpScreencast", "FrameCallback", "ScreencastError"]
