#!/usr/bin/env python3
"""Nightcamp Assistant bootstrapper + entrypoint.

``launcher.py serve`` runs the update bootstrapper (stdlib-only, loaded directly
from its file without importing the app package) before starting the worker or
hub.  Apply/rollback uses os.execv so new code is imported in a fresh process.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


@dataclass(slots=True)
class _BootstrapContext:
    config_path: Path
    install_root: Path
    state_dir: Path
    backup_dir: Path
    max_uncompressed_bytes: int


def _resolve_config_path(raw: str | None) -> Path:
    value = raw
    if value is None:
        value = os.environ.get("NIGHTCAMP_CONFIG", "").strip() or None
    if value is None:
        return (ROOT / "config" / "settings.yaml").resolve()
    path = Path(value).expanduser()
    if path.is_absolute():
        return path.resolve()
    first = path.parts[0].lower() if path.parts else ""
    if first in {"config", "data", "logs"}:
        return (ROOT / path).resolve()
    return (Path.cwd() / path).resolve()


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError, OSError):
            pass


def _resolve_root_path(value: Any, default: str) -> Path:
    raw = value if isinstance(value, str) and value.strip() else default
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = ROOT / path
    return path.resolve()


def _minimal_bootstrap_context(config_path: Path) -> _BootstrapContext:
    """Read only the paths needed by bootstrap, without importing nightcamp modules."""

    try:
        import yaml
    except ImportError as exc:  # pragma: no cover - dependency missing
        raise RuntimeError("ไม่พบ PyYAML — รัน `pip install -e .` ก่อน") from exc
    try:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8-sig")) or {}
    except FileNotFoundError as exc:
        raise RuntimeError(
            f"ไม่พบไฟล์ config: {config_path} — เริ่มด้วย `python launcher.py init` หรือระบุ --config"
        ) from exc
    except (OSError, yaml.YAMLError) as exc:
        raise RuntimeError(f"อ่าน config สำหรับ bootstrap ไม่ได้: {type(exc).__name__}") from exc
    if not isinstance(raw, dict):
        raise RuntimeError("settings.yaml ต้องเป็น mapping ที่ส่วนบนสุด")
    updater = raw.get("updater") if isinstance(raw.get("updater"), dict) else {}
    state_dir = _resolve_root_path(updater.get("state_dir"), "data/updates")
    backup_dir = _resolve_root_path(updater.get("backup_dir"), str((state_dir / "backups").relative_to(ROOT)) if state_dir.is_relative_to(ROOT) else str(state_dir / "backups"))
    if not updater.get("backup_dir"):
        backup_dir = (state_dir / "backups").resolve()
    try:
        max_mb = int(updater.get("max_uncompressed_mb") or 400)
    except (TypeError, ValueError):
        max_mb = 400
    return _BootstrapContext(
        config_path=config_path,
        install_root=_resolve_root_path(updater.get("install_root"), "."),
        state_dir=state_dir,
        backup_dir=backup_dir,
        max_uncompressed_bytes=max(1, max_mb) * 1024 * 1024,
    )


def _load_bootstrapper() -> Any:
    """Load the stdlib-only bootstrapper directly, even if the new package is broken."""

    path = SRC / "nightcamp" / "updater" / "bootstrapper.py"
    spec = importlib.util.spec_from_file_location("nightcamp_launcher_bootstrap", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("โหลด bootstrapper ไม่ได้")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _reexec(arguments: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if arguments is None else arguments)
    sys.stdout.flush()
    sys.stderr.flush()
    os.execv(sys.executable, [sys.executable, str(ROOT / "launcher.py"), *args])


def _print_bootstrap_result(result: Any) -> None:
    if getattr(result, "message", ""):
        print(f"[updater] {result.message}", flush=True)
    if getattr(result, "error", None):
        print(f"[updater] ⚠ {result.error}", file=sys.stderr, flush=True)


def _bootstrap(ctx: _BootstrapContext, module: Any) -> Any:
    return module.bootstrap_before_start(
        ctx.install_root,
        ctx.state_dir,
        ctx.backup_dir,
        max_uncompressed_bytes=ctx.max_uncompressed_bytes,
    )


def _serve(config_arg: str | None) -> int:
    config_path = _resolve_config_path(config_arg)
    try:
        ctx = _minimal_bootstrap_context(config_path)
        module = _load_bootstrapper()
    except Exception as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 2
    try:
        outcome = _bootstrap(ctx, module)
    except Exception as exc:
        print(f"❌ [updater] bootstrap ล้มเหลว: {exc}", file=sys.stderr)
        return 1
    _print_bootstrap_result(outcome)
    if outcome.applied or outcome.rolled_back:
        _reexec()
        return 0  # pragma: no cover - os.execv replaces the process

    # Import the application only after bootstrap has finished.
    try:
        from nightcamp.core.accounts import AccountStoreError
        from nightcamp.core.config import ConfigError, load_settings
        from nightcamp.core.vault import VaultError
    except Exception as exc:
        print(f"❌ นำเข้าโมดูลแอปไม่สำเร็จ: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    try:
        loaded = load_settings(config_path)
    except (ConfigError, VaultError, AccountStoreError) as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 2

    while True:
        try:
            mode = loaded.settings.network.mode
            if mode == "hub":
                from nightcamp.network.hub_server import serve_hub

                code = asyncio.run(serve_hub(loaded))
            else:
                from nightcamp.network.worker_server import serve_worker

                code = asyncio.run(serve_worker(loaded))
        except (ConfigError, VaultError, AccountStoreError) as exc:
            print(f"❌ {exc}", file=sys.stderr)
            return 2
        except KeyboardInterrupt:
            return 0
        if code != 75:
            return int(code)

        # The running server requested a restart (normally to apply a staged update).
        # Use paths from the loaded app config for this second bootstrap pass.
        reloaded_ctx = _BootstrapContext(
            config_path=loaded.paths.config_file,
            install_root=loaded.paths.install_root,
            state_dir=loaded.paths.update_state_dir,
            backup_dir=loaded.paths.update_backup_dir,
            max_uncompressed_bytes=max(1, loaded.settings.updater.max_uncompressed_mb) * 1024 * 1024,
        )
        try:
            outcome = _bootstrap(reloaded_ctx, module)
        except Exception as exc:
            print(f"❌ [updater] เตรียมติดตั้งอัปเดต/rollback ล้มเหลว: {exc}", file=sys.stderr)
            return 1
        _print_bootstrap_result(outcome)
        if outcome.applied or outcome.rolled_back:
            _reexec()
            return 0  # pragma: no cover
        try:
            loaded = load_settings(loaded.paths.config_file)
        except (ConfigError, VaultError, AccountStoreError) as exc:
            print(f"❌ {exc}", file=sys.stderr)
            return 2


def _rollback(args: argparse.Namespace) -> int:
    config_path = _resolve_config_path(args.config)
    try:
        ctx = _minimal_bootstrap_context(config_path)
        module = _load_bootstrapper()
    except Exception as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 2
    if not args.yes:
        answer = input("คืนไฟล์จาก backup ของ update ล่าสุด? พิมพ์ ROLLBACK เพื่อยืนยัน: ").strip()
        if answer != "ROLLBACK":
            print("ยกเลิก")
            return 1
    try:
        message = module.rollback_last_backup(
            ctx.install_root,
            ctx.state_dir,
            ctx.backup_dir,
            max_uncompressed_bytes=ctx.max_uncompressed_bytes,
        )
    except Exception as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 1
    print(message, flush=True)
    print("กำลังเริ่มระบบใหม่ด้วยเวอร์ชันที่คืนค่า…", flush=True)
    _reexec(["serve", "--config", str(config_path)])
    return 0  # pragma: no cover


def _forward_to_cli(raw: list[str]) -> int:
    try:
        from nightcamp.cli import main as cli_main
    except Exception as exc:
        print(
            f"❌ นำเข้า Nightcamp Assistant ไม่สำเร็จ: {type(exc).__name__}: {exc}\n"
            "ตรวจว่ารัน `pip install -e .` ใน virtualenv แล้วหรือยัง",
            file=sys.stderr,
        )
        return 2
    return int(cli_main(raw) or 0)


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw and raw[0] == "serve":
        parser = argparse.ArgumentParser(
            prog="launcher.py serve",
            description="เริ่มระบบพร้อม bootstrap/auto-update/rollback (แนะนำ)",
        )
        parser.add_argument("--config", default=None, metavar="PATH")
        args = parser.parse_args(raw[1:])
        return _serve(args.config)
    if raw and raw[0] == "rollback":
        parser = argparse.ArgumentParser(
            prog="launcher.py rollback",
            description="คืนไฟล์จาก backup ของ update ล่าสุด แล้วเริ่มระบบใหม่",
        )
        parser.add_argument("--config", default=None, metavar="PATH")
        parser.add_argument("--yes", action="store_true")
        args = parser.parse_args(raw[1:])
        return _rollback(args)
    return _forward_to_cli(raw)


if __name__ == "__main__":
    raise SystemExit(main())
