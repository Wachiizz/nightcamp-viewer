"""Shared enums and API/telemetry models for the manual multi-boxing assistant."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AccountState(StrEnum):
    """Simple connection lifecycle — this is NOT a gameplay/auto-play state machine."""

    OFFLINE = "OFFLINE"
    STARTING = "STARTING"
    LOGGING_IN = "LOGGING_IN"
    ONLINE = "ONLINE"
    ERROR = "ERROR"


STATE_LABELS: dict[AccountState, str] = {
    AccountState.OFFLINE: "ออฟไลน์",
    AccountState.STARTING: "กำลังเปิด Chromium",
    AccountState.LOGGING_IN: "กำลังเข้าสู่ระบบ",
    AccountState.ONLINE: "ออนไลน์",
    AccountState.ERROR: "ต้องแก้ไข",
}

ONLINE_STATES = frozenset({AccountState.ONLINE})


def utcnow() -> datetime:
    return datetime.now(UTC)


class CommandError(RuntimeError):
    """Expected command failure with a user-facing Thai/English message."""


class BroadcastError(RuntimeError):
    """Invalid or rejected input-broadcast request."""


class _ApiModel(BaseModel):
    model_config = ConfigDict(extra="ignore")


class AccountStats(_ApiModel):
    keys_sent: int = 0
    clicks_sent: int = 0
    macros_run: int = 0
    logins: int = 0
    jobs: int = 0
    errors: int = 0
    frames_sent: int = 0


class AccountSnapshot(_ApiModel):
    id: str
    name: str
    username: str = ""
    role: Literal["main", "alt"] = "alt"
    tags: list[str] = Field(default_factory=list)
    enabled: bool = True
    worker_id: str = ""
    worker_name: str = ""
    worker_online: bool = True
    state: AccountState = AccountState.OFFLINE
    state_label: str = STATE_LABELS[AccountState.OFFLINE]
    online: bool = False
    lifecycle: Literal["offline", "active", "throttled", "frozen"] = "offline"
    message: str = ""
    error: str | None = None
    has_credentials: bool = False
    pid: int | None = None
    cpu_percent: float = 0.0
    memory_mb: float = 0.0
    process_count: int = 0
    view_fps: int = 0
    viewers: int = 0
    started_at: datetime | None = None
    updated_at: datetime = Field(default_factory=utcnow)
    stats: AccountStats = Field(default_factory=AccountStats)


class UpdateStatus(_ApiModel):
    state: Literal[
        "disabled", "idle", "checking", "up_to_date", "available", "downloading", "staged", "error"
    ] = "disabled"
    current_version: str = ""
    latest_version: str | None = None
    available: bool = False
    downloaded: bool = False
    notes: str = ""
    published_at: str | None = None
    last_checked: datetime | None = None
    error: str | None = None
    configured: bool = False


class WorkerSummary(_ApiModel):
    worker_id: str
    name: str
    online: bool = True
    version: str = ""
    hostname: str = ""
    platform: str = ""
    last_seen: datetime = Field(default_factory=utcnow)
    account_count: int = 0
    update: UpdateStatus | None = None
    conflicts: list[str] = Field(default_factory=list)


class LogEntry(_ApiModel):
    id: int | None = None
    ts: datetime = Field(default_factory=utcnow)
    level: str = "INFO"
    account_id: str | None = None
    source: str = "runtime"
    message: str = ""


class CommandRequest(_ApiModel):
    action: str = Field(min_length=1, max_length=64)
    account_id: str | None = None
    worker_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class CommandResponse(_ApiModel):
    ok: bool = True
    data: Any = None


__all__ = [
    "AccountSnapshot",
    "AccountState",
    "AccountStats",
    "BroadcastError",
    "CommandError",
    "CommandRequest",
    "CommandResponse",
    "LogEntry",
    "ONLINE_STATES",
    "STATE_LABELS",
    "UpdateStatus",
    "WorkerSummary",
    "utcnow",
]
