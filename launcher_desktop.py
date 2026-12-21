"""Console-less launcher for the native Nightcamp Viewer desktop app.

Start.bat runs this file with pythonw.exe.  Startup failures are written to
logs/desktop-startup.log and shown in a native Windows message box, because a
pythonw process has no console window for a traceback.
"""

from __future__ import annotations

import os
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _show_error(title: str, text: str) -> None:
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox

        app = QApplication.instance() or QApplication([])
        app.setApplicationName("Nightcamp Viewer")
        QMessageBox.critical(None, title, text)
        return
    except Exception:
        pass
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, text, title, 0x10)
    except Exception:
        try:
            print(f"{title}\n{text}", file=sys.stderr)
        except Exception:
            pass


def _bootstrap_log(message: str) -> None:
    try:
        path = ROOT / "logs" / "desktop-bootstrap.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} | {message}\n")
    except OSError:
        pass


def _bootstrap_before_app() -> None:
    """Apply a pending self-update before any application module is imported.

    This uses the same stdlib-only bootstrapper as the legacy launcher: it
    verifies the staged zip, backs up changed files, applies them, tracks boot
    attempts and rolls back when the new version never confirms health.
    """

    config_path = ROOT / "config" / "settings.yaml"
    if not config_path.is_file():
        return
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import launcher as base_launcher

    context = base_launcher._minimal_bootstrap_context(base_launcher._resolve_config_path(None))
    module = base_launcher._load_bootstrapper()
    outcome = base_launcher._bootstrap(context, module)
    message = getattr(outcome, "message", "") or ""
    error = getattr(outcome, "error", None)
    if message:
        _bootstrap_log(message)
    if error:
        _bootstrap_log(f"WARNING: {error}")
    if getattr(outcome, "applied", False) or getattr(outcome, "rolled_back", False):
        _bootstrap_log(
            f"restarting launcher after bootstrap: version={getattr(outcome, 'version', '?')} "
            f"applied={getattr(outcome, 'applied', False)} rolled_back={getattr(outcome, 'rolled_back', False)}"
        )
        if sys.stdout is not None:
            sys.stdout.flush()
        if sys.stderr is not None:
            sys.stderr.flush()
        os.execv(sys.executable, [sys.executable, str(ROOT / "launcher_desktop.py"), *sys.argv[1:]])


def main() -> int:
    try:
        _bootstrap_before_app()
        from nightcamp.desktop.main import main as desktop_main

        return desktop_main()
    except Exception:
        details = traceback.format_exc()
        log_path = ROOT / "logs" / "desktop-startup.log"
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as handle:
                handle.write(details + "\n")
        except OSError:
            pass
        concise = details.strip().splitlines()[-8:]
        _show_error(
            "เปิด Nightcamp Viewer ไม่สำเร็จ",
            "โปรแกรมเปิดไม่สำเร็จ — รายละเอียดถูกบันทึกไว้ที่ logs/desktop-startup.log\n\n"
            + "\n".join(concise)[-1800:],
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
