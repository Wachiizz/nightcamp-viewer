#!/usr/bin/env python3
"""Bootstrap helpers for Nightcamp Viewer's self-updater.

This file stays dependency-light (stdlib + PyYAML) so it can inspect paths and
run the bootstrapper before importing the main application.  Start the desktop
app with Start.bat / launcher_desktop.py; the old web CLI was removed.
"""

from __future__ import annotations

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
    value = raw or os.environ.get("NIGHTCAMP_CONFIG", "").strip() or None
    if value is None:
        return (ROOT / "config" / "settings.yaml").resolve()
    path = Path(value).expanduser()
    if path.is_absolute():
        return path.resolve()
    first = path.parts[0].lower() if path.parts else ""
    if first in {"config", "data", "logs"}:
        return (ROOT / path).resolve()
    return (Path.cwd() / path).resolve()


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
        raise RuntimeError("ไม่พบ PyYAML — ดับเบิลคลิก Setup.bat ก่อนครับ") from exc
    try:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8-sig")) or {}
    except FileNotFoundError as exc:
        raise RuntimeError(f"ไม่พบไฟล์ config: {config_path} — ดับเบิลคลิก Setup.bat ก่อน") from exc
    except (OSError, yaml.YAMLError) as exc:
        raise RuntimeError(f"อ่าน config สำหรับ bootstrap ไม่ได้: {type(exc).__name__}") from exc
    if not isinstance(raw, dict):
        raise RuntimeError("settings.yaml ต้องเป็น mapping ที่ส่วนบนสุด")
    updater = raw.get("updater") if isinstance(raw.get("updater"), dict) else {}
    state_dir = _resolve_root_path(updater.get("state_dir"), "data/updates")
    backup_dir = _resolve_root_path(updater.get("backup_dir"), "data/updates/backups")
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


def _bootstrap(context: _BootstrapContext, module: Any) -> Any:
    return module.bootstrap_before_start(
        context.install_root,
        context.state_dir,
        context.backup_dir,
        max_uncompressed_bytes=context.max_uncompressed_bytes,
    )


if __name__ == "__main__":
    print("Nightcamp Viewer ใช้ Start.bat หรือ `python launcher_desktop.py` ในการเปิดโปรแกรม")
