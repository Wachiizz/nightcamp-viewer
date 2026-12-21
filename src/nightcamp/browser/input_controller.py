"""Low-level synthetic mouse/keyboard input for one Chromium page.

CDP ``Input.*`` events are the default (no OS focus needed).  High-level
Playwright input and an optional pyautogui fallback are also supported.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from typing import Any, Literal


class InputError(RuntimeError):
    """Input could not be dispatched or a key name is unknown."""


@dataclass(frozen=True, slots=True)
class _KeyDef:
    key: str
    code: str
    vk: int
    text: str = ""
    mod_bit: int = 0
    mod_name: str | None = None


_MOD_BITS = {"alt": 1, "ctrl": 2, "meta": 4, "shift": 8}
_MOD_ORDER = ("ctrl", "alt", "shift", "meta")
_MOD_KEYS = {
    "ctrl": _KeyDef("Control", "ControlLeft", 17, mod_bit=2, mod_name="ctrl"),
    "alt": _KeyDef("Alt", "AltLeft", 18, mod_bit=1, mod_name="alt"),
    "shift": _KeyDef("Shift", "ShiftLeft", 16, mod_bit=8, mod_name="shift"),
    "meta": _KeyDef("Meta", "MetaLeft", 91, mod_bit=4, mod_name="meta"),
}
_ALIASES = {"control": "ctrl", "ctl": "ctrl", "option": "alt", "opt": "alt", "win": "meta", "windows": "meta", "cmd": "meta", "return": "enter", "esc": "escape", "del": "delete"}
_NAMED: dict[str, _KeyDef] = {
    "space": _KeyDef(" ", "Space", 32, " "),
    "tab": _KeyDef("Tab", "Tab", 9),
    "enter": _KeyDef("Enter", "Enter", 13, "\r"),
    "escape": _KeyDef("Escape", "Escape", 27),
    "backspace": _KeyDef("Backspace", "Backspace", 8),
    "delete": _KeyDef("Delete", "Delete", 46),
    "insert": _KeyDef("Insert", "Insert", 45),
    "home": _KeyDef("Home", "Home", 36),
    "end": _KeyDef("End", "End", 35),
    "pageup": _KeyDef("PageUp", "PageUp", 33),
    "pagedown": _KeyDef("PageDown", "PageDown", 34),
    "arrowup": _KeyDef("ArrowUp", "ArrowUp", 38),
    "arrowdown": _KeyDef("ArrowDown", "ArrowDown", 40),
    "arrowleft": _KeyDef("ArrowLeft", "ArrowLeft", 37),
    "arrowright": _KeyDef("ArrowRight", "ArrowRight", 39),
    "up": _KeyDef("ArrowUp", "ArrowUp", 38),
    "down": _KeyDef("ArrowDown", "ArrowDown", 40),
    "left": _KeyDef("ArrowLeft", "ArrowLeft", 37),
    "right": _KeyDef("ArrowRight", "ArrowRight", 39),
}
_PUNCT: dict[str, _KeyDef] = {
    "-": _KeyDef("-", "Minus", 189, "-"),
    "=": _KeyDef("=", "Equal", 187, "="),
    "[": _KeyDef("[", "BracketLeft", 219, "["),
    "]": _KeyDef("]", "BracketRight", 221, "]"),
    "\\": _KeyDef("\\", "Backslash", 220, "\\"),
    ";": _KeyDef(";", "Semicolon", 186, ";"),
    "'": _KeyDef("'", "Quote", 222, "'"),
    ",": _KeyDef(",", "Comma", 188, ","),
    ".": _KeyDef(".", "Period", 190, "."),
    "/": _KeyDef("/", "Slash", 191, "/"),
    "`": _KeyDef("`", "Backquote", 192, "`"),
}


def _lookup_key(name: str) -> _KeyDef:
    raw = name.strip()
    if not raw:
        raise InputError("key ว่างไม่ได้")
    lower = raw.lower()
    alias = _ALIASES.get(lower, lower)
    if alias in _MOD_KEYS:
        return _MOD_KEYS[alias]
    if lower in _NAMED:
        return _NAMED[lower]
    if re.fullmatch(r"f(?:[1-9]|1[0-2])", lower):
        number = int(lower[1:])
        return _KeyDef(f"F{number}", f"F{number}", 111 + number)
    if len(raw) == 1:
        if raw.isalpha() and raw.isascii():
            upper = raw.upper()
            return _KeyDef(upper.lower(), f"Key{upper}", ord(upper), raw.lower())
        if raw.isdigit() and raw.isascii():
            return _KeyDef(raw, f"Digit{raw}", ord(raw), raw)
        if raw in _PUNCT:
            return _PUNCT[raw]
    raise InputError(f"ไม่รู้จักคีย์ {name!r} (ใช้ตัวอักษร/ตัวเลข/Space/Tab/Shift/F1-F12/ลูกศร)")


def normalize_modifiers(modifiers: list[str] | tuple[str, ...] | None) -> list[str]:
    result: list[str] = []
    for item in modifiers or ():
        name = _ALIASES.get(item.strip().lower(), item.strip().lower())
        if name not in _MOD_BITS:
            raise InputError(f"ไม่รู้จัก modifier {item!r} (ctrl/alt/shift/meta)")
        if name not in result:
            result.append(name)
    return result


def parse_key_chord(chord: str, modifiers: list[str] | None = None) -> tuple[str, list[str]]:
    """Accept ``"q"`` or ``"Ctrl+Shift+Q"`` and return key + modifiers."""

    parts = [part.strip() for part in chord.split("+") if part.strip()]
    if not parts:
        raise InputError("key chord ว่างไม่ได้")
    if len(parts) == 1:
        return parts[0], normalize_modifiers(modifiers)
    return parts[-1], normalize_modifiers([*parts[:-1], *(modifiers or [])])


class _Backend:
    async def press_key(self, key: str, modifiers: list[str], hold_ms: int) -> None: ...
    async def click(self, x: float, y: float, button: str, hold_ms: int) -> None: ...
    async def move(self, x: float, y: float) -> None: ...
    async def type_text(self, text: str) -> None: ...


class _CdpBackend(_Backend):
    def __init__(self, page: Any, viewport: tuple[int, int]) -> None:
        self._page = page
        self._viewport = viewport
        self._session: Any | None = None
        self._lock = asyncio.Lock()

    async def _cdp(self) -> Any:
        if self._session is None:
            async with self._lock:
                if self._session is None:
                    self._session = await self._page.context.new_cdp_session(self._page)
        return self._session

    async def _key_event(self, event_type: str, **params: Any) -> None:
        session = await self._cdp()
        await session.send("Input.dispatchKeyEvent", {"type": event_type, **params})

    async def press_key(self, key: str, modifiers: list[str], hold_ms: int) -> None:
        key_def = _lookup_key(key)
        mods = normalize_modifiers(modifiers)
        if key_def.mod_name:
            mods = [name for name in mods if name != key_def.mod_name]
        mask = 0
        pressed: list[tuple[str, int]] = []
        for name in _MOD_ORDER:
            if name not in mods:
                continue
            mod_def = _MOD_KEYS[name]
            mask |= _MOD_BITS[name]
            pressed.append((name, _MOD_BITS[name]))
            await self._key_event(
                "rawKeyDown", key=mod_def.key, code=mod_def.code, windowsVirtualKeyCode=mod_def.vk,
                nativeVirtualKeyCode=mod_def.vk, modifiers=mask,
            )
        try:
            key_name, text = key_def.key, key_def.text
            if text and len(key_name) == 1 and key_name.isalpha() and "shift" in mods:
                key_name = text = key_name.upper()
            blocked = any(name in mods for name in ("ctrl", "alt", "meta"))
            main_text = text if (text and not blocked) else ""
            main_mask = mask | key_def.mod_bit
            params: dict[str, Any] = {
                "key": key_name, "code": key_def.code, "windowsVirtualKeyCode": key_def.vk,
                "nativeVirtualKeyCode": key_def.vk, "modifiers": main_mask,
            }
            if main_text:
                params["text"] = main_text
                params["unmodifiedText"] = main_text
            await self._key_event("keyDown" if main_text else "rawKeyDown", **params)
            if hold_ms > 0:
                await asyncio.sleep(hold_ms / 1000)
            await self._key_event(
                "keyUp", key=key_name, code=key_def.code, windowsVirtualKeyCode=key_def.vk,
                nativeVirtualKeyCode=key_def.vk,
                modifiers=(main_mask & ~key_def.mod_bit) if key_def.mod_name else mask,
            )
        finally:
            remaining = mask
            for name, bit in reversed(pressed):
                remaining &= ~bit
                mod_def = _MOD_KEYS[name]
                await self._key_event(
                    "keyUp", key=mod_def.key, code=mod_def.code, windowsVirtualKeyCode=mod_def.vk,
                    nativeVirtualKeyCode=mod_def.vk, modifiers=remaining,
                )

    async def _mouse(self, event_type: str, x: float, y: float, **params: Any) -> None:
        session = await self._cdp()
        await session.send("Input.dispatchMouseEvent", {"type": event_type, "x": x, "y": y, **params})

    async def click(self, x: float, y: float, button: str, hold_ms: int) -> None:
        width, height = self._viewport
        px, py = x * width, y * height
        buttons = {"left": 1, "right": 2, "middle": 4}[button]
        await self._mouse("mouseMoved", px, py, button="none", buttons=0)
        await self._mouse("mousePressed", px, py, button=button, buttons=buttons, clickCount=1)
        if hold_ms > 0:
            await asyncio.sleep(hold_ms / 1000)
        await self._mouse("mouseReleased", px, py, button=button, buttons=0, clickCount=1)

    async def move(self, x: float, y: float) -> None:
        width, height = self._viewport
        await self._mouse("mouseMoved", x * width, y * height, button="none", buttons=0)

    async def type_text(self, text: str) -> None:
        session = await self._cdp()
        await session.send("Input.insertText", {"text": text})


class _PlaywrightBackend(_Backend):
    def __init__(self, page: Any, viewport: tuple[int, int]) -> None:
        self._page = page
        self._viewport = viewport

    @staticmethod
    def _name(name: str) -> str:
        key_def = _lookup_key(name)
        if key_def.mod_name:
            return {"ctrl": "Control", "meta": "Meta", "alt": "Alt", "shift": "Shift"}[key_def.mod_name]
        return {" ": "Space"}.get(key_def.key, key_def.key)

    async def press_key(self, key: str, modifiers: list[str], hold_ms: int) -> None:
        mods = normalize_modifiers(modifiers)
        for name in mods:
            await self._page.keyboard.down(self._name(name))
        try:
            await self._page.keyboard.down(self._name(key))
            if hold_ms > 0:
                await asyncio.sleep(hold_ms / 1000)
            await self._page.keyboard.up(self._name(key))
        finally:
            for name in reversed(mods):
                await self._page.keyboard.up(self._name(name))

    async def click(self, x: float, y: float, button: str, hold_ms: int) -> None:
        width, height = self._viewport
        await self._page.mouse.move(x * width, y * height)
        await self._page.mouse.down(button=button)
        if hold_ms > 0:
            await asyncio.sleep(hold_ms / 1000)
        await self._page.mouse.up(button=button)

    async def move(self, x: float, y: float) -> None:
        width, height = self._viewport
        await self._page.mouse.move(x * width, y * height)

    async def type_text(self, text: str) -> None:
        await self._page.keyboard.type(text)


class _OsBackend(_Backend):
    """Optional OS-level fallback; unsuitable for multiple headless accounts."""

    def __init__(self, viewport: tuple[int, int]) -> None:
        try:
            import pyautogui  # type: ignore[import-not-found]
        except ImportError as exc:
            raise InputError("backend=os ต้องติดตั้ง optional extra: pip install '.[os-input]' (pyautogui)") from exc
        self._gui = pyautogui
        self._viewport = viewport
        self._gui.PAUSE = 0.02

    @staticmethod
    def _name(name: str) -> str:
        key_def = _lookup_key(name)
        if key_def.mod_name:
            return key_def.mod_name
        return {" ": "space", "Enter": "enter", "Tab": "tab", "Escape": "esc"}.get(key_def.key, key_def.key.lower())

    async def press_key(self, key: str, modifiers: list[str], hold_ms: int) -> None:
        mods = [self._name(name) for name in normalize_modifiers(modifiers)]
        for name in mods:
            self._gui.keyDown(name)
        try:
            self._gui.keyDown(self._name(key))
            if hold_ms > 0:
                await asyncio.sleep(hold_ms / 1000)
            self._gui.keyUp(self._name(key))
        finally:
            for name in reversed(mods):
                self._gui.keyUp(name)

    async def click(self, x: float, y: float, button: str, hold_ms: int) -> None:
        width, height = self._gui.size()
        px, py = int(x * width), int(y * height)
        self._gui.mouseDown(px, py, button=button)
        if hold_ms > 0:
            await asyncio.sleep(hold_ms / 1000)
        self._gui.mouseUp(px, py, button=button)

    async def move(self, x: float, y: float) -> None:
        width, height = self._gui.size()
        self._gui.moveTo(int(x * width), int(y * height), duration=0.05)

    async def type_text(self, text: str) -> None:
        self._gui.write(text, interval=0.015)


class InputController:
    """Serialized low-level input facade used by the broadcast queue."""

    def __init__(self, backend: _Backend, *, default_hold_ms: int = 60, click_hold_ms: int = 40):
        self._backend = backend
        self._lock = asyncio.Lock()
        self.default_hold_ms = default_hold_ms
        self.click_hold_ms = click_hold_ms

    @classmethod
    def for_page(
        cls,
        page: Any,
        *,
        backend: Literal["cdp", "playwright", "os"] = "cdp",
        viewport: tuple[int, int] = (1280, 720),
        default_hold_ms: int = 60,
        click_hold_ms: int = 40,
    ) -> InputController:
        if backend == "cdp":
            impl: _Backend = _CdpBackend(page, viewport)
        elif backend == "playwright":
            impl = _PlaywrightBackend(page, viewport)
        elif backend == "os":
            impl = _OsBackend(viewport)
        else:
            raise InputError(f"ไม่รู้จัก input backend: {backend}")
        return cls(impl, default_hold_ms=default_hold_ms, click_hold_ms=click_hold_ms)

    async def press_key(self, key: str, modifiers: list[str] | None = None, hold_ms: int | None = None) -> None:
        key_name, mods = parse_key_chord(key, modifiers)
        _lookup_key(key_name)
        hold = self.default_hold_ms if hold_ms is None else max(0, min(int(hold_ms), 10_000))
        async with self._lock:
            try:
                await self._backend.press_key(key_name, mods, hold)
            except InputError:
                raise
            except Exception as exc:
                raise InputError(f"ส่งคีย์ {key_name!r} ไม่สำเร็จ: {type(exc).__name__}") from exc

    async def click(self, x: float, y: float, button: str = "left", hold_ms: int | None = None) -> None:
        if not (0 <= x <= 1 and 0 <= y <= 1):
            raise InputError("พิกัด click ต้องเป็น normalized 0..1")
        if button not in {"left", "right", "middle"}:
            raise InputError("button ต้องเป็น left/right/middle")
        hold = self.click_hold_ms if hold_ms is None else max(0, min(int(hold_ms), 5000))
        async with self._lock:
            try:
                await self._backend.click(float(x), float(y), button, hold)
            except Exception as exc:
                raise InputError(f"ส่ง mouse click ไม่สำเร็จ: {type(exc).__name__}") from exc

    async def move(self, x: float, y: float) -> None:
        if not (0 <= x <= 1 and 0 <= y <= 1):
            raise InputError("พิกัด move ต้องเป็น normalized 0..1")
        async with self._lock:
            try:
                await self._backend.move(float(x), float(y))
            except Exception as exc:
                raise InputError(f"ส่ง mouse move ไม่สำเร็จ: {type(exc).__name__}") from exc

    async def type_text(self, text: str) -> None:
        if len(text) > 256:
            raise InputError("type_text ยาวเกิน 256 ตัวอักษร")
        async with self._lock:
            try:
                await self._backend.type_text(text)
            except Exception as exc:
                raise InputError(f"พิมพ์ข้อความไม่สำเร็จ: {type(exc).__name__}") from exc


__all__ = ["InputController", "InputError", "normalize_modifiers", "parse_key_chord"]
