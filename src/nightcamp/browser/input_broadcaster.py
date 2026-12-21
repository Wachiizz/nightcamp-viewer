"""User-triggered input broadcast queue: target resolution, rate limit, quick macros.

No timers or event listeners generate input automatically.  Every job originates
from an explicit button click / hotkey / REST command from the human user.
"""

from __future__ import annotations

import asyncio
import itertools
import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ..core.config import InputSettings, MacrosFile, QuickMacro
from ..core.models import AccountState, BroadcastError, utcnow
from ..macros.quick_macros import MacroActionError, QuickMacroRunner
from .input_controller import InputError

_log = logging.getLogger("nightcamp.broadcast")


@dataclass(slots=True)
class BroadcastJob:
    id: int
    kind: str
    kwargs: dict[str, Any]
    targets: list[Any]
    created_at: float = field(default_factory=time.monotonic)


def _number(payload: dict[str, Any], name: str, low: float, high: float, *, required: bool = False) -> float | None:
    raw = payload.get(name)
    if raw is None:
        if required:
            raise BroadcastError(f"ต้องระบุ {name}")
        return None
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise BroadcastError(f"{name} ต้องเป็นตัวเลข")
    value = float(raw)
    if not (low <= value <= high):
        raise BroadcastError(f"{name} ต้องอยู่ในช่วง {low}..{high}")
    return value


def _modifiers(payload: dict[str, Any]) -> list[str]:
    raw = payload.get("modifiers", [])
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > 4 or any(not isinstance(item, str) for item in raw):
        raise BroadcastError("modifiers ต้องเป็น list ของ ctrl/alt/shift/meta")
    return [item.strip().lower() for item in raw]


def _key_name(payload: dict[str, Any]) -> str:
    raw = payload.get("key")
    if not isinstance(raw, str) or not raw.strip() or len(raw) > 32:
        raise BroadcastError("key ต้องเป็นข้อความยาว 1-32 ตัวอักษร")
    return raw.strip()


class InputBroadcaster:
    """Single worker queue; jobs are executed sequentially to avoid CPU spikes."""

    def __init__(
        self,
        *,
        settings: InputSettings,
        macros: MacrosFile,
        sessions: Callable[[], Mapping[str, Any]],
        log_callback: Callable[[str | None, str, str, str], None],
        event_callback: Callable[[dict[str, Any]], None],
        on_change: Callable[[], None] | None = None,
    ) -> None:
        self._settings = settings
        self._macros: dict[str, QuickMacro] = {macro.id: macro for macro in macros.macros}
        self._sessions = sessions
        self._log_cb = log_callback
        self._event_cb = event_callback
        self._on_change = on_change
        self._queue: asyncio.Queue[BroadcastJob] = asyncio.Queue(maxsize=settings.broadcast_queue_size)
        self._counter = itertools.count(1)
        self._worker: asyncio.Task[None] | None = None
        self._runner = QuickMacroRunner(timeout_seconds=settings.macro_timeout_seconds)
        self._closed = False
        self.last_job_id: int | None = None

    @property
    def queue_size(self) -> int:
        return self._queue.qsize()

    @property
    def macros(self) -> dict[str, QuickMacro]:
        return dict(self._macros)

    # ------------------------------------------------------------------ lifecycle

    async def start(self) -> None:
        self._closed = False
        if self._worker is None or self._worker.done():
            self._worker = asyncio.create_task(self._worker_loop(), name="nightcamp-broadcast-worker")

    async def stop(self) -> None:
        self._closed = True
        worker, self._worker = self._worker, None
        if worker is not None and not worker.done():
            worker.cancel()
            try:
                await worker
            except asyncio.CancelledError:
                pass

    def _ensure_worker(self) -> None:
        if self._worker is None or self._worker.done():
            if self._closed:
                raise BroadcastError("Input queue กำลังปิดอยู่")
            self._worker = asyncio.create_task(self._worker_loop(), name="nightcamp-broadcast-worker")

    # ------------------------------------------------------------------ target resolution

    def _resolve_targets(self, target: Any) -> list[Any]:
        """Resolve focused/account/tag/all_online/all_visible/accounts against open profiles."""

        if not isinstance(target, dict):
            raise BroadcastError("target ต้องเป็น object เช่น {type:'focused',account_id:'acc01'}")
        sessions = self._sessions()
        target_type = target.get("type")

        def alive(session: Any) -> bool:
            profile = getattr(session, "profile", None)
            return profile is not None and profile.is_alive()

        selected: list[Any] = []
        if target_type == "accounts":
            raw_ids = target.get("account_ids")
            if not isinstance(raw_ids, list) or len(raw_ids) > 256 or any(not isinstance(item, str) for item in raw_ids):
                raise BroadcastError("target.type=accounts ต้องมี account_ids เป็น list ของ string")
            seen: set[str] = set()
            for account_id in raw_ids:
                if account_id in seen:
                    continue
                seen.add(account_id)
                session = sessions.get(account_id)
                if session is not None and alive(session):
                    selected.append(session)
        elif target_type in {"focused", "account"}:
            account_id = target.get("account_id")
            if not isinstance(account_id, str) or not account_id:
                raise BroadcastError(f"target.type={target_type} ต้องมี account_id")
            session = sessions.get(account_id)
            if session is not None and alive(session):
                selected.append(session)
        elif target_type == "tag":
            tag = target.get("tag")
            if not isinstance(tag, str) or not tag.strip():
                raise BroadcastError("target.type=tag ต้องมี tag")
            selected = [s for s in sessions.values() if alive(s) and tag in s.account.tags]
        elif target_type == "all_online":
            selected = [s for s in sessions.values() if alive(s) and s.state == AccountState.ONLINE]
        elif target_type == "all_visible":
            selected = [s for s in sessions.values() if alive(s) and int(getattr(s, "viewers", 0)) > 0]
        else:
            raise BroadcastError(f"ไม่รู้จัก target type: {target_type!r}")
        return selected

    # ------------------------------------------------------------------ submit

    def submit(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Validate/enqueue one user-triggered job. Returns immediately."""

        if self._closed:
            raise BroadcastError("Input queue ปิดอยู่")
        if not isinstance(payload, dict):
            raise BroadcastError("payload ต้องเป็น object")
        kind = payload.get("kind")
        if kind not in {"key", "click", "move", "macro"}:
            raise BroadcastError("kind ต้องเป็น key | click | move | macro")
        targets = self._resolve_targets(payload.get("target"))
        if not targets:
            raise BroadcastError(
                "ไม่พบบัญชีเป้าหมายที่เปิด browser อยู่ — ตรวจ target/สถานะออนไลน์ (หรือเลื่อนการ์ดให้มองเห็นสำหรับ all_visible)"
            )

        kwargs: dict[str, Any]
        if kind == "key":
            kwargs = {
                "key": _key_name(payload),
                "modifiers": _modifiers(payload),
                "hold_ms": _number(payload, "hold_ms", 0, 10_000),
            }
        elif kind == "click":
            kwargs = {
                "x": _number(payload, "x", 0, 1, required=True),
                "y": _number(payload, "y", 0, 1, required=True),
                "button": payload.get("button", "left"),
                "hold_ms": _number(payload, "hold_ms", 0, 5000),
            }
            if kwargs["button"] not in {"left", "right", "middle"}:
                raise BroadcastError("button ต้องเป็น left/right/middle")
        elif kind == "move":
            kwargs = {
                "x": _number(payload, "x", 0, 1, required=True),
                "y": _number(payload, "y", 0, 1, required=True),
            }
        else:  # macro
            macro_id = payload.get("macro_id")
            if not isinstance(macro_id, str) or macro_id not in self._macros:
                raise BroadcastError(f"ไม่พบ quick macro {macro_id!r} ใน config/macros.yaml")
            kwargs = {"macro_id": macro_id}

        job = BroadcastJob(id=next(self._counter), kind=kind, kwargs=kwargs, targets=targets)
        try:
            self._queue.put_nowait(job)
        except asyncio.QueueFull as exc:
            raise BroadcastError("คิว input เต็ม — รอให้คำสั่งก่อนหน้าทำเสร็จก่อน") from exc
        self.last_job_id = job.id
        self._ensure_worker()
        return {
            "job_id": job.id,
            "queued": len(targets),
            "targets": [session.id for session in targets],
            "queue_size": self._queue.qsize(),
        }

    # ------------------------------------------------------------------ execution

    async def _worker_loop(self) -> None:
        while True:
            job = await self._queue.get()
            try:
                await self._execute(job)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                _log.exception("broadcast job %s ล้มเหลว: %s", job.id, type(exc).__name__)
                self._emit_result(
                    job,
                    [{"account_id": s.id, "ok": False, "error": f"internal error: {type(exc).__name__}"} for s in job.targets],
                )
            finally:
                self._queue.task_done()

    async def _perform(self, session: Any, job: BroadcastJob) -> None:
        profile = session.profile
        if profile is None or not profile.is_alive():
            raise InputError("บัญชีนี้ไม่ได้เปิด browser อยู่")
        if job.kind == "macro":
            macro = self._macros[job.kwargs["macro_id"]]
            await self._runner.execute(profile, macro)
            return
        if job.kind == "key":
            await profile.input.press_key(job.kwargs["key"], job.kwargs["modifiers"], job.kwargs["hold_ms"])
        elif job.kind == "click":
            await profile.input.click(
                job.kwargs["x"], job.kwargs["y"], job.kwargs["button"], job.kwargs["hold_ms"]
            )
        elif job.kind == "move":
            await profile.input.move(job.kwargs["x"], job.kwargs["y"])

    async def _execute(self, job: BroadcastJob) -> None:
        results: list[dict[str, Any]] = []
        interval = self._settings.broadcast_min_interval_ms / 1000.0
        for session in job.targets:
            ok = False
            error: str | None = None
            try:
                await session.prepare_for_input()
                await self._perform(session, job)
                ok = True
                session.record_action(job.kind)
            except (InputError, MacroActionError) as exc:
                error = str(exc)[:400]
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                error = f"{type(exc).__name__}: {str(exc)[:280]}"
            finally:
                try:
                    session.finish_for_input()
                except Exception:
                    pass
            try:
                session.record_job(ok)
            except Exception:
                pass
            results.append({"account_id": session.id, "ok": ok, "error": error})
            if interval > 0:
                await asyncio.sleep(interval)
        self._emit_result(job, results)

    def _descriptor(self, job: BroadcastJob) -> str:
        if job.kind == "macro":
            macro = self._macros[job.kwargs["macro_id"]]
            return f"macro:{macro.id}"
        if job.kind == "key":
            mods = "+".join(job.kwargs["modifiers"])
            return f"key:{(mods + '+') if mods else ''}{job.kwargs['key']}"
        return job.kind

    def _emit_result(self, job: BroadcastJob, results: list[dict[str, Any]]) -> None:
        ok_count = sum(1 for result in results if result["ok"])
        error_count = len(results) - ok_count
        descriptor = self._descriptor(job)
        payload = {
            "job_id": job.id,
            "kind": job.kind,
            "label": descriptor,
            "ok_count": ok_count,
            "error_count": error_count,
            "total": len(results),
            "results": results,
            "ts": utcnow().isoformat(),
        }
        try:
            self._event_cb({"type": "broadcast", "data": payload})
        except Exception as exc:
            _log.debug("broadcast event callback error: %s", type(exc).__name__)
        errors_text = "; ".join(
            f"{item['account_id']}: {item.get('error') or 'error'}" for item in results if not item["ok"]
        )
        message = f"Input {descriptor} → สำเร็จ {ok_count}/{len(results)}"
        if errors_text:
            message += f" | {errors_text[:500]}"
        level = "INFO" if error_count == 0 else "WARNING"
        try:
            self._log_cb(None, level, message, "broadcast")
        except Exception as exc:
            _log.debug("broadcast log callback error: %s", type(exc).__name__)
        if self._on_change is not None:
            try:
                self._on_change()
            except Exception:
                pass


__all__ = ["BroadcastJob", "InputBroadcaster"]
