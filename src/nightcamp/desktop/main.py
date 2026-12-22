"""Application entry point for the native PySide6 Nightcamp Viewer."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .. import __version__
from ..core.config import PROJECT_ROOT

_log = logging.getLogger("nightcamp.desktop")


def _prepare_environment() -> Path:
    """Set writable temp paths and QtWebEngine flags before Qt is imported."""

    root = PROJECT_ROOT
    data_dir = root / "data"
    temp_dir = data_dir / "tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    for name in ("TEMP", "TMP"):
        os.environ[name] = str(temp_dir)
    # This machine's Windows AppData is not writable for browser processes.
    # The profiles still live under data/desktop/profiles (passed explicitly to
    # QWebEngineProfileBuilder); the Chromium sandbox needs an AppData directory
    # at startup, so disable it for this local-only viewer.
    os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
    os.environ.setdefault("PYTHONUTF8", "1")
    return root


def _configure_logging(root: Path) -> None:
    logger = logging.getLogger("nightcamp")
    if any(isinstance(handler, RotatingFileHandler) for handler in logger.handlers):
        return
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logs_dir = root / "logs"
    try:
        logs_dir.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            logs_dir / "desktop.log", maxBytes=5_000_000, backupCount=3, encoding="utf-8"
        )
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"))
        logger.addHandler(handler)
    except OSError:
        pass


def _enable_dark_title_bar(window: object) -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        hwnd = int(window.winId())  # type: ignore[attr-defined]
        value = ctypes.c_int(1)
        dwmapi = ctypes.windll.dwmapi
        dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd), wintypes.DWORD(20), ctypes.byref(value), ctypes.sizeof(value)
        )
    except Exception:
        pass


def main(argv: list[str] | None = None) -> int:
    root = _prepare_environment()
    _configure_logging(root)

    # Import Qt only after temp/sandbox environment is prepared.
    from PySide6.QtCore import QCoreApplication, QLockFile, Qt
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication, QMessageBox

    from .context import DesktopContext
    from .theme import apply_theme
    from .window import MainWindow

    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
    app = QApplication(list(sys.argv if argv is None else [sys.argv[0], *argv]))
    app.setApplicationName("Nightcamp Viewer")
    app.setApplicationDisplayName("Nightcamp Viewer")
    app.setOrganizationName("Nightcamp Assistant")
    app.setWindowIcon(QIcon(str(Path(__file__).resolve().parent / "assets" / "logo.svg")))
    apply_theme(app)

    desktop_dir = root / "data" / "desktop"
    desktop_dir.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(desktop_dir / "viewer.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(120):
        QMessageBox.information(
            None,
            "Nightcamp Viewer",
            "โปรแกรม Nightcamp Viewer เปิดอยู่แล้วครับ\nสลับไปที่หน้าต่างที่เปิดอยู่ได้เลย",
        )
        return 0

    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Nightcamp.Viewer.0.3")
        except Exception:
            pass

    context: DesktopContext | None = None
    restart_requested = False
    exit_code = 0
    try:
        try:
            context = DesktopContext(root)
        except Exception as exc:
            _log.exception("cannot load desktop context")
            QMessageBox.critical(
                None,
                "เปิด Nightcamp Viewer ไม่ได้",
                "โหลด config/accounts/vault ไม่สำเร็จ\n"
                "ถ้ายังไม่เคยติดตั้ง ให้ดับเบิลคลิก Setup.bat ก่อน\n\n"
                f"{type(exc).__name__}: {exc}",
            )
            return 1
        window = MainWindow(context)
        window.show()
        _enable_dark_title_bar(window)
        _log.info("Nightcamp Viewer started (accounts=%d, panes=%d)", len(context.accounts()), len(window.panes))
        if not getattr(sys, "frozen", False):
            try:
                if context.make_update_manager().confirm_healthy():
                    _log.info("update health confirmed for v%s", __version__)
            except Exception as exc:
                _log.warning("confirm update health failed: %s", type(exc).__name__)
        exit_code = int(app.exec())
        restart_requested = bool(getattr(window, "restart_requested", False))
        _log.info("Nightcamp Viewer closed (code=%s, restart=%s)", exit_code, restart_requested)
    finally:
        if context is not None:
            context.close()
        lock.unlock()
    if restart_requested:
        try:
            subprocess.Popen([sys.executable, str(root / "launcher_desktop.py")], cwd=str(root), close_fds=True)
            _log.info("spawned new Nightcamp Viewer process to apply staged update")
        except Exception as exc:
            _log.exception("could not relaunch after update: %s", type(exc).__name__)
            try:
                from PySide6.QtWidgets import QMessageBox

                QMessageBox.critical(
                    None,
                    "Nightcamp Viewer",
                    "อัปเดตถูกเตรียมไว้แล้ว แต่เปิดโปรแกรมใหม่ไม่สำเร็จ\n"
                    "กรุณาดับเบิลคลิก Start.bat อีกครั้งเพื่อติดตั้งอัปเดต",
                )
            except Exception:
                pass
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["main"]
