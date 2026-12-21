"""GitHub Releases update worker and dialog for the native desktop app."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from PySide6.QtCore import QObject, QThread, QTimer, Signal, Slot
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..updater.update_manager import UpdateError
from .context import DesktopContext

_log = logging.getLogger("nightcamp.desktop.updates")

_COLOR_OK = "#4fe0b0"
_COLOR_AMBER = "#8ab7ff"
_COLOR_ERROR = "#ff7b8f"
_COLOR_MUTED = "#8da5ce"


class UpdateWorker(QObject):
    """Runs the async UpdateManager in a private Qt worker thread."""

    finished = Signal(dict)

    def __init__(self, context: DesktopContext, mode: str) -> None:
        super().__init__()
        self.context = context
        self.mode = mode

    @Slot()
    def run(self) -> None:
        try:
            result = asyncio.run(self._work())
        except Exception as exc:  # pragma: no cover - last-resort UI feedback
            _log.exception("update worker failed")
            result = {"ok": False, "mode": self.mode, "error": f"{type(exc).__name__}: {str(exc)[:400]}"}
        self.finished.emit(result)

    async def _work(self) -> dict[str, Any]:
        manager = self.context.make_update_manager()
        if not manager.configured:
            return {
                "ok": False,
                "mode": self.mode,
                "not_configured": True,
                "error": "ยังไม่ได้ตั้งค่า GitHub repository — ไปที่ ตั้งค่า เพื่อใส่ owner/repository",
            }
        try:
            status = await manager.check(force=True)
        except UpdateError as exc:
            return {
                "ok": False,
                "mode": self.mode,
                "error": str(exc),
                "status": manager.status().model_dump(),
            }
        if self.mode == "check":
            return {"ok": True, "mode": self.mode, "status": status.model_dump()}

        if not status.available:
            return {"ok": True, "mode": self.mode, "status": status.model_dump(), "up_to_date": True}
        try:
            if not status.downloaded:
                status = await manager.download()
            status = await manager.request_apply()
        except UpdateError as exc:
            return {
                "ok": False,
                "mode": self.mode,
                "error": str(exc),
                "status": manager.status().model_dump(),
            }
        return {
            "ok": True,
            "mode": self.mode,
            "status": status.model_dump(),
            "ready_to_restart": True,
        }


class UpdateRunner(QObject):
    """Owns at most one background update operation at a time."""

    result = Signal(dict)

    def __init__(self, context: DesktopContext, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.context = context
        self._thread: QThread | None = None
        self._worker: UpdateWorker | None = None

    @property
    def busy(self) -> bool:
        return self._thread is not None

    def start(self, mode: str) -> bool:
        if self._thread is not None:
            return False
        thread = QThread(self)
        worker = UpdateWorker(self.context, mode)
        worker.moveToThread(thread)
        self._thread = thread
        self._worker = worker
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_worker_finished)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(self._on_thread_finished)
        thread.finished.connect(thread.deleteLater)
        thread.start()
        return True

    @Slot(dict)
    def _on_worker_finished(self, result: dict) -> None:
        self._worker = None
        self.result.emit(result)

    @Slot()
    def _on_thread_finished(self) -> None:
        self._thread = None


class UpdateDialog(QDialog):
    """One-click update check / download / restart through GitHub Releases."""

    def __init__(self, context: DesktopContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.context = context
        self.latest_version = ""
        self.ready_to_restart = False
        self.runner = UpdateRunner(context, self)
        self.runner.result.connect(self._on_result)
        self.setWindowTitle("อัปเดต Nightcamp Viewer")
        self.setModal(True)
        self.setMinimumWidth(630)
        self.resize(680, 500)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(10)
        title = QLabel("อัปเดตโปรแกรม", self)
        title.setObjectName("DialogTitle")
        layout.addWidget(title)
        repo = context.github_repo() or "ยังไม่ได้ตั้งค่า"
        self.info_label = QLabel(f"Nightcamp Viewer v{__version__}  ·  GitHub: {repo}", self)
        self.info_label.setObjectName("DialogSubtitle")
        self.info_label.setWordWrap(True)
        layout.addWidget(self.info_label)
        intro = QLabel(
            "โปรแกรมตรวจ GitHub Releases ให้ทุกเครื่องที่ตั้ง repo เดียวกัน — "
            "เมื่อมีเวอร์ชันใหม่ กดดาวน์โหลดและรีสตาร์ตครั้งเดียว ไม่ต้องติดตั้งซ้ำทุกเครื่อง",
            self,
        )
        intro.setObjectName("DialogSubtitle")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.status_label = QLabel("พร้อมตรวจสอบ", self)
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(f"color: {_COLOR_MUTED}; font-size: 11pt; font-weight: 600;")
        layout.addSpacing(6)
        layout.addWidget(self.status_label)
        self.notes_label = QLabel("", self)
        self.notes_label.setWordWrap(True)
        self.notes_label.setTextInteractionFlags(self.notes_label.textInteractionFlags())
        self.notes_label.setStyleSheet("color:#b8caeb;")
        self.notes_label.hide()
        layout.addWidget(self.notes_label)
        self.progress = QProgressBar(self)
        self.progress.setObjectName("LoadProgress")
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(260)
        self.progress.hide()
        layout.addWidget(self.progress)
        layout.addStretch(1)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.btn_recheck = QPushButton("ตรวจสอบอีกครั้ง", self)
        self.btn_recheck.clicked.connect(self._start_check)
        buttons.addWidget(self.btn_recheck)
        buttons.addStretch(1)
        self.btn_close = QPushButton("ปิด", self)
        self.btn_close.clicked.connect(self.reject)
        buttons.addWidget(self.btn_close)
        self.btn_install = QPushButton("ดาวน์โหลดและติดตั้ง", self)
        self.btn_install.setObjectName("PrimaryButton")
        self.btn_install.clicked.connect(self._start_install)
        self.btn_install.setEnabled(False)
        self.btn_install.hide()
        buttons.addWidget(self.btn_install)
        self.btn_restart = QPushButton("รีสตาร์ทและติดตั้งเลย", self)
        self.btn_restart.setObjectName("PrimaryButton")
        self.btn_restart.clicked.connect(self._restart_now)
        self.btn_restart.hide()
        buttons.addWidget(self.btn_restart)
        layout.addLayout(buttons)
        hint = QLabel(
            "การอัปเดตจะตรวจ SHA-256 และสำรองไฟล์เดิม; ถ้าเวอร์ชันใหม่เปิดไม่สำเร็จ ระบบจะ rollback ให้อัตโนมัติ",
            self,
        )
        hint.setObjectName("HintLabel")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        QTimer.singleShot(120, self._start_check)

    # ------------------------------------------------------------------ worker actions
    def _set_busy(self, busy: bool) -> None:
        self.progress.setVisible(busy)
        self.btn_recheck.setEnabled(not busy and not self.ready_to_restart)
        self.btn_install.setEnabled(not busy and bool(self.latest_version))
        self.btn_close.setEnabled(not busy)
        self.btn_restart.setEnabled(not busy)
        if busy:
            self.btn_install.setEnabled(False)
            self.btn_restart.setEnabled(False)

    def _start_check(self) -> None:
        if self.runner.busy:
            return
        self.ready_to_restart = False
        self.btn_restart.hide()
        self.btn_install.hide()
        self.notes_label.hide()
        self.latest_version = ""
        self.status_label.setStyleSheet(f"color: {_COLOR_AMBER}; font-size: 11pt; font-weight: 600;")
        self.status_label.setText("กำลังตรวจสอบ GitHub Releases…")
        self._set_busy(True)
        if not self.runner.start("check"):
            self._set_busy(False)

    def _start_install(self) -> None:
        if self.runner.busy or not self.latest_version:
            return
        self.status_label.setStyleSheet(f"color: {_COLOR_AMBER}; font-size: 11pt; font-weight: 600;")
        self.status_label.setText(f"กำลังดาวน์โหลด v{self.latest_version} และตรวจ SHA-256…")
        self._set_busy(True)
        if not self.runner.start("install"):
            self._set_busy(False)

    def _restart_now(self) -> None:
        if not self.ready_to_restart:
            return
        window = self.parent()
        if window is None or not hasattr(window, "restart_requested"):
            return
        answer = QMessageBox.question(
            self,
            "ติดตั้งอัปเดต",
            f"ปิดโปรแกรม ติดตั้ง v{self.latest_version} และเปิดใหม่ตอนนี้ใช่ไหม?\n\n"
            "หน้าจอเกมทุกจอจะถูกปิดชั่วครู่; session ที่ล็อกอินไว้จะยังถูกเก็บไว้",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        window.restart_requested = True  # type: ignore[attr-defined]
        self.accept()
        QTimer.singleShot(120, window.close)

    @Slot(dict)
    def _on_result(self, result: dict) -> None:
        self._set_busy(False)
        mode = result.get("mode")
        status = result.get("status") or {}
        if not result.get("ok"):
            color = _COLOR_AMBER if result.get("not_configured") else _COLOR_ERROR
            self.status_label.setStyleSheet(f"color: {color}; font-size: 11pt; font-weight: 600;")
            self.status_label.setText(str(result.get("error") or "อัปเดตไม่สำเร็จ"))
            self.btn_recheck.setEnabled(True)
            return
        latest = str(status.get("latest_version") or "")
        notes = str(status.get("notes") or "").strip()
        available = bool(status.get("available"))
        state = str(status.get("state") or "")
        current = str(status.get("current_version") or __version__)
        if mode == "check":
            if available:
                self.latest_version = latest
                self.status_label.setStyleSheet(f"color: {_COLOR_AMBER}; font-size: 11pt; font-weight: 600;")
                self.status_label.setText(f"มีเวอร์ชันใหม่ v{latest} ให้อัปเดต")
                self.btn_install.setText("ดาวน์โหลดและติดตั้ง")
                self.btn_install.setEnabled(True)
                self.btn_install.show()
                self.btn_restart.hide()
            elif state == "up_to_date":
                self.latest_version = ""
                self.status_label.setStyleSheet(f"color: {_COLOR_OK}; font-size: 11pt; font-weight: 600;")
                self.status_label.setText(f"คุณใช้เวอร์ชันล่าสุดแล้ว (v{current})")
                self.btn_install.hide()
                self.btn_restart.hide()
            else:
                self.status_label.setText(f"ตรวจสอบแล้ว: {state}")
        elif mode == "install":
            if result.get("ready_to_restart"):
                self.ready_to_restart = True
                self.status_label.setStyleSheet(f"color: {_COLOR_OK}; font-size: 11pt; font-weight: 600;")
                self.status_label.setText(
                    f"ดาวน์โหลด v{latest} และตรวจ SHA-256 แล้ว — พร้อมติดตั้งเมื่อรีสตาร์ต"
                )
                self.btn_install.hide()
                self.btn_restart.setEnabled(True)
                self.btn_restart.show()
                self.btn_recheck.setEnabled(False)
            elif result.get("up_to_date"):
                self.status_label.setText(f"คุณใช้เวอร์ชันล่าสุดแล้ว (v{current})")
        if notes:
            self.notes_label.setText(notes)
            self.notes_label.show()
        self.info_label.setText(
            f"Nightcamp Viewer v{__version__}  ·  GitHub: {self.context.github_repo() or 'ยังไม่ได้ตั้งค่า'}"
        )

    # ------------------------------------------------------------------ closing
    def reject(self) -> None:  # noqa: D401 - Qt override
        if self.runner.busy:
            self.status_label.setText("กำลังทำงานอยู่ — กรุณารอสักครู่ก่อนปิดหน้าต่างนี้")
            return
        super().reject()

    def closeEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        if self.runner.busy:
            event.ignore()
            return
        super().closeEvent(event)


__all__ = ["UpdateDialog", "UpdateRunner", "UpdateWorker"]
