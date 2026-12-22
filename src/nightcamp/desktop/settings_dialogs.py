"""Design-focused Settings and Keyboard Shortcuts dialogs for Nightcamp Viewer."""

from __future__ import annotations

import re

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from .context import DEFAULT_GAME_URL, DesktopContext

SHORTCUTS = (
    ("Alt+1 … 9", "ไปยังจอที่ 1–9"),
    ("F5 / Ctrl+R", "รีเฟรชจอที่เลือก"),
    ("Ctrl+Shift+R", "รีเฟรชทุกจอ"),
    ("Ctrl+D", "สลับ หลายจอ / จอเดียว"),
    ("Ctrl+B", "ย่อ / ขยายแผงด้านข้าง"),
    ("Ctrl+N", "เพิ่มจอ"),
    ("Ctrl+Shift+A", "เพิ่มบัญชีใหม่"),
    ("Ctrl+,", "เปิดหน้าตั้งค่า"),
    ("Ctrl+Shift+U", "ตรวจสอบอัปเดต"),
    ("F1", "เปิดหน้าต่างคีย์ลัด"),
)


def _label(text: str, object_name: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName(object_name)
    label.setWordWrap(True)
    return label


class ShortcutsDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setModal(True)
        self.setWindowTitle("คีย์ลัด — Nightcamp Viewer")
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(10)
        layout.addWidget(_label("คีย์ลัด", "DialogTitle"))
        layout.addWidget(_label("ทำงานเมื่อหน้าต่าง Nightcamp Viewer เปิดอยู่", "DialogSubtitle"))
        card = QFrame(self)
        card.setObjectName("DialogCard")
        grid = QGridLayout(card)
        grid.setContentsMargins(16, 13, 16, 13)
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(9)
        for row, (keys, desc) in enumerate(SHORTCUTS):
            key_label = QLabel(keys, card)
            key_label.setStyleSheet("color:#b8c9ff; font-weight:600; background:transparent;")
            desc_label = QLabel(desc, card)
            desc_label.setStyleSheet("color:#c9d0df; background:transparent;")
            grid.addWidget(key_label, row, 0, Qt.AlignmentFlag.AlignLeft)
            grid.addWidget(desc_label, row, 1)
        grid.setColumnStretch(1, 1)
        layout.addWidget(card)
        actions = QHBoxLayout()
        actions.addStretch(1)
        ok = QPushButton("ตกลง", self)
        ok.setObjectName("PrimaryButton")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        actions.addWidget(ok)
        layout.addLayout(actions)


class SettingsDialog(QDialog):
    """Program settings with account tools; the GitHub repo is an internal default."""

    def __init__(self, context: DesktopContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.context = context
        self.action_requested: str | None = None
        self.setModal(True)
        self.setWindowTitle("ตั้งค่า Nightcamp Viewer")
        self.setMinimumWidth(620)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(10)
        layout.addWidget(_label("ตั้งค่าโปรแกรม", "DialogTitle"))
        layout.addWidget(_label("URL เริ่มต้นของ Nightcamp · จัดการบัญชี · คีย์ลัด · อัปเดต", "DialogSubtitle"))

        url_card = QFrame(self)
        url_card.setObjectName("DialogCard")
        url_layout = QVBoxLayout(url_card)
        url_layout.setContentsMargins(16, 14, 16, 14)
        url_layout.setSpacing(6)
        url_layout.addWidget(_label("URL เริ่มต้นของ Nightcamp", "FieldLabel"))
        self.url_edit = QLineEdit(url_card)
        self.url_edit.setText(context.default_game_url())
        self.url_edit.setPlaceholderText(DEFAULT_GAME_URL)
        url_layout.addWidget(self.url_edit)
        url_layout.addWidget(_label("บัญชีที่ตั้ง Game URL ไว้เองจะใช้ค่านั้นก่อน", "HintLabel"))
        layout.addWidget(url_card)

        tools_card = QFrame(self)
        tools_card.setObjectName("DialogCard")
        tools_layout = QVBoxLayout(tools_card)
        tools_layout.setContentsMargins(16, 14, 16, 14)
        tools_layout.setSpacing(8)
        tools_layout.addWidget(_label("บัญชีและตัวช่วย", "SectionLabel"))
        row1 = QHBoxLayout()
        row1.setSpacing(8)
        manage = QPushButton("จัดการบัญชี…", tools_card)
        manage.clicked.connect(lambda: self._request("accounts"))
        add = QPushButton("เพิ่มบัญชีใหม่…", tools_card)
        add.clicked.connect(lambda: self._request("add_account"))
        shortcuts = QPushButton("คีย์ลัด…", tools_card)
        shortcuts.clicked.connect(lambda: self._request("shortcuts"))
        row1.addWidget(manage)
        row1.addWidget(add)
        row1.addWidget(shortcuts)
        row1.addStretch(1)
        tools_layout.addLayout(row1)
        row2 = QHBoxLayout()
        row2.setSpacing(8)
        open_data = QPushButton("เปิดโฟลเดอร์ข้อมูล", tools_card)
        open_data.clicked.connect(self._open_data_dir)
        open_logs = QPushButton("เปิดโฟลเดอร์ log", tools_card)
        open_logs.clicked.connect(self._open_log_dir)
        row2.addWidget(open_data)
        row2.addWidget(open_logs)
        row2.addStretch(1)
        tools_layout.addLayout(row2)
        layout.addWidget(tools_card)

        update_card = QFrame(self)
        update_card.setObjectName("DialogCard")
        update_layout = QVBoxLayout(update_card)
        update_layout.setContentsMargins(16, 14, 16, 14)
        update_layout.setSpacing(7)
        update_layout.addWidget(_label("อัปเดต", "SectionLabel"))
        self.auto_update_check = QCheckBox("ตรวจหาอัปเดตอัตโนมัติเมื่อเปิดโปรแกรม", update_card)
        self.auto_update_check.setChecked(context.auto_update_check())
        update_layout.addWidget(self.auto_update_check)
        update_row = QHBoxLayout()
        update_row.setSpacing(8)
        check_now = QPushButton("ตรวจสอบอัปเดตตอนนี้", update_card)
        check_now.clicked.connect(lambda: self._request("updates"))
        version_label = QLabel(f"เวอร์ชันปัจจุบัน v{__version__}", update_card)
        version_label.setObjectName("HintLabel")
        update_row.addWidget(check_now)
        update_row.addWidget(version_label)
        update_row.addStretch(1)
        update_layout.addLayout(update_row)
        update_layout.addWidget(_label("ตรวจจาก GitHub Releases — จะแจ้งเตือนเมื่อมีเวอร์ชันใหม่", "HintLabel"))
        layout.addWidget(update_card)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        cancel = QPushButton("ยกเลิก", self)
        cancel.clicked.connect(self.reject)
        save = QPushButton("บันทึก", self)
        save.setObjectName("PrimaryButton")
        save.setDefault(True)
        save.clicked.connect(self._save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        layout.addLayout(buttons)

    def _request(self, action: str) -> None:
        self.action_requested = action
        self._save()

    def _open_data_dir(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.context.desktop_dir)))

    def _open_log_dir(self) -> None:
        log_dir = self.context.root / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(log_dir)))

    def _save(self) -> None:
        url = self.url_edit.text().strip()
        if not re.match(r"^https?://", url, re.IGNORECASE):
            QMessageBox.warning(self, "URL ไม่ถูกต้อง", "URL ต้องขึ้นต้นด้วย http:// หรือ https://")
            return
        self.context.prefs["game_url"] = url
        self.context.prefs["auto_update_check"] = self.auto_update_check.isChecked()
        self.context.save_prefs()
        self.accept()
