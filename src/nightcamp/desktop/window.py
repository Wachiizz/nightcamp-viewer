"""Native multi-view Nightcamp window: tabs are panes, each with its own profile."""

from __future__ import annotations

import json
import logging
import re
import shutil
import time
import uuid
from typing import Any

from PySide6.QtCore import (
    QAbstractAnimation,
    QByteArray,
    QEasingCurve,
    QEvent,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    QSize,
    Qt,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineProfileBuilder,
    QWebEngineSettings,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QBoxLayout,
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedLayout,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..core.config import PROJECT_ROOT, AccountConfig
from ..core.vault import VaultError
from .context import DesktopContext

_log = logging.getLogger("nightcamp.desktop")

MAX_RESTORE_PANES = 12


def logo_pixmap(size: int) -> QPixmap | None:
    pixmap = QPixmap(str(PROJECT_ROOT / "src" / "nightcamp" / "desktop" / "assets" / "logo.svg"))
    if pixmap.isNull():
        return None
    return pixmap.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)


def _set_selected_property(widget: QWidget, selected: bool) -> None:
    widget.setProperty("selected", "true" if selected else "false")
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def _standard_user_agent(default: str) -> str:
    """Use a regular desktop Chrome UA (no QtWebEngine token) for compatibility."""

    cleaned = re.sub(r"\s*QtWebEngine/[\d.]+", "", default).strip()
    return cleaned or default


_LOGIN_HELPERS_JS = r"""
  function __ncVisible(el) {
    if (!el) return false;
    const s = getComputedStyle(el), r = el.getBoundingClientRect();
    return s.display !== 'none' && s.visibility !== 'hidden' && s.opacity !== '0'
      && r.width > 1 && r.height > 1 && r.bottom > 0 && r.right > 0;
  }
  function __ncLoginFields() {
    const inputs = Array.from(document.querySelectorAll('input')).filter(__ncVisible);
    const passEl = inputs.find(i => (i.classList && i.classList.contains('cs-pass'))
      || (i.type || '').toLowerCase() === 'password');
    const emailEl = inputs.find(i => i !== passEl && (
      (i.classList && i.classList.contains('cs-user'))
      || (i.autocomplete || '').toLowerCase() === 'username'
      || (i.type || '').toLowerCase() === 'email'
      || /email|อีเมล/i.test((i.placeholder || '') + ' ' + (i.name || ''))
    ));
    const buttons = Array.from(document.querySelectorAll(
      'form.cs-form button[type="submit"], button.cs-ok[type="submit"], button[type="submit"]'
    )).filter(__ncVisible);
    const submit = buttons.find(b => /เข้าสู่ระบบ|log\s*in|sign\s*in/i.test(b.innerText || ''))
      || buttons.find(b => b.closest && b.closest('form.cs-form'));
    return {emailEl, passEl, submit};
  }
  function __ncServerEnterButton() {
    return Array.from(document.querySelectorAll('button.ss-go, button')).filter(__ncVisible)
      .find(b => /(^|\s)ss-go(\s|$)/.test(b.className || ''));
  }
  function __ncSetValue(el, value) {
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
    setter.call(el, value);
    el.dispatchEvent(new Event('input', {bubbles: true}));
    el.dispatchEvent(new Event('change', {bubbles: true}));
    el.dispatchEvent(new Event('blur', {bubbles: true}));
  }
"""

_LOGIN_PROBE_JS = (
    "(function() {"
    + _LOGIN_HELPERS_JS
    + " const f = __ncLoginFields();"
    + " if (f.emailEl && f.passEl) return 'form';"
    + " if (__ncServerEnterButton()) return 'server';"
    + " return 'idle';"
    + "})()"
)


def _login_script(username: str, password: str, *, allow_enter: bool) -> str:
    return (
        "(function(username, password, allowEnter) {"
        + _LOGIN_HELPERS_JS
        + " const f = __ncLoginFields();"
        + " if (f.emailEl && f.passEl) {"
        + "   __ncSetValue(f.emailEl, username);"
        + "   __ncSetValue(f.passEl, password);"
        + "   if (f.submit) { f.submit.click(); return 'submitted'; }"
        + "   return 'filled-no-submit';"
        + " }"
        + " if (allowEnter) { const enter = __ncServerEnterButton();"
        + "   if (enter) { enter.click(); return 'entered'; } }"
        + " return 'idle';"
        + f"}})({json.dumps(username)}, {json.dumps(password)}, {'true' if allow_enter else 'false'})"
    )


class AccountCard(QFrame):
    """A small glass account row; collapses to an avatar-only icon."""

    clicked = Signal(str)
    close_requested = Signal(str)
    edit_requested = Signal(str)

    def __init__(self, account: AccountConfig, collapsed: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.account = account
        self.account_id = account.id
        self._collapsed = collapsed
        self._number: int | None = None
        self.setObjectName("AccountCard")
        self.setProperty("selected", "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(9, 8, 9, 8)
        self._layout.setSpacing(10)
        self.avatar_wrap = QWidget(self)
        self.avatar_wrap.setFixedSize(34, 34)
        self.avatar = QLabel(self.avatar_wrap)
        self.avatar.setObjectName("AccountAvatar")
        self.avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.avatar.setGeometry(0, 0, 34, 34)
        self.presence = QLabel(self.avatar_wrap)
        self.presence.setObjectName("AccountPresence")
        self.presence.setFixedSize(10, 10)
        self.presence.setGeometry(23, 22, 10, 10)
        for widget in (self.avatar, self.presence):
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.text_wrap = QWidget(self)
        text_layout = QVBoxLayout(self.text_wrap)
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(1)
        self.name_label = QLabel("", self.text_wrap)
        self.name_label.setObjectName("AccountName")
        self.status_label = QLabel("ยังไม่เปิดหน้าจอ", self.text_wrap)
        self.status_label.setObjectName("AccountStatus")
        for widget in (self.text_wrap, self.name_label, self.status_label):
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        text_layout.addWidget(self.name_label)
        text_layout.addWidget(self.status_label)
        self.number_label = QLabel("", self)
        self.number_label.setObjectName("AccountNumber")
        self.number_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.number_label.setFixedSize(19, 19)
        self.number_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._layout.addWidget(self.avatar_wrap)
        self._layout.addWidget(self.text_wrap, 1)
        self._layout.addWidget(self.number_label)
        self.set_account(account)
        self.set_collapsed(collapsed)

    def set_account(self, account: AccountConfig) -> None:
        self.account = account
        initial = (account.display_name or account.id or "?").strip()[:1].upper() or "?"
        self.avatar.setText(initial)
        self.avatar.setProperty("variant", "primary" if account.role == "main" else "alt")
        self.name_label.setText(account.display_name or account.id)
        self.setToolTip(f"{account.display_name or account.id} · @{account.username}\nคลิกเพื่อเปิด/สลับหน้าจอ")
        _repolish(self.avatar)
        self.set_number(self._number)

    def set_collapsed(self, collapsed: bool) -> None:
        self._collapsed = collapsed
        self.text_wrap.setVisible(not collapsed)
        self.number_label.setVisible((not collapsed) and self._number is not None)
        self._layout.setContentsMargins(0, 0, 0, 0) if collapsed else self._layout.setContentsMargins(9, 8, 9, 8)
        self._layout.setSpacing(0 if collapsed else 10)
        if collapsed:
            self.setFixedSize(43, 43)
            self.avatar_wrap.setFixedSize(32, 32)
            self.avatar.setGeometry(0, 0, 32, 32)
            self.presence.setGeometry(21, 20, 10, 10)
        else:
            self.setMinimumWidth(0)
            self.setMaximumWidth(16777215)
            self.setFixedHeight(55)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self.avatar_wrap.setFixedSize(34, 34)
            self.avatar.setGeometry(0, 0, 34, 34)
            self.presence.setGeometry(23, 22, 10, 10)

    def set_selected(self, selected: bool) -> None:
        _set_selected_property(self, selected)

    def set_number(self, number: int | None) -> None:
        self._number = number
        if number is not None:
            self.number_label.setText(str(number))
        self.number_label.setVisible((not self._collapsed) and number is not None)

    def set_state(self, state: str | None) -> None:
        if not self.account.enabled:
            text, presence = "ปิดใช้งาน", "off"
        elif not state:
            text, presence = "ยังไม่เปิดหน้าจอ", "off"
        elif state == "ok":
            text, presence = "กำลังเล่น", "ok"
        elif state == "loading":
            text, presence = "กำลังโหลด…", "warn"
        elif state == "error":
            text, presence = "โหลดไม่สำเร็จ", "bad"
        else:
            text, presence = "พร้อม", "warn"
        self.status_label.setText(text)
        self.presence.setProperty("state", presence)
        _repolish(self.presence)

    def _show_context_menu(self, position: QPoint) -> None:
        menu = QMenu(self)
        open_action = menu.addAction("เปิด / สลับหน้าจอนี้")
        open_action.triggered.connect(lambda: self.clicked.emit(self.account_id))
        close_action = menu.addAction("ปิดหน้าจอนี้")
        close_action.setEnabled(self._number is not None)
        close_action.triggered.connect(lambda: self.close_requested.emit(self.account_id))
        menu.addSeparator()
        edit_action = menu.addAction("แก้ไขบัญชี…")
        edit_action.triggered.connect(lambda: self.edit_requested.emit(self.account_id))
        menu.exec(self.mapToGlobal(position))

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.account_id)
            event.accept()
            return
        super().mousePressEvent(event)


class Sidebar(QFrame):
    """Glass navigation rail; expanded shows accounts, collapsed becomes an icon dock."""

    WIDTH_EXPANDED = 258
    WIDTH_COLLAPSED = 80
    toggle_requested = Signal()
    account_clicked = Signal(str)
    close_account_requested = Signal(str)
    edit_account_requested = Signal(str)
    add_requested = Signal()
    settings_requested = Signal()

    def __init__(self, collapsed: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self._collapsed = bool(collapsed)
        self.account_cards: dict[str, AccountCard] = {}
        self._signature: tuple[Any, ...] | None = None
        self._width_anim: QParallelAnimationGroup | None = None
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(14, 19, 14, 15)
        self.main_layout.setSpacing(0)

        self.brand_row = QWidget(self)
        self.brand_layout = QHBoxLayout(self.brand_row)
        self.brand_layout.setContentsMargins(3, 0, 3, 0)
        self.brand_layout.setSpacing(10)
        self.brand_row.setFixedHeight(58)
        self.logo_label = QLabel(self.brand_row)
        self.logo_label.setObjectName("BrandLogo")
        self.logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.logo_label.setFixedSize(36, 36)
        pixmap = logo_pixmap(36)
        if pixmap is None or pixmap.isNull():
            self.logo_label.setText("NC")
            self.logo_label.setStyleSheet("color:#afc4ff;font-weight:700;font-size:11pt;")
        else:
            self.logo_label.setPixmap(pixmap)
        self.brand_text = QWidget(self.brand_row)
        brand_text_layout = QVBoxLayout(self.brand_text)
        brand_text_layout.setContentsMargins(0, 0, 0, 0)
        brand_text_layout.setSpacing(0)
        brand_name = QLabel("Nightcamp", self.brand_text)
        brand_name.setObjectName("BrandName")
        brand_sub = QLabel("VIEWER", self.brand_text)
        brand_sub.setObjectName("BrandSub")
        brand_text_layout.addWidget(brand_name)
        brand_text_layout.addWidget(brand_sub)
        self.btn_toggle = QToolButton(self.brand_row)
        self.btn_toggle.setObjectName("SidebarToggle")
        self.btn_toggle.setText("◧")
        self.btn_toggle.setFixedSize(29, 29)
        self.btn_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle.setToolTip("ย่อ / ขยาย sidebar (Ctrl+B)")
        self.btn_toggle.clicked.connect(self.toggle_requested.emit)
        self.brand_layout.addWidget(self.logo_label)
        self.brand_layout.addWidget(self.brand_text)
        self.brand_layout.addStretch(1)
        self.brand_layout.addWidget(self.btn_toggle)
        self.main_layout.addWidget(self.brand_row)

        self.section_widget = QWidget(self)
        section_layout = QHBoxLayout(self.section_widget)
        section_layout.setContentsMargins(7, 0, 7, 0)
        section_layout.setSpacing(6)
        section_title = QLabel("บัญชีที่ผูกไว้", self.section_widget)
        section_title.setObjectName("SidebarSectionLabel")
        self.count_label = QLabel("0", self.section_widget)
        self.count_label.setObjectName("SidebarCount")
        self.count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.count_label.setFixedHeight(19)
        section_layout.addWidget(section_title)
        section_layout.addStretch(1)
        section_layout.addWidget(self.count_label)
        self.main_layout.addWidget(self.section_widget)
        self.main_layout.addSpacing(8)

        self.accounts_widget = QWidget(self)
        self.accounts_layout = QVBoxLayout(self.accounts_widget)
        self.accounts_layout.setContentsMargins(0, 0, 0, 0)
        self.accounts_layout.setSpacing(6)
        self.main_layout.addWidget(self.accounts_widget)
        self.main_layout.addSpacing(5)
        self.btn_add = QPushButton("＋   เพิ่มบัญชี", self)
        self.btn_add.setObjectName("AddAccountButton")
        self.btn_add.setFixedHeight(37)
        self.btn_add.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_add.clicked.connect(self.add_requested.emit)
        self.main_layout.addWidget(self.btn_add)
        self.main_layout.addStretch(1)

        self.footer = QWidget(self)
        footer_layout = QVBoxLayout(self.footer)
        footer_layout.setContentsMargins(0, 0, 0, 0)
        footer_layout.setSpacing(5)
        self.btn_settings = QPushButton("⚙   ตั้งค่า", self.footer)
        self.btn_settings.setObjectName("SideNavButton")
        self.btn_settings.setFixedHeight(36)
        self.btn_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_settings.clicked.connect(self.settings_requested.emit)
        self.version_label = QLabel(f"Nightcamp Viewer · v{__version__}", self.footer)
        self.version_label.setObjectName("SidebarVersion")
        self.version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer_layout.addWidget(self.btn_settings)
        footer_layout.addWidget(self.version_label)
        self.main_layout.addWidget(self.footer)
        self.set_collapsed(self._collapsed, animate=False)

    @property
    def collapsed(self) -> bool:
        return self._collapsed

    def set_collapsed(self, collapsed: bool, *, animate: bool = False) -> None:
        self._collapsed = bool(collapsed)
        self._apply_collapsed_visuals()
        target = self.WIDTH_COLLAPSED if self._collapsed else self.WIDTH_EXPANDED
        if not animate or not self.isVisible():
            if self._width_anim is not None:
                self._width_anim.stop()
                self._width_anim = None
            self.setFixedWidth(target)
            return
        if self._width_anim is not None:
            self._width_anim.stop()
        group = QParallelAnimationGroup(self)
        start_width = self.width()
        for prop in (b"minimumWidth", b"maximumWidth"):
            animation = QPropertyAnimation(self, prop, group)
            animation.setDuration(240)
            animation.setStartValue(start_width)
            animation.setEndValue(target)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            group.addAnimation(animation)
        self._width_anim = group
        group.finished.connect(lambda: self._finish_width_animation(target))
        group.start(QAbstractAnimation.DeletionPolicy.KeepWhenStopped)

    def _finish_width_animation(self, target: int) -> None:
        self.setFixedWidth(target)
        self._width_anim = None

    def _apply_collapsed_visuals(self) -> None:
        collapsed = self._collapsed
        self.brand_text.setVisible(not collapsed)
        self.section_widget.setVisible(not collapsed)
        self.version_label.setVisible(not collapsed)
        if collapsed:
            self.main_layout.setContentsMargins(0, 18, 0, 15)
            self.brand_layout.setDirection(QBoxLayout.Direction.TopToBottom)
            self.brand_layout.setContentsMargins(0, 0, 0, 0)
            self.brand_layout.setSpacing(10)
            self.brand_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            self.brand_row.setFixedHeight(86)
            self.logo_label.setFixedSize(38, 38)
            self.btn_toggle.setFixedSize(30, 30)
            self.btn_add.setText("＋")
            self.btn_add.setFixedSize(43, 43)
            self.btn_add.setProperty("collapsed", "true")
            self.btn_settings.setText("⚙")
            self.btn_settings.setFixedSize(42, 42)
            self.btn_settings.setProperty("collapsed", "true")
            self.accounts_widget.setFixedWidth(43)
            self.accounts_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        else:
            self.main_layout.setContentsMargins(14, 19, 14, 15)
            self.brand_layout.setDirection(QBoxLayout.Direction.LeftToRight)
            self.brand_layout.setContentsMargins(3, 0, 3, 0)
            self.brand_layout.setSpacing(10)
            self.brand_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)
            self.brand_row.setFixedHeight(58)
            self.logo_label.setFixedSize(36, 36)
            self.btn_toggle.setFixedSize(29, 29)
            self.btn_add.setText("＋   เพิ่มบัญชี")
            self.btn_add.setMinimumWidth(0)
            self.btn_add.setMaximumWidth(16777215)
            self.btn_add.setFixedHeight(37)
            self.btn_add.setProperty("collapsed", "false")
            self.btn_settings.setText("⚙   ตั้งค่า")
            self.btn_settings.setMinimumWidth(0)
            self.btn_settings.setMaximumWidth(16777215)
            self.btn_settings.setFixedHeight(36)
            self.btn_settings.setProperty("collapsed", "false")
            self.accounts_widget.setMinimumWidth(0)
            self.accounts_widget.setMaximumWidth(16777215)
            self.accounts_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        for card in self.account_cards.values():
            card.set_collapsed(collapsed)
        _repolish(self.btn_add)
        _repolish(self.btn_settings)

    def refresh_accounts(
        self,
        accounts: list[AccountConfig],
        active_id: str | None,
        pane_states: dict[str, str],
        pane_numbers: dict[str, int],
    ) -> None:
        signature = tuple(
            (account.id, account.display_name, account.username, account.enabled, account.role) for account in accounts
        )
        if signature != self._signature:
            while self.accounts_layout.count():
                item = self.accounts_layout.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.setParent(None)
                    widget.deleteLater()
            self.account_cards.clear()
            for account in accounts:
                card = AccountCard(account, collapsed=self._collapsed, parent=self.accounts_widget)
                card.clicked.connect(self.account_clicked.emit)
                card.close_requested.connect(self.close_account_requested.emit)
                card.edit_requested.connect(self.edit_account_requested.emit)
                self.accounts_layout.addWidget(card)
                self.account_cards[account.id] = card
            self._signature = signature
        self.count_label.setText(str(len(accounts)))
        for account in accounts:
            card = self.account_cards.get(account.id)
            if card is None:
                continue
            card.set_selected(account.id == active_id)
            card.set_state(pane_states.get(account.id))
            card.set_number(pane_numbers.get(account.id))


class GamePane(QFrame):
    """One embedded Chromium view (QtWebEngine) with an isolated persistent profile."""

    activated = Signal(str)
    state_changed = Signal(str, str)
    close_requested = Signal(str)

    def __init__(self, context: DesktopContext, account: AccountConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.context = context
        self.account = account
        self.account_id = account.id
        self.profile: QWebEngineProfile | None = None
        self.page: QWebEnginePage | None = None
        self.view: QWebEngineView | None = None
        self.profile_base = context.profile_dir(account.id)
        self._load_failed = False
        self._started = False
        self._state = "idle"
        self._auto_login_attempted = False
        self._auto_login_entered = False
        self._auto_login_in_flight = False
        self._auto_login_attempted_at = 0.0

        self.setObjectName("GamePane")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumWidth(260)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        bar = QFrame(self)
        bar.setObjectName("PaneBar")
        bar.setFixedHeight(46)
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(11, 0, 9, 0)
        bar_layout.setSpacing(7)
        self.dot = QLabel("●", bar)
        self.dot.setObjectName("PaneDot")
        self.title_label = QLabel(self._title(), bar)
        self.title_label.setObjectName("PaneTitle")
        self.title_label.setMaximumWidth(260)
        self.user_label = QLabel("", bar)
        self.user_label.setObjectName("PaneUser")
        self.state_label = QLabel("ยังไม่เปิด", bar)
        self.state_label.setObjectName("PaneState")
        bar_layout.addWidget(self.dot)
        bar_layout.addWidget(self.title_label)
        bar_layout.addWidget(self.user_label)
        bar_layout.addStretch(1)
        bar_layout.addWidget(self.state_label)
        self.btn_fill = self._make_button("", "เข้าสู่ระบบด้วยอีเมล/รหัสผ่านจาก vault (ผู้ใช้กดเอง)", self._fill_credentials)
        self.btn_fill.setIcon(QIcon(str(PROJECT_ROOT / "src" / "nightcamp" / "desktop" / "assets" / "icons" / "key.svg")))
        self.btn_fill.setIconSize(QSize(15, 15))
        self.btn_home = self._make_button("⌂", "กลับหน้าแรกของเกมสำหรับบัญชีนี้", self.go_home)
        self.btn_reload = self._make_button("⟳", "โหลดหน้าใหม่ (F5)", self.reload)
        self.btn_close = self._make_button("×", "ปิดหน้าจอนี้ (ไม่ลบบัญชี)", lambda: self.close_requested.emit(self.account_id))
        self.btn_fill.setProperty("key", "true")
        for button in (self.btn_fill, self.btn_home, self.btn_reload, self.btn_close):
            button.setFixedSize(25, 25)
            bar_layout.addWidget(button)
        outer.addWidget(bar)

        self.host = QWidget(self)
        self.host.setObjectName("WebHost")
        self.stack = QStackedLayout(self.host)
        self.stack.setContentsMargins(0, 0, 0, 0)
        self.stack.setStackingMode(QStackedLayout.StackingMode.StackAll)

        self.loading_overlay = self._build_overlay("loading")
        self.error_overlay = self._build_overlay("error")
        self.stack.addWidget(self.loading_overlay)
        self.stack.addWidget(self.error_overlay)
        outer.addWidget(self.host, 1)
        self.update_account(account)
        self._set_state("idle")
        self.loading_overlay.hide()
        self.error_overlay.hide()
        self._auto_login_timer = QTimer(self)
        self._auto_login_timer.setInterval(1500)
        self._auto_login_timer.timeout.connect(self._auto_login_tick)

    def _title(self) -> str:
        return self.account.display_name or self.account.id

    def set_active(self, active: bool) -> None:
        self.setProperty("active", "true" if active else "false")
        _repolish(self)

    def _make_button(self, text: str, tip: str, slot: Any) -> QToolButton:
        button = QToolButton(self)
        button.setObjectName("PaneButton")
        button.setText(text)
        button.setToolTip(tip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setAutoRaise(True)
        button.clicked.connect(slot)
        return button

    def _build_overlay(self, kind: str) -> QWidget:
        overlay = QWidget(self.host)
        overlay.setObjectName("LoadingOverlay" if kind == "loading" else "ErrorOverlay")
        overlay.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QVBoxLayout(overlay)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark = QLabel(overlay)
        mark.setObjectName("OverlayMark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = logo_pixmap(70)
        if pixmap is not None:
            mark.setPixmap(pixmap)
        else:
            mark.setText("NC")
        title = QLabel(overlay)
        title.setObjectName("OverlayTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub = QLabel(overlay)
        sub.setObjectName("OverlaySub")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setWordWrap(True)
        layout.addWidget(mark)
        layout.addSpacing(7)
        layout.addWidget(title)
        layout.addWidget(sub)
        if kind == "loading":
            progress = QProgressBar(overlay)
            progress.setObjectName("LoadProgress")
            progress.setRange(0, 100)
            progress.setTextVisible(False)
            progress.setFixedWidth(250)
            layout.addSpacing(6)
            layout.addWidget(progress)
            overlay._title = title  # type: ignore[attr-defined]
            overlay._sub = sub  # type: ignore[attr-defined]
            overlay._progress = progress  # type: ignore[attr-defined]
        else:
            retry = QPushButton("ลองอีกครั้ง", overlay)
            retry.setObjectName("PrimaryButton")
            retry.setCursor(Qt.CursorShape.PointingHandCursor)
            retry.clicked.connect(self.go_home)
            layout.addSpacing(12)
            layout.addWidget(retry)
            overlay._title = title  # type: ignore[attr-defined]
            overlay._sub = sub  # type: ignore[attr-defined]
        return overlay

    # ------------------------------------------------------------------ startup and teardown
    def start(self) -> None:
        if self._started:
            return
        self._started = True
        self.loading_overlay.show()
        self.error_overlay.hide()
        base = self.profile_base
        storage_path = base / "profile"
        cache_path = base / "cache"
        storage_path.mkdir(parents=True, exist_ok=True)
        cache_path.mkdir(parents=True, exist_ok=True)
        try:
            builder = QWebEngineProfileBuilder()
            builder.setPersistentStoragePath(str(storage_path))
            builder.setCachePath(str(cache_path))
            builder.setPersistentCookiesPolicy(
                QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
            )
            builder.setHttpCacheType(QWebEngineProfile.HttpCacheType.DiskHttpCache)
            profile = builder.createProfile(
                f"nightcamp-viewer-{self.account.id}-{uuid.uuid4().hex[:8]}", self
            )
            self.profile = profile
            try:
                profile.setHttpUserAgent(_standard_user_agent(profile.httpUserAgent()))
                profile.setHttpAcceptLanguage("th-TH,th;q=0.9,en-US;q=0.8,en;q=0.7")
                profile.setSpellCheckEnabled(False)
            except Exception as exc:
                _log.debug("profile attribute setup: %s", type(exc).__name__)
        except Exception as exc:
            _log.exception("could not create QtWebEngine profile for %s", self.account.id)
            self._show_error("สร้างโปรไฟล์ Chromium ไม่สำเร็จ", f"{type(exc).__name__}: {exc}")
            return

        view = QWebEngineView(self.host)
        page = QWebEnginePage(profile, view)
        view.setPage(page)
        self.view = view
        self.page = page
        self.stack.addWidget(view)
        self.loading_overlay.raise_()
        self.error_overlay.raise_()
        try:
            page.setBackgroundColor(QColor("#050b0d"))
        except Exception:
            pass
        self._configure_web_settings(page.settings())

        view.loadStarted.connect(self._on_load_started)
        view.loadProgress.connect(self._on_load_progress)
        view.loadFinished.connect(self._on_load_finished)
        view.renderProcessTerminated.connect(self._on_render_terminated)
        view.urlChanged.connect(self._on_url_changed)
        for target in (view, view.focusProxy()):
            if target is not None:
                target.installEventFilter(self)
        self._auto_login_timer.start()
        self.go_home()

    def _configure_web_settings(self, settings: QWebEngineSettings) -> None:
        wanted = {
            "JavascriptEnabled": True,
            "LocalStorageEnabled": True,
            "WebGLEnabled": True,
            "Accelerated2dCanvasEnabled": True,
            "PlaybackRequiresUserGesture": False,
            "JavascriptCanOpenWindows": False,
            "FullScreenSupportEnabled": True,
            "LinksIncludedInFocusChain": True,
            "FocusOnNavigationEnabled": False,
        }
        for name, value in wanted.items():
            attribute = getattr(QWebEngineSettings.WebAttribute, name, None)
            if attribute is None:
                continue
            try:
                settings.setAttribute(attribute, value)
            except Exception:
                pass

    def shutdown(self) -> None:
        try:
            self._auto_login_timer.stop()
        except Exception:
            pass
        view = self.view
        page = self.page
        profile = self.profile
        self.view = None
        try:
            if view is not None:
                try:
                    view.loadStarted.disconnect(self._on_load_started)
                    view.loadProgress.disconnect(self._on_load_progress)
                    view.loadFinished.disconnect(self._on_load_finished)
                    view.renderProcessTerminated.disconnect(self._on_render_terminated)
                    view.urlChanged.disconnect(self._on_url_changed)
                except Exception:
                    pass
                try:
                    view.stop()
                except Exception:
                    pass
                view.close()
                view.deleteLater()
            if page is not None:
                page.deleteLater()
            if profile is not None:
                profile.deleteLater()
        except Exception as exc:
            _log.debug("pane shutdown error: %s", type(exc).__name__)
        self.page = None
        self.profile = None

    # ------------------------------------------------------------------ account / loading state
    def update_account(self, account: AccountConfig) -> None:
        self.account = account
        self.account_id = account.id
        self.title_label.setText(self._title())
        self.title_label.setToolTip(f"{account.id} · {account.username}")
        self.user_label.setText(f"@{account.username}" if account.username else "")
        has_credentials = self.context.has_credentials(account)
        self.btn_fill.setEnabled(True)
        self.btn_fill.setToolTip(
            "กรอกอีเมล/รหัสผ่านจาก vault แล้วกดเข้าสู่ระบบให้ทันที (ผู้ใช้กดเอง)"
            if has_credentials
            else "ยังไม่มีรหัสผ่านใน vault — คลิกเพื่อบันทึกรหัสผ่านและเข้าสู่ระบบ"
        )

    def _set_state(self, state: str) -> None:
        colors = {"idle": "#66758e", "loading": "#aebfe8", "ok": "#82e2b9", "error": "#ff8b9e"}
        texts = {"idle": "ยังไม่เปิด", "loading": "กำลังโหลด…", "ok": "กำลังเล่น", "error": "โหลดไม่สำเร็จ"}
        self._state = state
        self.dot.setStyleSheet(f"color:{colors.get(state, '#66758e')}; background:transparent;")
        self.state_label.setStyleSheet(f"color:{colors.get(state, '#66758e')}; background:transparent; font-size:8.5pt;")
        self.state_label.setText(texts.get(state, state))
        self.state_changed.emit(self.account_id, state)

    def _on_url_changed(self, url: QUrl) -> None:
        host = url.host() or url.scheme()
        if host:
            self.state_label.setToolTip(url.toString()[:500])

    def go_home(self) -> None:
        url = self.context.account_url(self.account)
        if not url:
            self._show_error("ยังไม่ได้ตั้ง URL ของเกม", "แก้ URL ในหน้าจัดการบัญชี หรือตั้งค่า URL เริ่มต้น")
            return
        self._load_failed = False
        self.loading_overlay._title.setText("กำลังเปิด Nightcamp")  # type: ignore[attr-defined]
        self.loading_overlay._sub.setText(f"{self._title()}  ·  {url}")  # type: ignore[attr-defined]
        self.loading_overlay._progress.setValue(0)  # type: ignore[attr-defined]
        self.loading_overlay.show()
        self.error_overlay.hide()
        self._set_state("loading")
        if self.view is None:
            return
        self.view.load(QUrl(url))

    def reload(self) -> None:
        if self.view is None:
            return
        if self._load_failed or self.view.url().isEmpty() or self.view.url().scheme() in {"", "about"}:
            self.go_home()
            return
        self._load_failed = False
        self.loading_overlay.show()
        self.error_overlay.hide()
        self._set_state("loading")
        self.view.reload()

    def _on_load_started(self) -> None:
        self._auto_login_attempted = False
        self._auto_login_entered = False
        self._auto_login_in_flight = False
        self._auto_login_attempted_at = 0.0
        self._set_state("loading")
        if self.loading_overlay.isHidden() and not self.error_overlay.isVisible():
            self.loading_overlay.show()
        self.activated.emit(self.account_id)

    def _on_load_progress(self, progress: int) -> None:
        try:
            self.loading_overlay._progress.setValue(progress)  # type: ignore[attr-defined]
        except Exception:
            pass

    def _on_load_finished(self, ok: bool) -> None:
        if ok:
            self._load_failed = False
            self.loading_overlay.hide()
            self.error_overlay.hide()
            self._set_state("ok")
            return
        url = self.view.url().toString() if self.view is not None else ""
        if not url or url == "about:blank":
            return
        self._show_error(
            "โหลดหน้า Nightcamp ไม่สำเร็จ",
            "ตรวจ Wi-Fi/อินเทอร์เน็ต หรือ URL ของเกม แล้วกดลองอีกครั้ง",
        )

    def _on_render_terminated(self, status: Any, exit_code: int) -> None:
        _log.warning("renderer terminated for %s: %s (%s)", self.account.id, status, exit_code)
        self._show_error(
            "ตัวแสดงผลหน้าเกมหยุดทำงาน",
            "กดลองอีกครั้งเพื่อเปิดหน้าใหม่ (ข้อมูล login ใน profile ยังอยู่)",
        )

    def _show_error(self, title: str, subtitle: str) -> None:
        self._load_failed = True
        self.loading_overlay.hide()
        self.error_overlay._title.setText(title)  # type: ignore[attr-defined]
        self.error_overlay._sub.setText(subtitle)  # type: ignore[attr-defined]
        self.error_overlay.show()
        self.error_overlay.raise_()
        self._set_state("error")

    # ------------------------------------------------------------------ user actions
    def focus_view(self) -> None:
        self.activated.emit(self.account_id)
        if self.view is not None:
            self.view.setFocus(Qt.FocusReason.OtherFocusReason)

    def eventFilter(self, watched: Any, event: Any) -> bool:  # noqa: N802 - Qt API
        if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.FocusIn):
            self.activated.emit(self.account_id)
        return super().eventFilter(watched, event)

    def _fill_credentials(self) -> None:
        account = self.context.get_account(self.account.id)
        if account is None:
            return
        try:
            credential = self.context.vault.get(account.credential_name)
        except VaultError:
            # Let the user save the password for this account right from the pane.
            # This is the only manual step; later logins use the vault automatically.
            from .dialogs import AccountEditDialog

            dialog = AccountEditDialog(self.context, self.account.id, self)
            if dialog.exec():
                updated = self.context.get_account(self.account.id)
                if updated is not None:
                    self.update_account(updated)
                    if self.context.has_credentials(updated):
                        self._fill_credentials()
            return
        if self.page is None:
            QMessageBox.information(self, "ยังโหลดไม่เสร็จ", "รอหน้าเกมโหลดเสร็จก่อน แล้วลองอีกครั้ง")
            return
        self.page.runJavaScript(
            _login_script(credential.username, credential.password, allow_enter=True),
            self._on_manual_login_result,
        )

    @staticmethod
    def _js_state(result: Any) -> str:
        if hasattr(result, "toVariant"):
            try:
                result = result.toVariant()
            except Exception:
                pass
        return str(result or "idle")

    def _on_manual_login_result(self, result: Any) -> None:
        state = self._js_state(result)
        if state == "submitted":
            QMessageBox.information(
                self,
                "เข้าสู่ระบบให้แล้ว",
                "กรอกอีเมล/รหัสผ่านจาก vault และกดปุ่ม “เข้าสู่ระบบ” ให้แล้วครับ\nรอเกมโหลดสักครู่",
            )
        elif state == "entered":
            QMessageBox.information(
                self,
                "เข้าเกมให้แล้ว",
                "คลิกปุ่ม “เข้าเกม” ให้แล้วครับ\nหากมีหน้าเข้าสู่ระบบ ระบบจะกรอกและส่งให้อัตโนมัติ",
            )
        elif state == "filled-no-submit":
            QMessageBox.warning(
                self,
                "ไม่พบปุ่มเข้าสู่ระบบ",
                "กรอกอีเมล/รหัสผ่านในหน้าแล้ว แต่ไม่พบปุ่มเข้าสู่ระบบ — กรุณากดปุ่มในหน้าเกมเอง",
            )
        else:
            QMessageBox.warning(
                self,
                "ยังไม่พบหน้าเข้าสู่ระบบ",
                "ไม่พบช่องกรอกอีเมล/รหัสผ่าน หรือปุ่ม “เข้าเกม” ในหน้าปัจจุบันครับ\n"
                "ถ้าเกมยังโหลดอยู่ รอสักครู่แล้วลองใหม่",
            )

    # ------------------------------------------------------------------ automatic login from vault
    def _auto_login_tick(self) -> None:
        if self.page is None or self.view is None or self._load_failed or self._auto_login_in_flight:
            return
        account = self.context.get_account(self.account.id)
        if account is None or not account.auto_login or not self.context.has_credentials(account):
            return
        try:
            credential = self.context.vault.get(account.credential_name)
        except VaultError:
            return
        if self._auto_login_attempted:
            if time.monotonic() - self._auto_login_attempted_at < 8.0:
                return
            self._auto_login_in_flight = True
            self.page.runJavaScript(_LOGIN_PROBE_JS, self._on_auto_login_probe)
            return
        self._auto_login_in_flight = True
        self.page.runJavaScript(
            _login_script(credential.username, credential.password, allow_enter=not self._auto_login_entered),
            self._on_auto_login_result,
        )

    def _on_auto_login_probe(self, result: Any) -> None:
        self._auto_login_in_flight = False
        if self._js_state(result) == "idle":
            # The login screen has gone away: allow a future login prompt
            # (e.g. an expired session) to use the vault again.
            self._auto_login_attempted = False
            self._auto_login_attempted_at = 0.0
            self._auto_login_entered = False

    def _on_auto_login_result(self, result: Any) -> None:
        self._auto_login_in_flight = False
        state = self._js_state(result)
        if state == "entered":
            self._auto_login_entered = True
            _log.info("[%s] auto-login: clicked the Enter Game button", self.account_id)
        elif state in {"submitted", "filled-no-submit"}:
            self._auto_login_attempted = True
            self._auto_login_attempted_at = time.monotonic()
            if state == "submitted":
                _log.info("[%s] auto-login: filled email/password from vault and submitted", self.account_id)
            else:
                _log.warning("[%s] auto-login: filled credentials but could not find the login button", self.account_id)


class EmptyState(QWidget):
    def __init__(self, on_choose: Any, on_add: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("EmptyState")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark = QLabel("▦", self)
        mark.setObjectName("EmptyMark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title = QLabel("ยังไม่มีหน้าจอที่เปิดอยู่", self)
        title.setObjectName("EmptyTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub = QLabel("กดปุ่ม + ด้านบนเพื่อเลือกบัญชีที่จะแสดง หรือเพิ่มบัญชีใหม่จากแถบด้านซ้าย", self)
        sub.setObjectName("EmptySub")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setWordWrap(True)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        choose = QPushButton("＋ เปิดหน้าจอบัญชี", self)
        choose.setObjectName("PrimaryButton")
        choose.setCursor(Qt.CursorShape.PointingHandCursor)
        choose.clicked.connect(on_choose)
        add = QPushButton("เพิ่มบัญชีใหม่", self)
        add.setCursor(Qt.CursorShape.PointingHandCursor)
        add.clicked.connect(on_add)
        actions.addWidget(choose)
        actions.addWidget(add)
        layout.addWidget(mark)
        layout.addWidget(title)
        layout.addWidget(sub)
        layout.addSpacing(10)
        layout.addLayout(actions)


class UpdateToast(QFrame):
    """Small glass notification shown only when GitHub has a newer version."""

    update_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("UpdateToast")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(348)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(13, 12, 12, 12)
        layout.setSpacing(10)
        icon = QLabel("↓", self)
        icon.setObjectName("ToastIcon")
        icon.setFixedSize(31, 31)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)
        body = QVBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(4)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        title = QLabel("มีอัปเดตใหม่", self)
        title.setObjectName("ToastTitle")
        close = QToolButton(self)
        close.setObjectName("ToastClose")
        close.setText("×")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(self.hide)
        top.addWidget(title)
        top.addStretch(1)
        top.addWidget(close)
        body.addLayout(top)
        self.body_label = QLabel("", self)
        self.body_label.setObjectName("ToastBody")
        self.body_label.setWordWrap(True)
        body.addWidget(self.body_label)
        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(8)
        primary = QPushButton("อัปเดตเลย", self)
        primary.setObjectName("ToastPrimary")
        primary.setCursor(Qt.CursorShape.PointingHandCursor)
        primary.clicked.connect(self.update_clicked.emit)
        later = QPushButton("ไว้ก่อน", self)
        later.setObjectName("ToastLater")
        later.setCursor(Qt.CursorShape.PointingHandCursor)
        later.clicked.connect(self.hide)
        actions.addWidget(primary)
        actions.addWidget(later)
        actions.addStretch(1)
        body.addLayout(actions)
        foot = QLabel("ตรวจสอบอัปเดตอีกครั้งได้ที่ ตั้งค่า → อัปเดต", self)
        foot.setObjectName("ToastFoot")
        foot.setWordWrap(True)
        body.addWidget(foot)
        layout.addLayout(body, 1)

    def show_update(self, version: str) -> None:
        self.body_label.setText(f"Nightcamp Viewer v{version} พร้อมติดตั้งแล้ว — ใช้เวลาประมาณ 3 วินาที")
        self.adjustSize()
        self.show()
        self.raise_()


class MainWindow(QMainWindow):
    """Main native window; account cards replace the old tab strip."""

    def __init__(self, context: DesktopContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.context = context
        self.panes: dict[str, GamePane] = {}
        self.active_pane_id: str | None = None
        self.layout_mode = "single" if context.prefs.get("layout_mode") == "single" else "multi"
        self.restart_requested = False
        self._populating_combo = False
        self._shortcuts: list[QShortcut] = []
        self._closing = False
        self._update_runner: Any = None
        self.update_toast: UpdateToast | None = None

        self.setWindowTitle("Nightcamp Viewer")
        self.setWindowIcon(QIcon(str(PROJECT_ROOT / "src" / "nightcamp" / "desktop" / "assets" / "logo.svg")))
        self.setMinimumSize(1080, 680)
        self.resize(1500, 900)

        root = QWidget(self)
        root.setObjectName("Root")
        self.setCentralWidget(root)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        self.sidebar = Sidebar(collapsed=bool(context.prefs.get("sidebar_collapsed", False)), parent=root)
        root_layout.addWidget(self.sidebar)

        right = QWidget(root)
        self.right_panel = right
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        right_layout.addWidget(self._build_topbar(right))

        self.body = QWidget(right)
        self.body.setObjectName("Body")
        body_stack = QStackedLayout(self.body)
        body_stack.setContentsMargins(26, 4, 27, 0)
        self.splitter = QSplitter(Qt.Orientation.Horizontal, self.body)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(14)
        self.empty_state = EmptyState(self._open_add_pane_menu, self._add_account, self.body)
        body_stack.addWidget(self.splitter)
        body_stack.addWidget(self.empty_state)
        self.body_stack = body_stack
        right_layout.addWidget(self.body, 1)
        right_layout.addWidget(self._build_status_bar(right))
        root_layout.addWidget(right, 1)
        self.update_toast = UpdateToast(right)
        self.update_toast.update_clicked.connect(self._open_updates_dialog)
        self.update_toast.hide()

        self._connect_sidebar()
        self._restore_window_geometry()
        self._restore_panes()
        self._install_shortcuts()
        self._apply_layout_mode(initial=True)
        self._setup_updates()

    # ------------------------------------------------------------------ top area
    def _build_topbar(self, parent: QWidget) -> QWidget:
        area = QWidget(parent)
        area.setObjectName("TopArea")
        area.setFixedHeight(146)
        layout = QVBoxLayout(area)
        layout.setContentsMargins(26, 20, 27, 0)
        layout.setSpacing(0)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(12)
        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(0)
        eyebrow = QLabel("NIGHTCAMP VIEWER", area)
        eyebrow.setObjectName("Eyebrow")
        hero_title = QLabel("ทุกบัญชี ในจอเดียว", area)
        hero_title.setObjectName("HeroTitle")
        self.hero_sub = QLabel("", area)
        self.hero_sub.setObjectName("TopSub")
        title_box.addWidget(eyebrow)
        title_box.addSpacing(5)
        title_box.addWidget(hero_title)
        title_box.addSpacing(4)
        title_box.addWidget(self.hero_sub)
        header.addLayout(title_box)
        header.addStretch(1)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(8)
        actions.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.btn_top_updates = QToolButton(area)
        self.btn_top_updates.setObjectName("RoundButton")
        self.btn_top_updates.setIcon(QIcon(str(PROJECT_ROOT / "src" / "nightcamp" / "desktop" / "assets" / "icons" / "update.svg")))
        self.btn_top_updates.setIconSize(QSize(17, 17))
        self.btn_top_updates.setFixedSize(33, 33)
        self.btn_top_updates.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_top_updates.setToolTip("ตรวจสอบอัปเดตจาก GitHub Releases")
        self.btn_top_updates.clicked.connect(self._open_updates_dialog)
        self.top_update_dot = QLabel(self.btn_top_updates)
        self.top_update_dot.setObjectName("UpdateDot")
        self.top_update_dot.setFixedSize(8, 8)
        self.top_update_dot.setGeometry(21, 4, 8, 8)
        self.top_update_dot.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.top_update_dot.hide()
        self.top_avatar = QLabel("N", area)
        self.top_avatar.setObjectName("TopAvatar")
        self.top_avatar.setFixedSize(33, 33)
        self.top_avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        actions.addWidget(self.btn_top_updates)
        actions.addWidget(self.top_avatar)
        header.addLayout(actions)
        layout.addLayout(header)
        layout.addSpacing(10)

        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(0, 0, 0, 0)
        toolbar.setSpacing(12)
        for text, color, attr in (
            ("หน้าจอ", "#82e2b9", "stat_screens"),
            ("กำลังเล่น", "#82e2b9", "stat_playing"),
            ("รอ/โหลด", "#ffcf8a", "stat_waiting"),
        ):
            stat_widget, value_label = self._make_stat(text, color, area)
            setattr(self, attr, value_label)
            toolbar.addWidget(stat_widget)
        toolbar.addStretch(1)

        toggle = QFrame(area)
        toggle.setObjectName("LayoutToggle")
        toggle_layout = QHBoxLayout(toggle)
        toggle_layout.setContentsMargins(3, 3, 3, 3)
        toggle_layout.setSpacing(3)
        toggle.setFixedHeight(33)
        self.mode_group = QButtonGroup(area)
        self.mode_group.setExclusive(True)
        self.mode_buttons: dict[str, QPushButton] = {}
        for mode, label, tip in (
            ("multi", "หลายจอ", "แสดงทุกบัญชีที่เปิดอยู่เคียงข้างกัน"),
            ("single", "จอเดียว", "แสดงบัญชีเดียวเต็มพื้นที่; เลือกบัญชีจาก dropdown หรือ sidebar"),
        ):
            button = QPushButton(label, toggle)
            button.setObjectName("SegmentButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(tip)
            button.clicked.connect(lambda checked=False, value=mode: self.set_layout_mode(value))
            self.mode_group.addButton(button)
            toggle_layout.addWidget(button)
            self.mode_buttons[mode] = button
        self.mode_buttons[self.layout_mode].setChecked(True)
        toolbar.addWidget(toggle)
        self.single_combo = QComboBox(area)
        self.single_combo.setObjectName("SingleAccountCombo")
        self.single_combo.setMinimumWidth(170)
        self.single_combo.setFixedHeight(32)
        self.single_combo.setToolTip("เลือกบัญชีที่จะแสดงในโหมดจอเดียว")
        self.single_combo.currentIndexChanged.connect(self._on_single_combo_changed)
        self.single_combo.hide()
        toolbar.addWidget(self.single_combo)
        self.btn_more = QPushButton("⋯", area)
        self.btn_more.setObjectName("MoreMenuButton")
        self.btn_more.setFixedSize(32, 32)
        self.btn_more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_more.setToolTip("ตัวเลือกเพิ่มเติม: จัดวางหน้าจอ · โหลดทุกจอ · เพิ่มหน้าจอ · จัดการบัญชี · ตั้งค่า")
        self.btn_more.clicked.connect(self._show_top_menu)
        toolbar.addWidget(self.btn_more)
        layout.addLayout(toolbar)
        layout.addStretch(1)
        return area

    def _make_stat(self, text: str, color: str, parent: QWidget) -> tuple[QWidget, QLabel]:
        widget = QWidget(parent)
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        dot = QLabel("●", widget)
        dot.setObjectName("StatDot")
        dot.setStyleSheet(f"color:{color}; background:transparent;")
        value = QLabel("0", widget)
        value.setObjectName("StatValue")
        label = QLabel(text, widget)
        label.setObjectName("StatText")
        layout.addWidget(dot)
        layout.addWidget(value)
        layout.addWidget(label)
        return widget, value

    def _show_top_menu(self) -> None:
        menu = QMenu(self)
        equalize = menu.addAction("แบ่งเท่า ๆ กัน")
        equalize.setEnabled(self.layout_mode == "multi" and len(self.panes) >= 2)
        equalize.triggered.connect(self.equalize_panes)
        reload_all = menu.addAction("โหลดทุกจอ")
        reload_all.triggered.connect(self.reload_all)
        menu.addSeparator()
        add_pane = menu.addAction("เพิ่มหน้าจอบัญชี…")
        add_pane.triggered.connect(self._open_add_pane_menu)
        accounts = menu.addAction("จัดการบัญชี…")
        accounts.triggered.connect(self._manage_accounts)
        menu.addSeparator()
        updates = menu.addAction("ตรวจสอบอัปเดต…")
        updates.triggered.connect(self._open_updates_dialog)
        settings = menu.addAction("ตั้งค่า…")
        settings.triggered.connect(self._open_settings)
        menu.exec(self.btn_more.mapToGlobal(QPoint(0, self.btn_more.height() + 4)))

    def _build_status_bar(self, parent: QWidget) -> QWidget:
        bar = QFrame(parent)
        bar.setObjectName("StatusBar")
        bar.setFixedHeight(29)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(13, 0, 13, 0)
        layout.setSpacing(10)
        self.status_active_label = QLabel("ยังไม่ได้เปิดหน้าจอ", bar)
        self.status_active_label.setObjectName("StatusText")
        self.status_counts_label = QLabel("", bar)
        self.status_counts_label.setObjectName("StatusText")
        layout.addWidget(self.status_active_label)
        layout.addStretch(1)
        layout.addWidget(self.status_counts_label)
        return bar

    # ------------------------------------------------------------------ multi-view / single-view layout
    def set_layout_mode(self, mode: str) -> None:
        if mode not in {"multi", "single"}:
            return
        if mode == self.layout_mode and self.mode_buttons.get(mode) and self.mode_buttons[mode].isChecked():
            return
        self.layout_mode = mode
        self.context.prefs["layout_mode"] = mode
        self.context.save_prefs()
        self._apply_layout_mode()

    def _apply_layout_mode(self, *, initial: bool = False) -> None:
        if not hasattr(self, "mode_buttons"):
            return
        button = self.mode_buttons.get(self.layout_mode)
        if button is not None and not button.isChecked():
            button.setChecked(True)
        single = self.layout_mode == "single"
        if hasattr(self, "single_combo"):
            self.single_combo.setVisible(single)
        self._apply_single_visibility()
        self._refresh_single_combo()
        self._update_status_summary()
        if not single and not initial:
            QTimer.singleShot(0, self.equalize_panes)

    def _apply_single_visibility(self) -> None:
        single = self.layout_mode == "single"
        for account_id, pane in self.panes.items():
            pane.setVisible((not single) or account_id == self.active_pane_id)

    def _refresh_single_combo(self) -> None:
        if not hasattr(self, "single_combo"):
            return
        self._populating_combo = True
        try:
            self.single_combo.blockSignals(True)
            self.single_combo.clear()
            for account in self.context.accounts():
                label = account.display_name or account.id
                if not account.enabled:
                    label += " (ปิดใช้งาน)"
                self.single_combo.addItem(label, account.id)
            index = self.single_combo.findData(self.active_pane_id)
            if index >= 0:
                self.single_combo.setCurrentIndex(index)
            self.single_combo.setEnabled(bool(self.context.accounts()))
            self.single_combo.blockSignals(False)
        finally:
            self._populating_combo = False

    def _on_single_combo_changed(self, index: int) -> None:
        if self._populating_combo or self.layout_mode != "single":
            return
        account_id = self.single_combo.itemData(index)
        if not isinstance(account_id, str) or not account_id:
            return
        if account_id in self.panes:
            self._set_active(account_id, focus=True)
        else:
            self.open_pane(account_id)

    def _on_pane_state_changed(self, account_id: str, state: str) -> None:
        self._update_status_summary()

    def _update_status_summary(self) -> None:
        if not hasattr(self, "status_active_label"):
            return
        states = [pane._state for pane in self.panes.values()]
        ready = states.count("ok")
        loading = states.count("loading")
        errors = states.count("error")
        waiting = max(0, len(states) - ready)
        if self.active_pane_id and self.active_pane_id in self.panes:
            active = self.panes[self.active_pane_id]
            host = QUrl(self.context.account_url(active.account)).host() or "—"
            state_text = active.state_label.text()
            self.status_active_label.setText(f"●  {active._title()}  ·  {host}  ·  {state_text}")
        else:
            self.status_active_label.setText("ยังไม่ได้เปิดหน้าจอ")
        mode_text = "จอเดียว" if self.layout_mode == "single" else "หลายจอ"
        parts = [mode_text, f"{ready}/{len(states)} จอพร้อม"]
        if loading:
            parts.append(f"กำลังโหลด {loading}")
        if errors:
            parts.append(f"ผิดพลาด {errors}")
        self.status_counts_label.setText("  ·  ".join(parts))
        self.setWindowTitle("Nightcamp Viewer")
        if hasattr(self, "stat_screens"):
            self.stat_screens.setText(str(len(self.panes)))
            self.stat_playing.setText(str(ready))
            self.stat_waiting.setText(str(waiting))
        if hasattr(self, "hero_sub"):
            accounts = self.context.accounts()
            self.hero_sub.setText(f"{len(accounts)} บัญชี · {ready} กำลังเล่น · {waiting} รอ/โหลด")
        if hasattr(self, "top_avatar"):
            accounts = self.context.accounts()
            initial = ""
            for account in accounts:
                if account.id == self.active_pane_id:
                    initial = (account.display_name or account.id or "N").strip()[:1].upper()
                    break
            if not initial and accounts:
                initial = (accounts[0].display_name or accounts[0].id or "N").strip()[:1].upper()
            self.top_avatar.setText(initial or "N")
        self._refresh_sidebar_accounts()

    def _refresh_sidebar_accounts(self) -> None:
        if not hasattr(self, "sidebar"):
            return
        pane_states = {account_id: pane._state for account_id, pane in self.panes.items()}
        pane_numbers = {account_id: index + 1 for index, account_id in enumerate(self.panes)}
        self.sidebar.refresh_accounts(self.context.accounts(), self.active_pane_id, pane_states, pane_numbers)

    def _rebuild_tabs(self) -> None:
        self._update_empty_state()
        self._apply_layout_mode(initial=True)

    def _update_empty_state(self) -> None:
        if self.panes:
            self.body_stack.setCurrentWidget(self.splitter)
        else:
            self.body_stack.setCurrentWidget(self.empty_state)

    def _set_active(self, account_id: str | None, *, focus: bool = False) -> None:
        if account_id is not None and account_id not in self.panes:
            account_id = None
        if account_id is None and self.panes:
            account_id = next(iter(self.panes))
        self.active_pane_id = account_id
        for pane_account_id, pane in self.panes.items():
            pane.set_active(pane_account_id == account_id)
        self._apply_single_visibility()
        self._refresh_single_combo()
        self._update_status_summary()
        if focus and account_id is not None:
            self.panes[account_id].focus_view()

    def _on_pane_activated(self, account_id: str) -> None:
        if account_id in self.panes and self.active_pane_id != account_id:
            self._set_active(account_id, focus=False)

    # ------------------------------------------------------------------ panes
    def open_pane(self, account_id: str) -> None:
        if account_id in self.panes:
            self._set_active(account_id, focus=True)
            return
        account = self.context.get_account(account_id)
        if account is None:
            return
        pane = GamePane(self.context, account, self.splitter)
        pane.activated.connect(self._on_pane_activated)
        pane.state_changed.connect(self._on_pane_state_changed)
        pane.close_requested.connect(self.close_pane)
        self.panes[account_id] = pane
        self.splitter.addWidget(pane)
        self.active_pane_id = account_id
        self._rebuild_tabs()
        pane.start()
        self._save_session()

    def close_pane(self, account_id: str, *, delete_profile: bool = False) -> None:
        pane = self.panes.pop(account_id, None)
        if pane is None:
            return
        pane.hide()
        pane.setParent(None)
        pane.shutdown()
        pane.deleteLater()
        if self.active_pane_id == account_id:
            self.active_pane_id = next(iter(self.panes), None)
        self._rebuild_tabs()
        self._save_session()
        if delete_profile:
            profile_dir = self.context.profile_dir(account_id)
            QTimer.singleShot(450, lambda path=profile_dir: shutil.rmtree(path, ignore_errors=True))

    def _open_add_pane_menu(self) -> None:
        accounts = self.context.accounts()
        if not accounts:
            QMessageBox.information(
                self,
                "ยังไม่มีบัญชี",
                "เพิ่มบัญชีแรกก่อนครับ — กด “เพิ่ม” ที่แถบด้านซ้าย หรือปุ่ม “เพิ่มบัญชีใหม่”",
            )
            return
        available = [account for account in accounts if account.id not in self.panes]
        menu = QMenu(self)
        if available:
            menu.addAction("เลือกบัญชีที่จะเปิดเป็นหน้าจอใหม่").setEnabled(False)
            for account in available:
                label = f"{account.display_name or account.id}  ·  @{account.username}"
                if not account.enabled:
                    label += "  (ปิดใช้งาน)"
                action = menu.addAction(label)
                action.triggered.connect(lambda checked=False, aid=account.id: self.open_pane(aid))
        else:
            menu.addAction("ทุกบัญชีแสดงอยู่แล้ว").setEnabled(False)
        menu.addSeparator()
        menu.addAction("จัดการบัญชี…", self._manage_accounts)
        if hasattr(self, "btn_more"):
            position = self.btn_more.mapToGlobal(QPoint(0, self.btn_more.height() + 6))
        else:
            position = self.mapToGlobal(QPoint(self.width() // 2, 180))
        menu.exec(position)

    def equalize_panes(self) -> None:
        if self.layout_mode == "single":
            return
        count = len(self.panes)
        if count == 0:
            return
        width = max(self.splitter.width(), 100)
        self.splitter.setSizes([max(100, width // count)] * count)

    def reload_all(self) -> None:
        for pane in self.panes.values():
            pane.reload()

    def _reload_active(self) -> None:
        if self.active_pane_id and self.active_pane_id in self.panes:
            self.panes[self.active_pane_id].reload()

    def _select_pane_at(self, index: int) -> None:
        if 0 <= index < len(self.panes):
            self._set_active(list(self.panes.keys())[index], focus=True)

    # ------------------------------------------------------------------ sidebar actions
    def _connect_sidebar(self) -> None:
        self.sidebar.toggle_requested.connect(self._toggle_sidebar)
        self.sidebar.account_clicked.connect(self._open_or_focus_account)
        self.sidebar.close_account_requested.connect(self.close_pane)
        self.sidebar.edit_account_requested.connect(self._edit_account)
        self.sidebar.add_requested.connect(self._add_account)
        self.sidebar.settings_requested.connect(self._open_settings)

    def _toggle_sidebar(self) -> None:
        collapsed = not self.sidebar.collapsed
        self.context.prefs["sidebar_collapsed"] = collapsed
        self.context.save_prefs()
        self.sidebar.set_collapsed(collapsed, animate=True)
        QTimer.singleShot(280, self._position_update_toast)

    def _open_or_focus_account(self, account_id: str) -> None:
        if self.context.get_account(account_id) is None:
            return
        if account_id in self.panes:
            self._set_active(account_id, focus=True)
        else:
            self.open_pane(account_id)

    def _edit_account(self, account_id: str) -> None:
        from .dialogs import AccountEditDialog

        if self.context.get_account(account_id) is None:
            return
        dialog = AccountEditDialog(self.context, account_id, self)
        if dialog.exec():
            self.refresh_after_accounts_changed()

    def _focus_active(self) -> None:
        if self.active_pane_id and self.active_pane_id in self.panes:
            self.panes[self.active_pane_id].focus_view()

    def _manage_accounts(self) -> None:
        from .dialogs import AccountManagerDialog

        dialog = AccountManagerDialog(self.context, self)
        dialog.exec()
        self.refresh_after_accounts_changed()
        if dialog.open_account_id and dialog.open_account_id in {a.id for a in self.context.accounts()}:
            self.open_pane(dialog.open_account_id)

    def _add_account(self) -> None:
        from .dialogs import AccountEditDialog

        dialog = AccountEditDialog(self.context, None, self)
        if dialog.exec():
            account_id = dialog.account_id
            self.refresh_after_accounts_changed()
            if account_id and account_id not in self.panes:
                self.open_pane(account_id)

    def _open_settings(self) -> None:
        from .dialogs import SettingsDialog

        dialog = SettingsDialog(self.context, self)
        dialog.exec()
        if self.update_toast is not None:
            self.update_toast.hide()
        QTimer.singleShot(500, self._auto_check_updates)

    # ------------------------------------------------------------------ GitHub Releases updates
    def _setup_updates(self) -> None:
        from .updates import UpdateRunner

        self._update_runner = UpdateRunner(self.context, self)
        self._update_runner.result.connect(self._on_auto_update_result)
        QTimer.singleShot(2500, self._auto_check_updates)

    def _auto_check_updates(self) -> None:
        if self._update_runner is None or self._update_runner.busy:
            return
        if not self.context.github_repo() or not self.context.auto_update_check():
            return
        self._update_runner.start("check")

    def _on_auto_update_result(self, result: dict) -> None:
        if not result.get("ok") or result.get("mode") != "check":
            _log.debug("auto update check failed: %s", str(result.get("error") or "")[:200])
            return
        status = result.get("status") or {}
        if status.get("available") and status.get("latest_version"):
            self._set_update_available(True, str(status.get("latest_version")))
        else:
            self._set_update_available(False)

    def _set_update_available(self, available: bool, version_text: str = "") -> None:
        if hasattr(self, "top_update_dot"):
            self.top_update_dot.setVisible(available)
        if available:
            text = f"มีอัปเดต v{version_text} — คลิกเพื่อดูรายละเอียด" if version_text else "มีอัปเดตใหม่"
            self.btn_top_updates.setToolTip(text)
            if self.update_toast is not None and version_text:
                self.update_toast.show_update(version_text)
                self._position_update_toast()
        else:
            self.btn_top_updates.setToolTip("ตรวจสอบอัปเดตจาก GitHub Releases")
            if self.update_toast is not None:
                self.update_toast.hide()

    def _position_update_toast(self) -> None:
        if self.update_toast is None or not self.update_toast.isVisible():
            return
        self.update_toast.adjustSize()
        x = max(12, self.right_panel.width() - self.update_toast.width() - 27)
        self.update_toast.move(x, 88)
        self.update_toast.raise_()

    def _open_updates_dialog(self) -> None:
        from .updates import UpdateDialog

        dialog = UpdateDialog(self.context, self)
        dialog.exec()

    def refresh_after_accounts_changed(self) -> None:
        """Sync open panes with the account store after add/edit/delete."""

        for account_id in list(self.panes.keys()):
            account = self.context.get_account(account_id)
            if account is None:
                self.close_pane(account_id, delete_profile=True)
            else:
                self.panes[account_id].update_account(account)
        self._rebuild_tabs()

    # ------------------------------------------------------------------ session / geometry
    def _restore_window_geometry(self) -> None:
        raw = self.context.prefs.get("window_geometry")
        restored = False
        if isinstance(raw, str) and raw:
            try:
                restored = self.restoreGeometry(QByteArray.fromBase64(raw.encode("ascii")))
            except Exception:
                restored = False
        if not restored:
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                available = screen.availableGeometry()
                width = min(1500, max(1080, available.width() - 80))
                height = min(920, max(680, available.height() - 80))
                self.resize(width, height)
                frame = self.frameGeometry()
                frame.moveCenter(available.center())
                self.move(frame.topLeft())

    def _restore_panes(self) -> None:
        accounts = self.context.accounts()
        valid = {account.id for account in accounts}
        raw = self.context.prefs.get("open_panes")
        restore: list[str] = []
        if raw is None:
            restore = [account.id for account in accounts if account.enabled][:2]
        elif isinstance(raw, list):
            seen: set[str] = set()
            for value in raw:
                if isinstance(value, str) and value in valid and value not in seen:
                    restore.append(value)
                    seen.add(value)
                if len(restore) >= MAX_RESTORE_PANES:
                    break
        for account_id in restore:
            self.open_pane(account_id)
        if self.panes:
            self._set_active(next(iter(self.panes)), focus=False)
            QTimer.singleShot(80, self.equalize_panes)
        self._rebuild_tabs()

    def _save_session(self) -> None:
        self.context.prefs["open_panes"] = list(self.panes.keys())
        self.context.prefs["game_url"] = self.context.default_game_url()
        self.context.prefs["layout_mode"] = self.layout_mode
        self.context.prefs["sidebar_collapsed"] = self.sidebar.collapsed
        self.context.save_prefs()

    def _install_shortcuts(self) -> None:
        for number in range(1, 10):
            shortcut = QShortcut(QKeySequence(f"Alt+{number}"), self)
            shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
            shortcut.activated.connect(lambda n=number: self._select_pane_at(n - 1))
            self._shortcuts.append(shortcut)
        reload_shortcut = QShortcut(QKeySequence("F5"), self)
        reload_shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        reload_shortcut.activated.connect(self._reload_active)
        self._shortcuts.append(reload_shortcut)
        sidebar_shortcut = QShortcut(QKeySequence("Ctrl+B"), self)
        sidebar_shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        sidebar_shortcut.activated.connect(self._toggle_sidebar)
        self._shortcuts.append(sidebar_shortcut)

    def _save_geometry(self) -> None:
        try:
            data = bytes(self.saveGeometry().toBase64()).decode("ascii")
            self.context.prefs["window_geometry"] = data
        except Exception:
            pass

    def resizeEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        self._position_update_toast()

    def closeEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        if self._closing:
            super().closeEvent(event)
            return
        self._closing = True
        self._save_geometry()
        self._save_session()
        for pane in list(self.panes.values()):
            try:
                pane.shutdown()
            except Exception:
                pass
        super().closeEvent(event)

    def focus_active_pane(self) -> None:
        self._focus_active()


__all__ = ["AccountCard", "GamePane", "MainWindow", "Sidebar", "UpdateToast", "logo_pixmap"]
