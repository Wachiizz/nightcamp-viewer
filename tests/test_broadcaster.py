from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import pytest

from nightcamp.browser.input_broadcaster import InputBroadcaster
from nightcamp.browser.input_controller import InputError
from nightcamp.core.config import InputSettings, MacrosFile
from nightcamp.core.models import AccountState, BroadcastError


class FakeLocator:
    def __init__(self, page: FakePage, selector: str) -> None:
        self.page = page
        self.selector = selector

    @property
    def first(self) -> FakeLocator:
        return self

    async def is_visible(self, timeout: int = 0) -> bool:
        return self.selector in self.page.visible_selectors

    async def click(self, timeout: int = 0) -> None:
        self.page.clicked.append(self.selector)


class FakePage:
    def __init__(self, visible: set[str] | None = None) -> None:
        self.visible_selectors = set(visible or ())
        self.clicked: list[str] = []

    def locator(self, selector: str) -> FakeLocator:
        return FakeLocator(self, selector)


class FakeInput:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    async def press_key(self, key: str, modifiers: list[str], hold_ms: int) -> None:
        self.calls.append(("key", key, list(modifiers), hold_ms))

    async def click(self, x: float, y: float, button: str, hold_ms: int) -> None:
        self.calls.append(("click", x, y, button, hold_ms))

    async def move(self, x: float, y: float) -> None:
        self.calls.append(("move", x, y))


class FakeProfile:
    def __init__(self, alive: bool = True, page: FakePage | None = None) -> None:
        self.alive = alive
        self.input = FakeInput()
        self.page = page or FakePage()

    def is_alive(self) -> bool:
        return self.alive


class FakeSession:
    def __init__(
        self,
        account_id: str,
        *,
        tags: list[str] | None = None,
        state: AccountState = AccountState.ONLINE,
        alive: bool = True,
        viewers: int = 0,
        page: FakePage | None = None,
    ) -> None:
        self.id = account_id
        self.account = SimpleNamespace(tags=list(tags or []))
        self.state = state
        self.viewers = viewers
        self.profile = FakeProfile(alive, page) if alive else None
        self.events: list[str] = []
        self.actions: list[str] = []
        self.jobs: list[bool] = []
        self.fail_input = False

    async def prepare_for_input(self) -> None:
        if self.profile is None or not self.profile.is_alive():
            raise InputError("offline")
        if self.fail_input:
            raise InputError("simulated input failure")
        self.events.append("prepare")

    def finish_for_input(self) -> None:
        self.events.append("finish")

    def record_action(self, kind: str) -> None:
        self.actions.append(kind)
        self.events.append("action")

    def record_job(self, success: bool) -> None:
        self.jobs.append(success)
        self.events.append("job")


def macros_fixture() -> MacrosFile:
    return MacrosFile.model_validate(
        {
            "macros": [
                {
                    "id": "toggle_auto",
                    "label": "Toggle AUTO",
                    "steps": [
                        {"type": "click_selector", "selectors": ["#auto-btn"], "fallback_key": "F8"}
                    ],
                },
                {
                    "id": "combo",
                    "label": "Combo",
                    "steps": [
                        {"type": "key", "key": "Q"},
                        {"type": "wait", "duration_ms": 1},
                        {"type": "key", "key": "E"},
                    ],
                },
            ]
        }
    )


def make_broadcaster(sessions: dict[str, FakeSession], *, macros: MacrosFile | None = None, interval_ms: int = 0):
    events: list[dict] = []
    logs: list[tuple] = []
    signal = asyncio.Event()

    def event_callback(message: dict) -> None:
        events.append(message)
        signal.set()

    broadcaster = InputBroadcaster(
        settings=InputSettings(broadcast_min_interval_ms=interval_ms),
        macros=macros or macros_fixture(),
        sessions=lambda: sessions,
        log_callback=lambda *args: logs.append(args),
        event_callback=event_callback,
    )
    return broadcaster, events, logs, signal


async def test_tag_target_and_success_result() -> None:
    sessions = {
        "a1": FakeSession("a1", tags=["TeamA"]),
        "a2": FakeSession("a2", tags=["TeamB"]),
        "a3": FakeSession("a3", tags=["TeamA"], alive=False),
    }
    broadcaster, events, logs, signal = make_broadcaster(sessions)
    await broadcaster.start()
    try:
        response = broadcaster.submit(
            {"kind": "key", "key": "Q", "modifiers": ["shift"], "hold_ms": 90, "target": {"type": "tag", "tag": "TeamA"}}
        )
        assert response["targets"] == ["a1"] and response["queued"] == 1
        await asyncio.wait_for(signal.wait(), timeout=2)
        data = events[-1]["data"]
        assert events[-1]["type"] == "broadcast"
        assert data["ok_count"] == 1 and data["error_count"] == 0 and data["total"] == 1
        assert sessions["a1"].profile.input.calls == [("key", "Q", ["shift"], 90)]
        assert sessions["a1"].events[0] == "prepare" and "finish" in sessions["a1"].events
        assert sessions["a1"].actions == ["key"] and sessions["a1"].jobs == [True]
        assert sessions["a2"].profile.input.calls == []
        assert any(entry[0] is None and entry[3] == "broadcast" for entry in logs)
    finally:
        await broadcaster.stop()


async def test_target_kinds_scope_correctly_and_empty_targets_are_rejected() -> None:
    sessions = {
        "online": FakeSession("online"),
        "visible": FakeSession("visible", viewers=1),
        "error": FakeSession("error", state=AccountState.ERROR, viewers=2),
        "offline": FakeSession("offline", alive=False, state=AccountState.OFFLINE),
    }
    broadcaster, _events, _logs, _signal = make_broadcaster(sessions)
    await broadcaster.start()
    try:
        all_online = broadcaster.submit({"kind": "key", "key": "W", "target": {"type": "all_online"}})
        assert set(all_online["targets"]) == {"online", "visible"}
        all_visible = broadcaster.submit({"kind": "key", "key": "E", "target": {"type": "all_visible"}})
        assert set(all_visible["targets"]) == {"visible", "error"}
        focused = broadcaster.submit({"kind": "move", "x": 0.2, "y": 0.8, "target": {"type": "focused", "account_id": "online"}})
        assert focused["targets"] == ["online"]
        with pytest.raises(BroadcastError):
            broadcaster.submit({"kind": "key", "key": "Q", "target": {"type": "focused", "account_id": "offline"}})
        with pytest.raises(BroadcastError):
            broadcaster.submit({"kind": "click", "x": 2, "y": 0.5, "target": {"type": "all_online"}})
        with pytest.raises(BroadcastError):
            broadcaster.submit({"kind": "macro", "macro_id": "missing", "target": {"type": "all_online"}})
        with pytest.raises(BroadcastError):
            broadcaster.submit({"kind": "nope", "target": {"type": "all_online"}})
        await asyncio.sleep(0.15)
        assert [c for c in sessions["visible"].profile.input.calls if c[0] == "click"] == []
    finally:
        await broadcaster.stop()


async def test_quick_macro_selector_click_and_key_fallback() -> None:
    page = FakePage(visible={"#auto-btn"})
    sessions = {"a1": FakeSession("a1", page=page), "a2": FakeSession("a2", page=FakePage())}
    broadcaster, events, _logs, signal = make_broadcaster(sessions)
    await broadcaster.start()
    try:
        broadcaster.submit({"kind": "macro", "macro_id": "toggle_auto", "target": {"type": "all_online"}})
        await asyncio.wait_for(signal.wait(), timeout=2)
        assert page.clicked == ["#auto-btn"]
        assert sessions["a1"].profile.input.calls == []
        assert sessions["a2"].profile.input.calls == [("key", "F8", [], 60)]
        data = events[-1]["data"]
        assert data["label"] == "macro:toggle_auto" and data["ok_count"] == 2
    finally:
        await broadcaster.stop()


async def test_sequential_rate_limited_broadcast_and_failure_result() -> None:
    sessions = {
        "a1": FakeSession("a1"),
        "a2": FakeSession("a2"),
        "off": FakeSession("off", alive=False),
    }
    broadcaster, events, _logs, signal = make_broadcaster(sessions, interval_ms=35)
    await broadcaster.start()
    try:
        started = time.monotonic()
        broadcaster.submit({"kind": "macro", "macro_id": "combo", "target": {"type": "accounts", "account_ids": ["a1", "a2"]}})
        await asyncio.wait_for(signal.wait(), timeout=2)
        elapsed = time.monotonic() - started
        assert elapsed >= 0.03
        assert [call[1] for call in sessions["a1"].profile.input.calls] == ["Q", "E"]
        assert [call[1] for call in sessions["a2"].profile.input.calls] == ["Q", "E"]
        assert events[-1]["data"]["ok_count"] == 2
        # An input error for one target produces a failure result, not a crash.
        sessions["a2"].fail_input = True
        signal.clear()
        broadcaster.submit({"kind": "key", "key": "R", "target": {"type": "all_online"}})
        await asyncio.wait_for(signal.wait(), timeout=2)
        data = events[-1]["data"]
        assert data["total"] == 2 and data["ok_count"] == 1 and data["error_count"] == 1
        failed = next(item for item in data["results"] if not item["ok"])
        assert failed["account_id"] == "a2" and "simulated input failure" in failed["error"]
    finally:
        await broadcaster.stop()
