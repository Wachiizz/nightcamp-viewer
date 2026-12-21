"""Account management and settings dialogs for the native viewer."""

from __future__ import annotations

import re

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.accounts import AccountStoreError
from ..core.config import AccountConfig
from ..core.vault import Credential, VaultError
from .context import DEFAULT_GAME_URL, DesktopContext

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")


def _parse_tags(raw: str) -> list[str]:
    tags: list[str] = []
    for part in re.split(r"[,|;]", raw or ""):
        tag = part.strip()
        if tag and tag not in tags:
            tags.append(tag)
    return tags


def _label(text: str, object_name: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName(object_name)
    label.setWordWrap(True)
    return label


class AccountEditDialog(QDialog):
    """Add or edit one account; passwords go straight into the encrypted vault."""

    def __init__(self, context: DesktopContext, account_id: str | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.context = context
        self.existing = context.get_account(account_id) if account_id else None
        self.account_id: str | None = None
        self.setModal(True)
        self.setWindowTitle("แก้ไขบัญชี" if self.existing else "เพิ่มบัญชี")
        self.setMinimumWidth(640)
        self.resize(680, 610)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(10)
        layout.addWidget(_label("แก้ไขบัญชี" if self.existing else "เพิ่มบัญชี Nightcamp", "DialogTitle"))
        subtitle = (
            "เปลี่ยนชื่อที่แสดง / URL หรือกำหนดรหัสผ่านใหม่ — รหัสผ่านเก็บเข้ารหัสใน vault"
            if self.existing
            else "เพิ่มบัญชีใหม่สำหรับเปิดเป็นหน้าจอในโปรแกรม — รหัสผ่านเก็บเข้ารหัสใน vault"
        )
        layout.addWidget(_label(subtitle, "DialogSubtitle"))

        card = QFrame(self)
        card.setObjectName("DialogCard")
        grid = QGridLayout(card)
        grid.setContentsMargins(16, 14, 16, 14)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        self.id_edit = QLineEdit(card)
        self.id_edit.setPlaceholderText("เช่น acc05")
        self.id_edit.setMaxLength(32)
        self.name_edit = QLineEdit(card)
        self.name_edit.setPlaceholderText("ชื่อที่แสดงบนแท็บ")
        self.name_edit.setMaxLength(80)
        self.username_edit = QLineEdit(card)
        self.username_edit.setPlaceholderText("username ของ Nightcamp")
        self.username_edit.setMaxLength(160)
        self.password_edit = QLineEdit(card)
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setMaxLength(1024)
        self.password_edit.setPlaceholderText(
            "เว้นว่าง = ใช้รหัสผ่านเดิม" if self.existing else "เว้นว่างได้ (เข้าสู่ระบบในหน้าเกมเอง)"
        )
        self.tags_edit = QLineEdit(card)
        self.tags_edit.setPlaceholderText("เช่น Alt, TeamA")
        self.tags_edit.setMaxLength(240)
        self.role_combo = QComboBox(card)
        self.role_combo.addItem("Alt — บัญชีเสริม", "alt")
        self.role_combo.addItem("Main — บัญชีหลัก", "main")
        self.enabled_check = QCheckBox("เปิดใช้งานบัญชีนี้", card)
        self.enabled_check.setChecked(True)
        self.auto_login_check = QCheckBox("ล็อกอินอัตโนมัติ (ใช้รหัสใน vault)", card)
        self.auto_login_check.setChecked(True)
        self.url_edit = QLineEdit(card)
        self.url_edit.setPlaceholderText(f"เว้นว่าง = ใช้ URL เริ่มต้น ({context.default_game_url()})")

        def add_field(row: int, column: int, caption: str, widget: QWidget, colspan: int = 1) -> None:
            box = QWidget(card)
            vbox = QVBoxLayout(box)
            vbox.setContentsMargins(0, 0, 0, 3)
            vbox.setSpacing(4)
            vbox.addWidget(_label(caption, "FieldLabel"))
            vbox.addWidget(widget)
            grid.addWidget(box, row, column, 1, colspan)

        add_field(0, 0, "Account ID", self.id_edit)
        add_field(0, 1, "ชื่อที่แสดง", self.name_edit)
        add_field(1, 0, "Username", self.username_edit)
        add_field(1, 1, "Password", self.password_edit)
        add_field(2, 0, "แท็ก (คั่นด้วย , | ;)", self.tags_edit)
        add_field(2, 1, "บทบาท", self.role_combo)
        grid.addWidget(self.enabled_check, 3, 0)
        grid.addWidget(self.auto_login_check, 3, 1)
        add_field(4, 0, "Game URL เฉพาะบัญชีนี้", self.url_edit, 2)
        layout.addWidget(card)

        hint = _label(
            "รหัสผ่านจะไม่ถูกเขียนลงใน accounts.yaml — ระบบเก็บแบบเข้ารหัสใน data/vault.db "
            "และเมื่อเปิดหน้า login ระบบจะกรอกอีเมล/รหัสผ่านแล้วกดเข้าสู่ระบบให้อัตโนมัติ "
            "(ปิดได้ที่ checkbox ด้านบน หรือใช้ปุ่ม 🔑 ที่แถบแต่ละจอ)\n"
            "ถ้าเกมใช้ Google login หรือมี captcha/2FA ต้องยืนยันในหน้าเกมเอง",
            "HintLabel",
        )
        layout.addWidget(hint)
        layout.addStretch(1)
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
        self._fill()

    def _fill(self) -> None:
        if self.existing is None:
            return
        account = self.existing
        self.id_edit.setText(account.id)
        self.id_edit.setReadOnly(True)
        self.id_edit.setEnabled(False)
        self.name_edit.setText(account.display_name or "")
        self.username_edit.setText(account.username)
        self.tags_edit.setText(", ".join(account.tags))
        self.role_combo.setCurrentIndex(max(0, self.role_combo.findData(account.role)))
        self.enabled_check.setChecked(account.enabled)
        self.auto_login_check.setChecked(account.auto_login)
        self.url_edit.setText(account.game_url or "")

    def _save(self) -> None:
        try:
            existing = self.existing
            account_id = existing.id if existing is not None else self.id_edit.text().strip()
            if not _ID_RE.fullmatch(account_id):
                raise ValueError("Account ID ต้องเป็น A-Z a-z 0-9 _ - ยาว 1-32 ตัวอักษร")
            if existing is None and any(a.id.casefold() == account_id.casefold() for a in self.context.accounts()):
                raise ValueError(f"มีบัญชี id {account_id!r} อยู่แล้ว")
            username = self.username_edit.text().strip()
            if not username:
                raise ValueError("ต้องระบุ Username")
            display_name = self.name_edit.text().strip() or account_id
            url = self.url_edit.text().strip() or None
            if url is not None and not re.match(r"^https?://", url, re.IGNORECASE):
                raise ValueError("Game URL ต้องขึ้นต้นด้วย http:// หรือ https:// (หรือเว้นว่าง)")
            tags = _parse_tags(self.tags_edit.text())
            role = str(self.role_combo.currentData() or "alt")
            enabled = self.enabled_check.isChecked()
            auto_login = self.auto_login_check.isChecked()
            if existing is None:
                account = AccountConfig.model_validate(
                    {
                        "id": account_id,
                        "display_name": display_name,
                        "username": username,
                        "tags": tags,
                        "role": role,
                        "enabled": enabled,
                        "auto_login": auto_login,
                        "game_url": url,
                    }
                )
            else:
                raw = existing.model_dump(mode="json")
                raw.update(
                    {
                        "display_name": display_name,
                        "username": username,
                        "tags": tags,
                        "role": role,
                        "enabled": enabled,
                        "auto_login": auto_login,
                        "game_url": url,
                    }
                )
                account = AccountConfig.model_validate(raw)

            password = self.password_edit.text()
            credential: Credential | None = None
            if password:
                credential = Credential(username=username, password=password)
            elif existing is not None and (
                existing.username != username or existing.credential_name != account.credential_name
            ):
                try:
                    old = self.context.vault.get(existing.credential_name)
                    credential = old.model_copy(update={"username": username})
                except VaultError:
                    credential = None
            saved = self.context.store.upsert(account, credential)
            self.account_id = saved.id
            self.accept()
        except (ValueError, AccountStoreError, VaultError) as exc:
            QMessageBox.warning(self, "บันทึกไม่ได้", str(exc))
        except Exception as exc:  # pragma: no cover - last-resort feedback
            QMessageBox.warning(self, "บันทึกไม่ได้", f"{type(exc).__name__}: {exc}")


class AccountManagerDialog(QDialog):
    """Table of all configured accounts with add / edit / delete actions."""

    HEADERS = ["ID", "ชื่อที่แสดง", "Username", "รหัสผ่านใน vault", "URL ที่ใช้", "แท็ก"]

    def __init__(self, context: DesktopContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.context = context
        self.open_account_id: str | None = None
        self.setObjectName("AccountManagerDialog")
        self.setModal(True)
        self.setWindowTitle("จัดการบัญชี Nightcamp")
        self.resize(990, 620)
        self.setMinimumSize(800, 500)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(11)
        header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(_label("บัญชี Nightcamp", "DialogTitle"))
        self.subtitle = _label("", "DialogSubtitle")
        titles.addWidget(self.subtitle)
        header.addLayout(titles)
        header.addStretch(1)
        add_button = QPushButton("＋ เพิ่มบัญชี", self)
        add_button.setObjectName("PrimaryButton")
        add_button.clicked.connect(self._add_account)
        header.addWidget(add_button)
        layout.addLayout(header)

        self.table = QTableWidget(0, len(self.HEADERS), self)
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(44)
        header_view = self.table.horizontalHeader()
        header_view.setHighlightSections(False)
        for column, mode in (
            (0, QHeaderView.ResizeMode.ResizeToContents),
            (1, QHeaderView.ResizeMode.Stretch),
            (2, QHeaderView.ResizeMode.ResizeToContents),
            (3, QHeaderView.ResizeMode.ResizeToContents),
            (4, QHeaderView.ResizeMode.Stretch),
            (5, QHeaderView.ResizeMode.ResizeToContents),
        ):
            header_view.setSectionResizeMode(column, mode)
        self.table.doubleClicked.connect(lambda _index: self._edit_selected())
        self.table.itemSelectionChanged.connect(self._update_buttons)
        layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.btn_edit = QPushButton("แก้ไข", self)
        self.btn_edit.clicked.connect(self._edit_selected)
        self.btn_delete = QPushButton("ลบ", self)
        self.btn_delete.setObjectName("DangerButton")
        self.btn_delete.clicked.connect(self._delete_selected)
        self.btn_open = QPushButton("แสดงบนหน้าจอ", self)
        self.btn_open.clicked.connect(self._open_selected)
        actions.addWidget(self.btn_edit)
        actions.addWidget(self.btn_delete)
        actions.addWidget(self.btn_open)
        actions.addStretch(1)
        close_button = QPushButton("ปิด", self)
        close_button.clicked.connect(self.accept)
        actions.addWidget(close_button)
        layout.addLayout(actions)
        layout.addWidget(
            _label(
                "URL ที่แสดงคือ URL ที่โปรแกรมจะเปิดสำหรับบัญชีนั้น (ถ้าเว้นว่างจะใช้ URL เริ่มต้นในหน้าตั้งค่า) — "
                "รหัสผ่านไม่เคยแสดงในตาราง",
                "HintLabel",
            )
        )
        self._refresh()

    def _refresh(self, select_id: str | None = None) -> None:
        if select_id is None:
            select_id = self._selected_id()
        accounts = self.context.accounts()
        self.table.setRowCount(0)
        for account in accounts:
            row = self.table.rowCount()
            self.table.insertRow(row)
            has_password = self.context.has_credentials(account)
            cells = [
                account.id,
                account.display_name or account.id,
                account.username,
                "มีรหัสผ่าน" if has_password else "ยังไม่มี",
                self.context.account_url(account),
                ", ".join(account.tags) or "—",
            ]
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                item.setData(Qt.ItemDataRole.UserRole, account.id)
                if column == 0:
                    item.setForeground(QColor("#8fb6ff"))
                if column == 3:
                    item.setForeground(QColor("#4fe0b0" if has_password else "#ff7b8f"))
                if column == 4:
                    item.setForeground(QColor("#9ebbe6"))
                self.table.setItem(row, column, item)
            if not account.enabled:
                for column in range(len(cells)):
                    item = self.table.item(row, column)
                    if item is not None:
                        item.setForeground(QColor("#566c91"))
        with_password = sum(1 for account in accounts if self.context.has_credentials(account))
        self.subtitle.setText(
            f"{len(accounts)} บัญชี · {with_password} บัญชีมีรหัสผ่านใน vault · ดับเบิลคลิกแถวเพื่อแก้ไข"
        )
        if select_id:
            for row in range(self.table.rowCount()):
                item = self.table.item(row, 0)
                if item is not None and item.data(Qt.ItemDataRole.UserRole) == select_id:
                    self.table.selectRow(row)
                    break
        self._update_buttons()

    def _selected_id(self) -> str | None:
        row = self.table.currentRow()
        if row < 0:
            selected = self.table.selectedItems()
            if not selected:
                return None
            row = selected[0].row()
        item = self.table.item(row, 0)
        return str(item.data(Qt.ItemDataRole.UserRole)) if item is not None else None

    def _update_buttons(self) -> None:
        has_selection = self._selected_id() is not None
        self.btn_edit.setEnabled(has_selection)
        self.btn_delete.setEnabled(has_selection)
        self.btn_open.setEnabled(has_selection)

    def _add_account(self) -> None:
        dialog = AccountEditDialog(self.context, None, self)
        if dialog.exec() and dialog.account_id:
            self._refresh(select_id=dialog.account_id)

    def _edit_selected(self) -> None:
        account_id = self._selected_id()
        if not account_id:
            return
        dialog = AccountEditDialog(self.context, account_id, self)
        if dialog.exec():
            self._refresh(select_id=account_id)

    def _delete_selected(self) -> None:
        account_id = self._selected_id()
        if not account_id:
            return
        account = self.context.get_account(account_id)
        if account is None:
            return
        answer = QMessageBox.question(
            self,
            "ลบบัญชี",
            f"ลบบัญชี {account_id} ({account.display_name or account.username}) ใช่ไหม?\n\n"
            "หน้าจอที่เปิดอยู่ของบัญชีนี้จะถูกปิด และข้อมูล profile/login ที่บันทึกไว้จะถูกลบด้วย\n"
            "การลบย้อนกลับไม่ได้",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.context.store.delete(account_id, delete_credential=True)
        except Exception as exc:
            QMessageBox.warning(self, "ลบไม่ได้", f"{type(exc).__name__}: {exc}")
            return
        self._refresh()

    def _open_selected(self) -> None:
        account_id = self._selected_id()
        if not account_id:
            return
        self.open_account_id = account_id
        self.accept()


class SettingsDialog(QDialog):
    """Default game URL and data-folder shortcut."""

    def __init__(self, context: DesktopContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.context = context
        self.setModal(True)
        self.setWindowTitle("ตั้งค่า Nightcamp Viewer")
        self.setMinimumWidth(640)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(10)
        layout.addWidget(_label("ตั้งค่าโปรแกรม", "DialogTitle"))
        layout.addWidget(
            _label(
                "URL เริ่มต้นใช้กับทุกบัญชีที่ไม่ได้ระบุ Game URL เฉพาะบัญชี — บัญชีที่ตั้ง URL ไว้เองจะใช้ค่านั้นก่อน",
                "DialogSubtitle",
            )
        )
        card = QFrame(self)
        card.setObjectName("DialogCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 14, 16, 14)
        card_layout.setSpacing(6)
        card_layout.addWidget(_label("URL เริ่มต้นของ Nightcamp", "FieldLabel"))
        self.url_edit = QLineEdit(card)
        self.url_edit.setText(context.default_game_url())
        self.url_edit.setPlaceholderText(DEFAULT_GAME_URL)
        card_layout.addWidget(self.url_edit)
        card_layout.addWidget(
            _label(
                f"ค่าเริ่มต้นที่แนะนำ: {DEFAULT_GAME_URL}\n"
                "ข้อมูลบัญชีและ vault: " + str(context.paths.accounts_file.parent) + " · " + str(context.paths.vault_db),
                "HintLabel",
            )
        )
        card_layout.addSpacing(9)
        card_layout.addWidget(_label("อัปเดตผ่าน GitHub Releases", "SectionLabel"))
        card_layout.addWidget(_label("GitHub repository (owner/repository)", "FieldLabel"))
        self.repo_edit = QLineEdit(card)
        self.repo_edit.setText(context.github_repo())
        self.repo_edit.setPlaceholderText("เช่น yourname/nightcamp-viewer")
        card_layout.addWidget(self.repo_edit)
        self.auto_update_check = QCheckBox("ตรวจหาอัปเดตอัตโนมัติเมื่อเปิดโปรแกรม", card)
        self.auto_update_check.setChecked(context.auto_update_check())
        card_layout.addWidget(self.auto_update_check)
        card_layout.addWidget(
            _label(
                "ต้องเป็น GitHub repo แบบ public ที่มี Release (แท็ก vX.Y.Z) และ asset ชื่อ manifest.json + "
                "NightcampViewer-X.Y.Z.zip — workflow ใน .github/workflows/release.yml จะสร้างให้เมื่อ push tag",
                "HintLabel",
            )
        )
        layout.addWidget(card)

        shortcuts = QHBoxLayout()
        open_data = QPushButton("เปิดโฟลเดอร์ข้อมูล", self)
        open_data.clicked.connect(self._open_data_dir)
        reset = QPushButton("คืนค่า URL เริ่มต้น", self)
        reset.clicked.connect(lambda: self.url_edit.setText(DEFAULT_GAME_URL))
        shortcuts.addWidget(open_data)
        shortcuts.addWidget(reset)
        shortcuts.addStretch(1)
        layout.addLayout(shortcuts)
        layout.addStretch(1)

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

    def _open_data_dir(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.context.desktop_dir)))

    def _save(self) -> None:
        url = self.url_edit.text().strip()
        if not re.match(r"^https?://", url, re.IGNORECASE):
            QMessageBox.warning(self, "URL ไม่ถูกต้อง", "URL ต้องขึ้นต้นด้วย http:// หรือ https://")
            return
        repo = self.repo_edit.text().strip()
        if repo and not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
            QMessageBox.warning(
                self, "GitHub repository ไม่ถูกต้อง", "ต้องอยู่ในรูปแบบ owner/repository เช่น yourname/nightcamp-viewer"
            )
            return
        self.context.prefs["game_url"] = url
        self.context.prefs["github_repo"] = repo
        self.context.prefs["auto_update_check"] = self.auto_update_check.isChecked()
        self.context.save_prefs()
        self.accept()


__all__ = ["AccountEditDialog", "AccountManagerDialog", "SettingsDialog"]
