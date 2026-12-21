"""Wire formats shared by the worker agent, hub and browser UI."""

from __future__ import annotations

import json
import struct
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit, urlunsplit

_FRAME_PREFIX = struct.Struct(">I")
_MAX_HEADER_BYTES = 65_535

ACCOUNT_ACTIONS: frozenset[str] = frozenset(
    {"start_account", "stop_account", "restart_account", "update_account", "delete_account"}
)
WORKER_ACTIONS: frozenset[str] = frozenset(
    {
        "add_account",
        "import_accounts_csv",
        "reload_accounts",
        "check_update",
        "download_update",
        "apply_update",
    }
)
HUB_UPDATE_ACTIONS: frozenset[str] = frozenset(
    {"hub_check_update", "hub_download_update", "hub_apply_update"}
)


class ProtocolError(ValueError):
    """A WebSocket message or binary frame had an invalid format."""


def encode_frame(header: Mapping[str, Any], data: bytes) -> bytes:
    """Encode ``uint32 length + UTF-8 JSON header + raw image bytes``."""

    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise ProtocolError("frame data ต้องเป็น bytes")
    header_bytes = json.dumps(dict(header), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(header_bytes) > _MAX_HEADER_BYTES:
        raise ProtocolError("frame header ยาวเกิน 65535 bytes")
    return _FRAME_PREFIX.pack(len(header_bytes)) + header_bytes + bytes(data)


def decode_frame(packet: bytes | bytearray | memoryview) -> tuple[dict[str, Any], bytes]:
    """Decode a binary frame produced by :func:`encode_frame`."""

    raw = bytes(packet)
    if len(raw) < _FRAME_PREFIX.size:
        raise ProtocolError("binary frame สั้นเกินไป")
    (header_len,) = _FRAME_PREFIX.unpack_from(raw, 0)
    if header_len <= 0 or header_len > _MAX_HEADER_BYTES or _FRAME_PREFIX.size + header_len > len(raw):
        raise ProtocolError("frame header length ไม่ถูกต้อง")
    start = _FRAME_PREFIX.size
    try:
        header = json.loads(raw[start : start + header_len].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolError("frame header ไม่ใช่ JSON ที่ถูกต้อง") from exc
    if not isinstance(header, dict):
        raise ProtocolError("frame header ต้องเป็น JSON object")
    return header, raw[start + header_len :]


def ws_url(base_http_url: str, path: str) -> str:
    """Convert ``http(s)://host:port`` into a ``ws(s)://...`` endpoint URL."""

    parts = urlsplit(base_http_url.rstrip("/"))
    scheme = {"http": "ws", "https": "wss"}.get(parts.scheme)
    if scheme is None or not parts.netloc:
        raise ProtocolError("hub_url ต้องเริ่มด้วย http:// หรือ https:// และมี host")
    normalized_path = "/" + path.lstrip("/")
    return urlunsplit((scheme, parts.netloc, normalized_path, "", ""))


__all__ = [
    "ACCOUNT_ACTIONS",
    "HUB_UPDATE_ACTIONS",
    "ProtocolError",
    "WORKER_ACTIONS",
    "decode_frame",
    "encode_frame",
    "ws_url",
]
