"""Browser profile lifecycle, optional DOM-only login, view streaming and resource policy.

This module contains no gameplay AI: no OCR/vision, no farming loop and no
automatic reconnect.  An account is opened/reopened only when the user asks.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import psutil

from ..core.config import PROJECT_ROOT, AccountConfig, SelectorConfig, Settings
from ..core.models import (
    STATE_LABELS,
    AccountSnapshot,
    AccountState,
    AccountStats,
    utcnow,
)
from ..core.vault import CredentialVault, VaultError
from .input_controller import InputController, InputError
from .screencast import CdpScreencast

_log = logging.getLogger("nightcamp.browser")


class ProfileError(RuntimeError):
    """Chromium profile launch/close failure."""


class LoginError(RuntimeError):
    """DOM-only auto-fill login did not reach a logged-in state."""


@dataclass(frozen=True, slots=True)
class ResourceUsage:
    pid: int | None = None
    cpu_percent: float = 0.0
    memory_mb: float = 0.0
    process_count: int = 0


def _prepare_browser_temp_dir(profiles_dir: Path) -> Path:
    """Give Playwright a writable temp root under the project data directory.

    On some Windows machines the user's default TEMP directory rejects
    ``mkdtemp`` with EPERM, and Playwright reports only a generic launch error.
    The data directory already holds persistent profiles, so it is a suitable
    place for Playwright artifacts and Chrome temp files as well.
    """

    temp_dir = (profiles_dir.parent / "tmp" / "playwright").resolve()
    temp_dir.mkdir(parents=True, exist_ok=True)
    os.environ["TEMP"] = str(temp_dir)
    os.environ["TMP"] = str(temp_dir)
    return temp_dir


# ---------------------------------------------------------------------------
# DOM helpers (the only game detection: configured CSS selectors, no vision/OCR)
# ---------------------------------------------------------------------------

_VISIBLE_JS = """
(selectors) => {
  const isVisible = (el) => {
    if (!el) return false;
    const style = window.getComputedStyle(el);
    const rect = el.getBoundingClientRect();
    return style.display !== 'none' && style.visibility !== 'hidden'
      && style.visibility !== 'collapse' && parseFloat(style.opacity || '1') > 0
      && rect.width > 1 && rect.height > 1
      && rect.bottom > 0 && rect.right > 0
      && rect.top < window.innerHeight && rect.left < window.innerWidth;
  };
  for (const selector of selectors) {
    let nodes;
    try { nodes = document.querySelectorAll(selector); } catch (e) { continue; }
    for (const node of nodes) if (isVisible(node)) return true;
  }
  return false;
}
"""

_FIRST_VISIBLE_JS = """
(selectors) => {
  const isVisible = (el) => {
    if (!el) return false;
    const style = window.getComputedStyle(el);
    const rect = el.getBoundingClientRect();
    return style.display !== 'none' && style.visibility !== 'hidden'
      && style.visibility !== 'collapse' && parseFloat(style.opacity || '1') > 0
      && rect.width > 1 && rect.height > 1
      && rect.bottom > 0 && rect.right > 0
      && rect.top < window.innerHeight && rect.left < window.innerWidth;
  };
  for (const selector of selectors) {
    let nodes;
    try { nodes = document.querySelectorAll(selector); } catch (e) { continue; }
    for (const node of nodes) if (isVisible(node)) return selector;
  }
  return null;
}
"""


async def dom_visible(page: Any, selectors: list[str]) -> bool:
    try:
        return bool(await page.evaluate(_VISIBLE_JS, selectors))
    except Exception:
        return False


async def first_visible_selector(page: Any, selectors: list[str]) -> str | None:
    try:
        found = await page.evaluate(_FIRST_VISIBLE_JS, selectors)
    except Exception:
        return None
    return str(found) if found else None


# ---------------------------------------------------------------------------
# psutil helpers (per-profile Chromium process tree)
# ---------------------------------------------------------------------------


def _norm_path(value: str | os.PathLike[str]) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(os.fspath(value))))


def _matches_profile(cmdline: list[str], normalized_profile: str) -> bool:
    for arg in cmdline:
        if arg.lower().startswith("--user-data-dir="):
            candidate = arg.split("=", 1)[1].strip().strip('"')
            if _norm_path(candidate) == normalized_profile:
                return True
    return False


def _kill_profile_processes_sync(profile_dir: Path, timeout: float = 4.0) -> int:
    """Terminate only processes whose ``--user-data-dir`` matches this profile."""

    target = _norm_path(profile_dir)
    victims: list[psutil.Process] = []
    for proc in psutil.process_iter(["pid", "cmdline"]):
        try:
            cmdline = proc.info.get("cmdline") or []
            if cmdline and _matches_profile(cmdline, target):
                victims.append(proc)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    for proc in victims:
        try:
            proc.terminate()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    if victims:
        _, alive = psutil.wait_procs(victims, timeout=timeout)
        for proc in alive:
            try:
                proc.kill()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
    return len(victims)


def sample_resources_sync(profiles: Mapping[str, Path]) -> dict[str, ResourceUsage]:
    """Sum CPU/RSS for Chromium processes grouped by profile directory."""

    if not profiles:
        return {}
    by_norm = {_norm_path(path): account_id for account_id, path in profiles.items()}
    totals: dict[str, float] = defaultdict(float)
    memory: dict[str, int] = defaultdict(int)
    counts: dict[str, int] = defaultdict(int)
    roots: dict[str, tuple[float, int]] = {}
    for proc in psutil.process_iter(["pid", "cmdline", "memory_info", "cpu_percent", "create_time"]):
        try:
            cmdline = proc.info.get("cmdline") or []
            if not cmdline:
                continue
            for normalized, account_id in by_norm.items():
                if not _matches_profile(cmdline, normalized):
                    continue
                counts[account_id] += 1
                totals[account_id] += float(proc.info.get("cpu_percent") or 0.0)
                mem = proc.info.get("memory_info")
                if mem is not None:
                    memory[account_id] += int(getattr(mem, "rss", 0))
                if not any(arg.startswith("--type=") for arg in cmdline):
                    created = float(proc.info.get("create_time") or time.time())
                    current = roots.get(account_id)
                    if current is None or created < current[0]:
                        roots[account_id] = (created, int(proc.info.get("pid") or 0))
                break
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    result: dict[str, ResourceUsage] = {}
    for account_id, count in counts.items():
        root = roots.get(account_id)
        result[account_id] = ResourceUsage(
            pid=root[1] if root else None,
            cpu_percent=round(totals[account_id], 1),
            memory_mb=round(memory[account_id] / (1024 * 1024), 1),
            process_count=count,
        )
    return result


# ---------------------------------------------------------------------------
# One persistent Chromium profile + screen/input/lifecycle
# ---------------------------------------------------------------------------


class BrowserProfile:
    """A persistent context/page and its on-demand CDP screencast and resource state."""

    def __init__(
        self,
        manager: ProfileManager,
        account_id: str,
        context: Any,
        page: Any,
        profile_dir: Path,
        viewport: tuple[int, int],
        input_controller: InputController,
    ) -> None:
        self.manager = manager
        self.account_id = account_id
        self.context = context
        self.page = page
        self.profile_dir = profile_dir
        self.viewport = viewport
        self.input = input_controller
        self.on_frame: Callable[[bytes, dict[str, Any]], None] | None = None
        self.closed_event = asyncio.Event()
        self.closed = False
        self.crashed = False
        self.view_fps = 0
        self.lifecycle: Literal["active", "throttled", "frozen"] = "active"
        self._closing = False
        self._unexpected_notified = False
        self._screencast: CdpScreencast | None = None
        self._cdp: Any | None = None
        self._cdp_lock = asyncio.Lock()
        self._screencast_lock = asyncio.Lock()
        self._cpu_rate: float | None = None
        context.on("close", self._handle_context_close)
        page.on("crash", self._handle_crash)
        page.on("close", self._handle_page_close)

    def mark_closing(self) -> None:
        self._closing = True

    def mark_closed(self) -> None:
        self.closed = True
        self.closed_event.set()

    def is_alive(self) -> bool:
        return not self.closed and not self.closed_event.is_set() and not self.page.is_closed()

    def active_view_fps(self) -> int:
        if self._screencast is not None and self._screencast.running:
            return self._screencast.fps
        return 0

    def _notify_unexpected(self, crashed: bool) -> None:
        if self._closing or self._unexpected_notified:
            return
        self._unexpected_notified = True
        self.closed = True
        self.closed_event.set()
        try:
            self.manager.handle_profile_closed(self, crashed=crashed)
        except Exception as exc:
            _log.debug("handle_profile_closed error: %s", type(exc).__name__)

    def _handle_context_close(self, *_: Any) -> None:
        self.closed = True
        self.closed_event.set()
        self._notify_unexpected(False)

    def _handle_crash(self, *_: Any) -> None:
        self.crashed = True
        self.closed = True
        self.closed_event.set()
        self._notify_unexpected(True)

    def _handle_page_close(self, *_: Any) -> None:
        self.closed = True
        self.closed_event.set()
        self._notify_unexpected(False)

    async def cdp(self) -> Any:
        if self._cdp is None:
            async with self._cdp_lock:
                if self._cdp is None:
                    self._cdp = await self.context.new_cdp_session(self.page)
        return self._cdp

    async def set_cpu_throttle(self, rate: float) -> None:
        new_rate = max(1.0, float(rate))
        if self._cpu_rate is not None and abs(new_rate - self._cpu_rate) < 0.001:
            return
        cdp = await self.cdp()
        await asyncio.wait_for(cdp.send("Emulation.setCPUThrottlingRate", {"rate": new_rate}), timeout=3.0)
        self._cpu_rate = new_rate

    async def set_frozen(self, frozen: bool) -> None:
        cdp = await self.cdp()
        await asyncio.wait_for(
            cdp.send("Page.setWebLifecycleState", {"state": "frozen" if frozen else "active"}),
            timeout=3.0,
        )
        self.lifecycle = "frozen" if frozen else "active"
        if not frozen:
            self._cpu_rate = None

    async def start_screencast(self, fps: int) -> None:
        async with self._screencast_lock:
            if self._screencast is None:
                self._screencast = CdpScreencast(
                    self.page,
                    settings=self.manager.screencast_settings,
                    fps=fps,
                    viewport=self.viewport,
                    on_frame=self._forward_frame,
                )
            if not self._screencast.running:
                await self._screencast.start()
            self._screencast.update_fps(fps)

    async def stop_screencast(self) -> None:
        async with self._screencast_lock:
            screencast, self._screencast = self._screencast, None
        if screencast is not None:
            try:
                await screencast.stop()
            except Exception as exc:
                _log.debug("stop screencast error: %s", type(exc).__name__)

    def _forward_frame(self, data: bytes, metadata: dict[str, Any]) -> None:
        callback = self.on_frame
        if callback is not None:
            callback(data, metadata)


class ProfileManager:
    """Owns Playwright, persistent Chromium profiles, resources and hidden-tile policy."""

    BASE_ARGS: tuple[str, ...] = (
        "--disable-background-networking",
        "--disable-component-update",
        "--disable-default-apps",
        "--disable-sync",
        "--disable-domain-reliability",
        "--metrics-recording-only",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-client-side-phishing-detection",
        "--disable-popup-blocking",
        "--disable-prompt-on-repost",
        "--disable-hang-monitor",
        "--disable-ipc-flooding-protection",
        "--disable-breakpad",
        "--disable-crash-reporter",
        "--disable-background-timer-throttling",
        "--disable-backgrounding-occluded-windows",
        "--disable-renderer-backgrounding",
        "--autoplay-policy=no-user-gesture-required",
        "--disable-features=Translate,MediaRouter,OptimizationHints,InterestFeedContentSuggestions",
    )

    def __init__(self, settings: Settings, profiles_dir: Path) -> None:
        self.browser_settings = settings.browser
        self.screencast_settings = settings.screencast
        self.input_settings = settings.input
        self.profiles_dir = profiles_dir.resolve()
        self._temp_dir = _prepare_browser_temp_dir(self.profiles_dir)
        local_browsers = (PROJECT_ROOT / ".browsers").resolve()
        if not os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "").strip() and local_browsers.is_dir():
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(local_browsers)
        self.on_profile_lost: Callable[[str, bool], None] | None = None
        self._pw: Any | None = None
        self._pw_cm: Any | None = None
        self._pw_lock = asyncio.Lock()
        self._launch_semaphore = asyncio.Semaphore(self.browser_settings.max_concurrent_starts)
        self._stagger_lock = asyncio.Lock()
        self._last_launch_at = 0.0
        self._profiles: dict[str, BrowserProfile] = {}
        self._hidden_tasks: dict[str, asyncio.Task[None]] = {}
        # AccountSession.start() waits on this gate before launch+login, serialising both.
        self.start_gate = asyncio.Semaphore(self.browser_settings.max_concurrent_starts)
        self._warned_freeze = False

    # ------------------------------------------------------------------ launch

    def get(self, account_id: str) -> BrowserProfile | None:
        return self._profiles.get(account_id)

    def _profile_dir(self, account_id: str) -> Path:
        safe_id = "".join(ch for ch in account_id if ch.isalnum() or ch in "_-")
        if safe_id != account_id or not safe_id:
            raise ProfileError("account id ไม่ปลอดภัยสำหรับชื่อโฟลเดอร์ profile")
        profile_dir = (self.profiles_dir / safe_id).resolve()
        if not profile_dir.is_relative_to(self.profiles_dir):
            raise ProfileError("profile path อยู่นอก profiles_dir")
        return profile_dir

    async def _ensure_playwright(self) -> Any:
        if self._pw is not None:
            return self._pw
        async with self._pw_lock:
            if self._pw is not None:
                return self._pw
            try:
                from playwright.async_api import async_playwright
            except ImportError as exc:
                raise ProfileError("ไม่พบแพ็กเกจ playwright — รัน pip install -e .") from exc
            self._pw_cm = async_playwright()
            try:
                self._pw = await self._pw_cm.start()
            except Exception as exc:
                self._pw_cm = None
                raise ProfileError(
                    f"เริ่ม Playwright driver ไม่สำเร็จ: {type(exc).__name__}: {str(exc)[:200]}"
                ) from exc
            return self._pw

    def _build_args(self) -> list[str]:
        s = self.browser_settings
        args = list(self.BASE_ARGS)
        args.append(f"--disk-cache-size={s.cache_size_mb * 1024 * 1024}")
        args.append("--media-cache-size=16777216")
        args.append("--js-flags=--max-old-space-size=512")
        if s.mute_audio:
            args.append("--mute-audio")
        if s.disable_extensions:
            args.append("--disable-extensions")
        args.extend(s.extra_args)
        return args

    async def _wait_for_stagger(self) -> None:
        stagger = self.browser_settings.launch_stagger_seconds
        if stagger <= 0:
            return
        async with self._stagger_lock:
            elapsed = time.monotonic() - self._last_launch_at
            remaining = stagger - elapsed
            if self._last_launch_at and remaining > 0:
                await asyncio.sleep(remaining)
            self._last_launch_at = time.monotonic()

    async def open_profile(self, account: AccountConfig) -> BrowserProfile:
        """Launch a separate persistent Chromium context for one account."""

        existing = self._profiles.get(account.id)
        if existing is not None and existing.is_alive():
            raise ProfileError(f"บัญชี {account.id} มี browser profile ทำงานอยู่แล้ว")
        profile_dir = self._profile_dir(account.id)
        async with self._launch_semaphore:
            await self._wait_for_stagger()
            profile_dir.mkdir(parents=True, exist_ok=True)
            context: Any | None = None
            try:
                pw = await self._ensure_playwright()
                s = self.browser_settings
                vp = s.viewport
                kwargs: dict[str, Any] = {
                    "user_data_dir": str(profile_dir),
                    "headless": s.headless,
                    "args": self._build_args(),
                    "viewport": {"width": vp.width, "height": vp.height},
                    "screen": {"width": vp.width, "height": vp.height},
                    "device_scale_factor": s.device_scale_factor,
                    "locale": s.locale,
                    "timezone_id": s.timezone_id,
                    "ignore_https_errors": s.ignore_https_errors,
                    "accept_downloads": False,
                }
                if s.user_agent:
                    kwargs["user_agent"] = s.user_agent
                if s.channel and s.executable_path:
                    _log.warning("ตั้งทั้ง browser.channel และ executable_path — จะใช้ executable_path")
                if s.executable_path:
                    kwargs["executable_path"] = s.executable_path
                elif s.channel:
                    kwargs["channel"] = s.channel
                try:
                    context = await pw.chromium.launch_persistent_context(**kwargs)
                except Exception as exc:
                    hint = ""
                    detail = " ".join(str(exc).split()) or type(exc).__name__
                    if len(detail) > 600:
                        detail = detail[:600] + "…"
                    lower = detail.lower()
                    if "executable doesn't exist" in lower or "playwright install" in lower:
                        hint = " — รัน `python -m playwright install chromium` ก่อน"
                    raise ProfileError(f"เปิด Chromium สำหรับ {account.id} ไม่สำเร็จ: {detail}{hint}") from exc
                context.set_default_timeout(s.default_timeout_ms)
                context.set_default_navigation_timeout(s.navigation_timeout_ms)
                pages = context.pages
                page = pages[0] if pages else await context.new_page()
                try:
                    input_controller = InputController.for_page(
                        page,
                        backend=self.input_settings.backend,
                        viewport=(vp.width, vp.height),
                        default_hold_ms=self.input_settings.default_hold_ms,
                        click_hold_ms=self.input_settings.click_hold_ms,
                    )
                except Exception:
                    await context.close()
                    raise
                profile = BrowserProfile(
                    self, account.id, context, page, profile_dir, (vp.width, vp.height), input_controller
                )
                self._profiles[account.id] = profile
                _log.info("เปิด browser profile %s (headless=%s)", account.id, s.headless)
                return profile
            except ProfileError:
                await asyncio.to_thread(_kill_profile_processes_sync, profile_dir)
                raise
            except Exception as exc:
                if context is not None:
                    try:
                        await context.close()
                    except Exception:
                        pass
                await asyncio.to_thread(_kill_profile_processes_sync, profile_dir)
                detail = " ".join(str(exc).split())[:300] or type(exc).__name__
                raise ProfileError(f"เปิด browser สำหรับ {account.id} ไม่สำเร็จ: {detail}") from exc

    async def close_profile(self, account_id: str) -> None:
        """Close a context gracefully; force-kill only processes of this profile on timeout."""

        self._cancel_hidden(account_id)
        profile = self._profiles.pop(account_id, None)
        if profile is None:
            return
        profile.mark_closing()
        try:
            await profile.stop_screencast()
        except Exception as exc:
            _log.debug("stop screencast on close error: %s", type(exc).__name__)
        timeout = self.browser_settings.stop_timeout_seconds
        failed = False
        try:
            await asyncio.wait_for(profile.context.close(), timeout=timeout)
        except TimeoutError:
            failed = True
            _log.warning("ปิด context %s ไม่ทันภายใน %.1fs — จะ force kill process ของ profile นี้", account_id, timeout)
        except Exception as exc:
            failed = True
            _log.debug("context.close(%s) error: %s", account_id, type(exc).__name__)
        finally:
            profile.mark_closed()
        if failed:
            killed = await asyncio.to_thread(_kill_profile_processes_sync, profile.profile_dir)
            if killed:
                _log.warning("force kill Chromium %d process สำหรับ %s", killed, account_id)
        _log.info("ปิด browser profile %s เรียบร้อย", account_id)

    # ------------------------------------------------------------------ hidden-tile policy

    def _cancel_hidden(self, account_id: str) -> None:
        task = self._hidden_tasks.pop(account_id, None)
        if task is not None and not task.done():
            task.cancel()

    def handle_profile_closed(self, profile: BrowserProfile, *, crashed: bool) -> None:
        """Called by BrowserProfile on an unexpected page/context close; never auto-restarts."""

        self._cancel_hidden(profile.account_id)
        if self._profiles.get(profile.account_id) is profile:
            self._profiles.pop(profile.account_id, None)
        callback = self.on_profile_lost
        if callback is not None:
            try:
                callback(profile.account_id, crashed)
            except Exception as exc:
                _log.warning("on_profile_lost callback error: %s", type(exc).__name__)

    def schedule_hidden(self, account_id: str) -> None:
        """Schedule CPU throttling/freezing after the hidden delay if there is still no viewer."""

        profile = self._profiles.get(account_id)
        if profile is None or not profile.is_alive() or profile.view_fps > 0:
            return
        self._cancel_hidden(account_id)
        self._hidden_tasks[account_id] = asyncio.create_task(
            self._hidden_after(account_id, profile, self.browser_settings.hidden_delay_seconds),
            name=f"nightcamp-hidden-policy-{account_id}",
        )

    async def _hidden_after(self, account_id: str, profile: BrowserProfile, delay: float) -> None:
        try:
            await asyncio.sleep(max(0.0, delay))
            if self._profiles.get(account_id) is not profile or profile.view_fps > 0 or not profile.is_alive():
                return
            await self._apply_hidden(profile)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            _log.debug("hidden policy error (%s): %s", account_id, type(exc).__name__)
        finally:
            if self._hidden_tasks.get(account_id) is asyncio.current_task():
                self._hidden_tasks.pop(account_id, None)

    async def _apply_hidden(self, profile: BrowserProfile) -> None:
        bs = self.browser_settings
        try:
            if bs.hidden_mode == "freeze":
                await profile.set_cpu_throttle(bs.background_cpu_throttle)
                try:
                    await profile.set_frozen(True)
                    _log.debug("freeze hidden profile %s", profile.account_id)
                    return
                except Exception as exc:
                    if not self._warned_freeze:
                        self._warned_freeze = True
                        _log.warning(
                            "Page.setWebLifecycleState(frozen) ใช้ไม่ได้ (%s) — fallback เป็น CPU throttling %.1fx",
                            type(exc).__name__,
                            bs.background_cpu_throttle,
                        )
            await profile.set_cpu_throttle(bs.background_cpu_throttle)
            profile.lifecycle = "throttled"
        except Exception as exc:
            _log.debug("apply hidden policy error: %s", type(exc).__name__)

    async def wake(self, account_id: str, reason: str = "") -> bool:
        """Thaw/restore a hidden profile before viewing or sending manual input."""

        profile = self._profiles.get(account_id)
        if profile is None or not profile.is_alive():
            return False
        self._cancel_hidden(account_id)
        if profile.lifecycle == "frozen":
            try:
                await profile.set_frozen(False)
            except Exception as exc:
                _log.warning("ปลุก profile %s จาก frozen ไม่สำเร็จ: %s", account_id, type(exc).__name__)
                return False
        try:
            await profile.set_cpu_throttle(self.browser_settings.viewed_cpu_throttle)
        except Exception as exc:
            _log.debug("wake CPU throttle error (%s): %s", account_id, type(exc).__name__)
        profile.lifecycle = "active"
        if reason:
            _log.debug("wake %s (%s)", account_id, reason)
        return True

    async def set_view(self, account_id: str, fps: int) -> None:
        """Start/stop on-demand CDP screencast and update hidden-tile policy."""

        profile = self._profiles.get(account_id)
        if profile is None or not profile.is_alive():
            return
        maximum = self.screencast_settings.max_fps
        value = max(0, min(int(fps), maximum))
        if 0 < value < 2:
            value = 2
        profile.view_fps = value
        try:
            if value > 0:
                self._cancel_hidden(account_id)
                if not await self.wake(account_id, "view"):
                    return
                await profile.start_screencast(value)
            else:
                await profile.stop_screencast()
                self.schedule_hidden(account_id)
        except Exception as exc:
            _log.warning("ตั้ง view ของ %s เป็น %d fps ไม่สำเร็จ: %s", account_id, value, type(exc).__name__)
            try:
                await profile.stop_screencast()
            except Exception:
                pass
            self.schedule_hidden(account_id)

    # ------------------------------------------------------------------ resources / shutdown

    async def sample_resources(self) -> dict[str, ResourceUsage]:
        profiles = {account_id: profile.profile_dir for account_id, profile in self._profiles.items()}
        if not profiles:
            return {}
        try:
            return await asyncio.to_thread(sample_resources_sync, profiles)
        except Exception as exc:
            _log.debug("sample_resources error: %s", type(exc).__name__)
            return {}

    async def close_all(self) -> None:
        for account_id in list(self._profiles):
            try:
                await self.close_profile(account_id)
            except Exception as exc:
                _log.warning("ปิด profile %s ตอน shutdown ล้มเหลว: %s", account_id, type(exc).__name__)

    async def shutdown(self) -> None:
        await self.close_all()
        async with self._pw_lock:
            pw, self._pw = self._pw, None
            cm, self._pw_cm = self._pw_cm, None
            if pw is not None:
                try:
                    await pw.stop()
                except Exception as exc:
                    _log.debug("Playwright stop error: %s", type(exc).__name__)
            if cm is not None:
                try:
                    await cm.__aexit__(None, None, None)
                except Exception:
                    pass


# ---------------------------------------------------------------------------
# Account session: connection lifecycle (no gameplay state machine)
# ---------------------------------------------------------------------------


class AccountSession:
    """Connection state for one account plus optional DOM-only auto-fill login."""

    def __init__(
        self,
        account: AccountConfig,
        manager: ProfileManager,
        vault: CredentialVault,
        settings: Settings,
        selectors: SelectorConfig,
        *,
        log_callback: Callable[[str, str, str, str], None],
        frame_callback: Callable[[str, bytes, dict[str, Any]], None],
        on_change: Callable[[], None],
    ) -> None:
        self.account = account.model_copy(deep=True)
        self.id = account.id
        self.manager = manager
        self.vault = vault
        self.settings = settings
        self.selectors = selectors
        self._log_cb = log_callback
        self._frame_cb = frame_callback
        self._on_change = on_change
        self.state = AccountState.OFFLINE
        self.message = "ออฟไลน์"
        self.error: str | None = None
        self.profile: BrowserProfile | None = None
        self.viewers = 0
        self.stats = AccountStats()
        self.resource = ResourceUsage()
        self._task: asyncio.Task[None] | None = None
        self._started_at = None
        self._updated_at = utcnow()
        self._has_credentials = self._check_credentials()

    # ------------------------------------------------------------------ small helpers

    def _check_credentials(self) -> bool:
        try:
            return self.vault.exists(self.account.credential_name)
        except VaultError:
            return False

    def refresh_account(self, account: AccountConfig) -> None:
        self.account = account.model_copy(deep=True)
        self._has_credentials = self._check_credentials()
        self._touch()

    def _touch(self) -> None:
        self._updated_at = utcnow()
        try:
            self._on_change()
        except Exception:
            pass

    def _log(self, level: str, message: str, *, source: str = "account") -> None:
        try:
            self._log_cb(self.id, level.upper(), str(message)[:1000], source)
        except Exception as exc:
            _log.debug("account log callback error: %s", type(exc).__name__)

    def _set_state(self, state: AccountState, message: str, error: str | None = None) -> None:
        self.state = state
        self.message = message
        self.error = error
        self._touch()

    # ------------------------------------------------------------------ public controls

    @property
    def is_busy(self) -> bool:
        return self._task is not None and not self._task.done()

    def request_start(self) -> bool:
        """Schedule one launch+login attempt; returns False when busy/online."""

        if self.is_busy or self.state in {AccountState.STARTING, AccountState.LOGGING_IN, AccountState.ONLINE}:
            return False
        self._task = asyncio.create_task(self._start_flow(), name=f"nightcamp-account-{self.id}")
        return True

    async def _start_flow(self) -> None:
        try:
            async with self.manager.start_gate:
                self.error = None
                self._started_at = utcnow()
                self._set_state(AccountState.STARTING, "กำลังเปิด Chromium (คิวเริ่มระบบ)…")
                await self.manager.close_profile(self.id)
                self.profile = None
                profile = await self.manager.open_profile(self.account)
                self.profile = profile
                profile.on_frame = self._on_frame
                url = self.account.game_url or self.settings.runtime.game_url
                self._set_state(AccountState.STARTING, "กำลังโหลดหน้าเกม…")
                await profile.page.goto(
                    url,
                    wait_until="domcontentloaded",
                    timeout=self.settings.browser.navigation_timeout_ms,
                )
                wait = self.settings.browser.wait_after_navigation_seconds
                if wait > 0:
                    await asyncio.sleep(wait)
                self._set_state(AccountState.LOGGING_IN, "ตรวจสอบสถานะ login…")
                await self._login_flow(profile)
        except asyncio.CancelledError:
            await self._close_own_profile()
            raise
        except LoginError as exc:
            # Keep the browser available for Live View/manual assistance; user presses Start/Retry to reopen.
            self.stats.errors += 1
            self._set_state(AccountState.ERROR, "เข้าสู่ระบบไม่สำเร็จ — แก้ไขแล้วกดเริ่มใหม่", str(exc)[:600])
            self._log("WARNING", f"login ไม่สำเร็จ: {str(exc)[:400]}")
        except Exception as exc:
            reason = str(exc)[:600] or type(exc).__name__
            await self._close_own_profile()
            self.stats.errors += 1
            self._set_state(AccountState.ERROR, "เปิดบัญชีไม่สำเร็จ — กดเริ่มใหม่ได้", reason)
            self._log("ERROR", f"เปิดบัญชีไม่สำเร็จ: {reason}")
        finally:
            self._touch()
            if self.profile is not None and self.profile.is_alive():
                self.manager.schedule_hidden(self.id)

    async def _close_own_profile(self) -> None:
        self.profile = None
        try:
            await self.manager.close_profile(self.id)
        except Exception as exc:
            _log.debug("close own profile error: %s", type(exc).__name__)

    async def stop(self) -> None:
        """Cancel a start/login in progress and close this account's browser profile."""

        task, self._task = self._task, None
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                _log.debug("account start task ended with error on stop: %s", type(exc).__name__)
        self.profile = None
        await self.manager.close_profile(self.id)
        self._started_at = None
        self.error = None
        self._set_state(AccountState.OFFLINE, "ออฟไลน์")

    def handle_profile_lost(self, crashed: bool) -> None:
        """Unexpected close/crash: mark ERROR and let the user restart. Never auto-reconnect."""

        self.profile = None
        self.stats.errors += 1
        reason = "Chromium ถูกปิดหรือ crash ระหว่างใช้งาน" if crashed else "Chromium ถูกปิดโดยไม่คาดคิด"
        self._set_state(AccountState.ERROR, "บราวเซอร์หลุด — กดเริ่ม/รีสตาร์ตเอง (ไม่มี auto-reconnect)", reason)
        self._log("WARNING", f"{reason} — ไม่ reconnect อัตโนมัติ")

    # ------------------------------------------------------------------ login (DOM selectors only)

    async def _login_flow(self, profile: BrowserProfile) -> None:
        selectors = self.selectors
        page = profile.page
        login_timeout = self.settings.browser.login_timeout_seconds
        if await dom_visible(page, selectors.logged_in):
            self._login_success("พบสถานะ logged_in แล้ว (ใช้ session เดิมใน profile)")
            return

        # Wait for the page to render either the login form or the logged-in marker.
        deadline = time.monotonic() + login_timeout
        while time.monotonic() < deadline:
            if not profile.is_alive():
                raise LoginError("browser ถูกปิดระหว่างตรวจหน้า login")
            if await dom_visible(page, selectors.logged_in):
                self._login_success("พบสถานะ logged_in หลังหน้าเกมโหลด")
                return
            if await dom_visible(page, selectors.login_form) or await first_visible_selector(
                page, selectors.login_username
            ):
                break
            await asyncio.sleep(0.4)
        else:
            raise LoginError(
                f"ไม่พบฟอร์ม login หรือสถานะ logged_in ภายใน {login_timeout:.0f}s — "
                "ตรวจ selectors.yaml ให้ตรงกับ DOM ของ Nightcamp"
            )

        # If a captcha/2FA challenge is visible, do not attempt to bypass it: wait for the human.
        if await dom_visible(page, selectors.captcha):
            self._set_state(
                AccountState.LOGGING_IN,
                "พบ captcha/2FA — แก้ไขผ่าน Live View แล้วระบบจะตรวจสถานะต่อ",
            )
            self._log("INFO", "พบ captcha/2FA — หยุดรอผู้ใช้แก้ไขผ่าน Live View (ไม่พยายามข้าม)")
            manual_deadline = time.monotonic() + self.settings.browser.manual_login_timeout_seconds
            while time.monotonic() < manual_deadline:
                if not profile.is_alive():
                    raise LoginError("browser ถูกปิดระหว่างรอ captcha/2FA")
                if await dom_visible(page, selectors.logged_in):
                    self._login_success("ผ่าน captcha/2FA และเข้าสู่ระบบแล้ว")
                    return
                if not await dom_visible(page, selectors.captcha):
                    break
                await asyncio.sleep(0.6)
            else:
                raise LoginError(
                    f"หมดเวลารอ captcha/2FA ({self.settings.browser.manual_login_timeout_seconds:.0f}s) — กดเริ่มใหม่ได้"
                )

        try:
            credential = self.vault.get(self.account.credential_name)
        except VaultError as exc:
            raise LoginError(
                f"ไม่พบ credential {self.account.credential_name!r} ใน vault — "
                "เพิ่ม/แก้รหัสผ่านในหน้าจัดการบัญชี (หรือ launcher.py vault set)"
            ) from exc

        username_selector = await first_visible_selector(page, selectors.login_username)
        password_selector = await first_visible_selector(page, selectors.login_password)
        if not username_selector or not password_selector:
            raise LoginError(
                "พบหน้า login แต่ไม่พบช่อง username/password — ตรวจ selectors.login_username/login_password"
            )
        try:
            await page.locator(username_selector).first.fill(credential.username, timeout=2500)
            await page.locator(password_selector).first.fill(credential.password, timeout=2500)
            submit_selector = await first_visible_selector(page, selectors.login_submit)
            if submit_selector:
                await page.locator(submit_selector).first.click(timeout=2500)
            else:
                await page.locator(password_selector).first.press("Enter", timeout=2500)
        except Exception as exc:
            # Never include field values or Playwright call logs (they could contain secrets).
            raise LoginError(f"กรอกฟอร์ม login ไม่สำเร็จ: {type(exc).__name__}") from exc
        self._log("INFO", f"กรอก credential จาก vault และส่งฟอร์ม login (ref {self.account.credential_name})")
        self._set_state(AccountState.LOGGING_IN, "ส่งฟอร์ม login แล้ว — รอตรวจสอบสถานะ")

        deadline = time.monotonic() + login_timeout
        while time.monotonic() < deadline:
            if not profile.is_alive():
                raise LoginError("browser ถูกปิดหลังส่งฟอร์ม login")
            if await dom_visible(page, selectors.logged_in):
                self._login_success("ส่งฟอร์ม login สำเร็จและพบสถานะ logged_in")
                return
            await asyncio.sleep(0.5)
        raise LoginError(
            f"ส่งฟอร์ม login แล้วแต่ไม่พบสถานะ logged_in ภายใน {login_timeout:.0f}s — "
            "ตรวจรหัสผ่าน, selectors.logged_in และหน้า login ของเกม"
        )

    def _login_success(self, message: str) -> None:
        self.stats.logins += 1
        self._has_credentials = self._check_credentials()
        self._set_state(AccountState.ONLINE, "ออนไลน์")
        self._log("INFO", message)

    # ------------------------------------------------------------------ view / frame / input hooks

    async def set_view_fps(self, fps: int) -> None:
        await self.manager.set_view(self.id, fps)

    def _on_frame(self, data: bytes, metadata: dict[str, Any]) -> None:
        self.stats.frames_sent += 1
        try:
            self._frame_cb(self.id, data, metadata)
        except Exception as exc:
            _log.debug("frame callback error: %s", type(exc).__name__)

    async def prepare_for_input(self) -> None:
        """Wake this account if frozen/throttled before a manual input action."""

        profile = self.profile
        if profile is None or not profile.is_alive():
            raise InputError("บัญชียังไม่ได้เปิด browser — กดเริ่มก่อน")
        ok = await self.manager.wake(self.id, "manual input")
        if not ok:
            raise InputError("ปลุกหน้าเกมไม่สำเร็จ (browser อาจปิดไปแล้ว)")
        self.manager._cancel_hidden(self.id)

    def finish_for_input(self) -> None:
        if self.profile is not None and self.profile.is_alive():
            self.manager.schedule_hidden(self.id)

    def record_action(self, kind: str) -> None:
        if kind == "key":
            self.stats.keys_sent += 1
        elif kind in {"click", "move"}:
            self.stats.clicks_sent += 1
        elif kind == "macro":
            self.stats.macros_run += 1
        self._touch()

    def record_job(self, success: bool) -> None:
        self.stats.jobs += 1
        if not success:
            self.stats.errors += 1
        self._touch()

    def apply_resource_usage(self, usage: ResourceUsage | None) -> None:
        self.resource = usage or ResourceUsage()
        self._touch()

    def to_snapshot(self, *, worker_id: str, worker_name: str) -> AccountSnapshot:
        profile = self.profile
        alive = profile is not None and profile.is_alive()
        state = self.state
        return AccountSnapshot(
            id=self.id,
            name=self.account.display_name or self.id,
            username=self.account.username,
            role=self.account.role,
            tags=list(self.account.tags),
            enabled=self.account.enabled,
            worker_id=worker_id,
            worker_name=worker_name,
            state=state,
            state_label=STATE_LABELS[state],
            online=state == AccountState.ONLINE,
            lifecycle=profile.lifecycle if alive and profile is not None else "offline",
            message=self.message,
            error=self.error,
            has_credentials=self._has_credentials,
            pid=self.resource.pid,
            cpu_percent=self.resource.cpu_percent,
            memory_mb=self.resource.memory_mb,
            process_count=self.resource.process_count,
            view_fps=profile.active_view_fps() if alive and profile is not None else 0,
            viewers=self.viewers,
            started_at=self._started_at,
            updated_at=self._updated_at,
            stats=self.stats.model_copy(deep=True),
        )


__all__ = [
    "AccountSession",
    "BrowserProfile",
    "LoginError",
    "ProfileError",
    "ProfileManager",
    "ResourceUsage",
    "dom_visible",
    "first_visible_selector",
    "sample_resources_sync",
]
