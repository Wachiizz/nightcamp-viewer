"""Dependency-free LAN hub discovery over UDP broadcast."""

from __future__ import annotations

import asyncio
import json
import logging
import socket
from dataclasses import dataclass
from typing import Any

_log = logging.getLogger("nightcamp.discovery")

MAGIC = "NIGHTCAMP_SUITE/1"
PROTOCOL_VERSION = 1


class DiscoveryError(RuntimeError):
    """UDP discovery socket setup/send failed."""


@dataclass(frozen=True, slots=True)
class HubAnnouncement:
    name: str
    host: str
    port: int
    version: str = ""


def encode_discover() -> bytes:
    return json.dumps(
        {"magic": MAGIC, "type": "discover", "proto": PROTOCOL_VERSION},
        separators=(",", ":"),
    ).encode("utf-8")


def encode_hub_reply(*, name: str, port: int, version: str) -> bytes:
    return json.dumps(
        {
            "magic": MAGIC,
            "type": "hub",
            "proto": PROTOCOL_VERSION,
            "name": name,
            "port": int(port),
            "version": version,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")


def parse_discovery_message(data: bytes) -> dict[str, Any] | None:
    """Return a validated message dict, or ``None`` for unrelated UDP noise."""

    if not data or len(data) > 4096:
        return None
    try:
        message = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(message, dict) or message.get("magic") != MAGIC:
        return None
    if message.get("type") not in {"discover", "hub"}:
        return None
    if message.get("proto") != PROTOCOL_VERSION:
        return None
    if message["type"] == "hub":
        port = message.get("port")
        if isinstance(port, bool) or not isinstance(port, int) or not (1 <= port <= 65535):
            return None
    return message


class _HubProtocol(asyncio.DatagramProtocol):
    def __init__(self, owner: HubDiscoveryResponder) -> None:
        self.owner = owner

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.owner._transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: tuple[Any, ...]) -> None:
        reply = self.owner._response_for(data)
        transport = self.owner._transport
        if reply is not None and transport is not None:
            try:
                transport.sendto(reply, addr)
            except (OSError, RuntimeError) as exc:
                _log.debug("ส่ง discovery reply ไม่สำเร็จ: %s", type(exc).__name__)

    def error_received(self, exc: Exception) -> None:
        _log.debug("discovery responder error: %s", type(exc).__name__)


class HubDiscoveryResponder:
    """Listens for ``discover`` datagrams and replies with hub host/port metadata."""

    def __init__(
        self,
        *,
        port: int,
        hub_name: str,
        hub_port: int,
        version: str,
        bind_host: str = "0.0.0.0",
    ) -> None:
        self.port = port
        self.hub_name = hub_name
        self.hub_port = hub_port
        self.version = version
        self.bind_host = bind_host
        self._transport: asyncio.DatagramTransport | None = None

    @property
    def running(self) -> bool:
        return self._transport is not None

    async def start(self) -> None:
        if self._transport is not None:
            return
        loop = asyncio.get_running_loop()
        try:
            transport, _ = await loop.create_datagram_endpoint(
                lambda: _HubProtocol(self),
                local_addr=(self.bind_host, self.port),
            )
        except OSError as exc:
            raise DiscoveryError(
                f"เปิด UDP discovery port {self.port} ไม่ได้: {exc} — อาจมี hub อื่นใช้พอร์ตนี้อยู่"
            ) from exc
        self._transport = transport  # type: ignore[assignment]

    async def stop(self) -> None:
        transport, self._transport = self._transport, None
        if transport is not None:
            transport.close()

    def _response_for(self, data: bytes) -> bytes | None:
        message = parse_discovery_message(data)
        if message is None or message["type"] != "discover":
            return None
        return encode_hub_reply(name=self.hub_name, port=self.hub_port, version=self.version)


class _HubClientProtocol(asyncio.DatagramProtocol):
    def __init__(self, *, host: str = "") -> None:
        self.replies: dict[tuple[str, int], HubAnnouncement] = {}
        self.event = asyncio.Event()
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: tuple[Any, ...]) -> None:
        message = parse_discovery_message(data)
        if message is None or message["type"] != "hub":
            return
        host = str(addr[0])
        port = int(message["port"])
        name = str(message.get("name") or host)[:80]
        version = str(message.get("version") or "")[:40]
        key = (host, port)
        if key not in self.replies:
            self.replies[key] = HubAnnouncement(name=name, host=host, port=port, version=version)
            self.event.set()

    def error_received(self, exc: Exception) -> None:
        _log.debug("discovery client error: %s", type(exc).__name__)


async def discover_hubs(
    *,
    port: int,
    broadcast_address: str = "255.255.255.255",
    timeout: float = 4.0,
    extra_targets: list[str] | None = None,
) -> list[HubAnnouncement]:
    """Broadcast DISCOVER, collect hub replies, and stop early after a short quiet window."""

    loop = asyncio.get_running_loop()
    protocol = _HubClientProtocol()
    try:
        transport, _ = await loop.create_datagram_endpoint(
            lambda: protocol,
            local_addr=("0.0.0.0", 0),
            allow_broadcast=True,
        )
    except OSError as exc:
        raise DiscoveryError(f"เปิด UDP socket สำหรับ discovery ไม่ได้: {exc}") from exc
    targets: list[str] = ["127.0.0.1"]
    if broadcast_address and broadcast_address not in {"0.0.0.0", "127.0.0.1"}:
        targets.append(broadcast_address)
    for target in extra_targets or []:
        if target and target not in targets:
            targets.append(target)
    try:
        payload = encode_discover()
        for target in targets:
            try:
                transport.sendto(payload, (target, port))
            except OSError as exc:
                _log.debug("ส่ง discovery ไป %s:%s ไม่สำเร็จ: %s", target, port, type(exc).__name__)
        if protocol.replies:
            # Loopback replied synchronously in tests; still allow a short extra window.
            pass
        deadline = loop.time() + max(0.2, timeout)
        first_deadline: float | None = None
        while True:
            now = loop.time()
            if protocol.replies and first_deadline is None:
                first_deadline = now + 0.25
            target_deadline = min(deadline, first_deadline) if first_deadline is not None else deadline
            remaining = target_deadline - now
            if remaining <= 0:
                break
            try:
                await asyncio.wait_for(protocol.event.wait(), timeout=remaining)
            except TimeoutError:
                break
            protocol.event.clear()
            if first_deadline is None:
                # Allow duplicates from other interfaces to arrive briefly.
                first_deadline = loop.time() + 0.25
        return list(protocol.replies.values())
    finally:
        transport.close()


def _free_udp_port_hint() -> int:  # pragma: no cover - diagnostic convenience
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("0.0.0.0", 0))
        return int(sock.getsockname()[1])


__all__ = [
    "DiscoveryError",
    "HubAnnouncement",
    "HubDiscoveryResponder",
    "MAGIC",
    "PROTOCOL_VERSION",
    "discover_hubs",
    "encode_discover",
    "encode_hub_reply",
    "parse_discovery_message",
]
