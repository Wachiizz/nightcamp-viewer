"""Execute a constrained quick macro exactly once when the user triggers it."""

from __future__ import annotations

import asyncio
from typing import Any

from ..browser.input_controller import InputError
from ..core.config import MacroStep, QuickMacro


class MacroActionError(RuntimeError):
    """A quick macro step could not be completed on an account."""


async def _click_first_visible(page: Any, selectors: list[str]) -> bool:
    """Click the first visible DOM element, trying selectors in configured order."""

    for selector in selectors:
        locator = page.locator(selector).first
        try:
            if await locator.is_visible(timeout=120):
                await locator.click(timeout=1800)
                return True
        except Exception:
            continue
    return False


class QuickMacroRunner:
    """Runs one QuickMacro on one browser profile; never subscribes to timers/events."""

    def __init__(self, *, timeout_seconds: float = 20.0) -> None:
        self.timeout_seconds = timeout_seconds

    async def execute(self, profile: Any, macro: QuickMacro) -> None:
        if not profile.is_alive():
            raise MacroActionError("browser profile ไม่ได้เปิดอยู่")
        try:
            async with asyncio.timeout(self.timeout_seconds):
                for index, step in enumerate(macro.steps, start=1):
                    try:
                        await self._run_step(profile, step)
                    except MacroActionError:
                        raise
                    except InputError as exc:
                        raise MacroActionError(f"step {index} ({step.type}): {exc}") from exc
                    except Exception as exc:
                        raise MacroActionError(f"step {index} ({step.type}) ล้มเหลว: {type(exc).__name__}") from exc
        except TimeoutError as exc:
            raise MacroActionError(f"macro {macro.id!r} ใช้เวลานานเกิน {self.timeout_seconds:.0f}s") from exc

    async def _run_step(self, profile: Any, step: MacroStep) -> None:
        if step.type == "key":
            assert step.key is not None
            await profile.input.press_key(step.key, step.modifiers, step.hold_ms)
            return
        if step.type == "click_selector":
            clicked = False
            if step.selectors:
                clicked = await _click_first_visible(profile.page, step.selectors)
            if clicked:
                return
            if step.fallback_key:
                await profile.input.press_key(step.fallback_key, step.modifiers, step.hold_ms)
                return
            raise MacroActionError(
                "ไม่พบ selector ที่มองเห็นได้: " + ", ".join(step.selectors[:4])
            )
        if step.type == "click":
            assert step.x is not None and step.y is not None
            await profile.input.click(step.x, step.y, step.button, step.hold_ms or None)
            return
        if step.type == "move":
            assert step.x is not None and step.y is not None
            await profile.input.move(step.x, step.y)
            return
        if step.type == "wait":
            await asyncio.sleep(step.duration_ms / 1000)
            return
        if step.type == "text":
            assert step.text is not None
            await profile.input.type_text(step.text)
            return
        raise MacroActionError(f"ไม่รู้จัก macro step: {step.type}")


__all__ = ["MacroActionError", "QuickMacroRunner"]
