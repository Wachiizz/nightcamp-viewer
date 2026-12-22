"""Frost Dual-Rail: labelled icon rail + collapsible screens panel."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    Qt,
    Signal,
)
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..core.config import PROJECT_ROOT, AccountConfig


def _set_prop(widget: QWidget, name: str, value: str) -> None:
    widget.setProperty(name, value)
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def _state(state: str | None) -> tuple[str, str]:
    if state == "ok":
        return "ออนไลน์", "#82e2b9"
    if state == "loading":
        return "กำลังโหลด…", "#aebfe8"
    if state == "error":
        return "โหลดไม่สำเร็จ", "#ff8b9e"
    return "รอเชื่อมต่อ…", "#ffcf8a"


class RailButton(QFrame):
    clicked = Signal()

    def __init__(self, icon_text: str, label_text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("RailButton")
        self.setProperty("active", "false")
        self.setFixedSize(54, 54)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 5, 0, 3)
        layout.setSpacing(1)
        icon = QLabel(icon_text, self)
        icon.setObjectName("RailIcon")
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        text = QLabel(label_text, self)
        text.setObjectName("RailLabel")
        text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for widget in (icon, text):
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(icon)
        layout.addWidget(text)
        self.setToolTip(label_text)

    def set_active(self, active: bool) -> None:
        _set_prop(self, "active", "true" if active else "false")

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class ScreenRow(QFrame):
    clicked = Signal(str)
    close_requested = Signal(str)
    edit_requested = Signal(str)

    def __init__(self, account_id: str, title: str, number: int, state: str, active: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.account_id = account_id
        self.setObjectName("ScreenRow")
        self.setProperty("selected", "true" if active else "false")
        self.setFixedHeight(54)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(9, 7, 7, 7)
        layout.setSpacing(10)
        number_label = QLabel(str(number), self)
        number_label.setObjectName("ScreenNumber")
        number_label.setProperty("tone", "mint" if number % 2 == 0 else "cool")
        number_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        number_label.setFixedSize(24, 24)
        text_wrap = QWidget(self)
        text_layout = QVBoxLayout(text_wrap)
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(2)
        name = QLabel(title, text_wrap)
        name.setObjectName("ScreenName")
        status_row = QWidget(text_wrap)
        status_layout = QHBoxLayout(status_row)
        status_layout.setContentsMargins(0, 0, 0, 0)
        status_layout.setSpacing(5)
        status_text, color = _state(state)
        dot = QLabel("●", status_row)
        dot.setStyleSheet(f"color:{color}; font-size:6pt; background:transparent;")
        status = QLabel(status_text, status_row)
        status.setObjectName("ScreenStatus")
        status_layout.addWidget(dot)
        status_layout.addWidget(status)
        status_layout.addStretch(1)
        text_layout.addWidget(name)
        text_layout.addWidget(status_row)
        more = QToolButton(self)
        more.setObjectName("ScreenMore")
        more.setText("⋯")
        more.setFixedSize(24, 24)
        more.setCursor(Qt.CursorShape.PointingHandCursor)
        more.setToolTip("ตัวเลือกหน้าจอ")
        more.clicked.connect(self._show_menu)
        for widget in (number_label, text_wrap, name, status_row, dot, status):
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(number_label)
        layout.addWidget(text_wrap, 1)
        layout.addWidget(more)

    def _show_menu(self) -> None:
        menu = QMenu(self)
        close_action = menu.addAction("ปิดหน้าจอนี้ (ไม่ลบบัญชี)")
        close_action.triggered.connect(lambda: self.close_requested.emit(self.account_id))
        edit_action = menu.addAction("แก้ไขบัญชี…")
        edit_action.triggered.connect(lambda: self.edit_requested.emit(self.account_id))
        more = self.findChild(QToolButton, "ScreenMore")
        if more is not None:
            menu.exec(more.mapToGlobal(QPoint(0, more.height() + 2)))

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.account_id)
            event.accept()
            return
        super().mousePressEvent(event)


class Sidebar(QFrame):
    WIDTH_RAIL = 64
    WIDTH_PANEL = 238
    WIDTH_EXPANDED = WIDTH_RAIL + WIDTH_PANEL
    WIDTH_COLLAPSED = WIDTH_RAIL

    toggle_requested = Signal()
    account_clicked = Signal(str)
    close_account_requested = Signal(str)
    edit_account_requested = Signal(str)
    add_pane_requested = Signal()
    reload_all_requested = Signal()
    settings_requested = Signal()
    menu_requested = Signal()
    manage_accounts_requested = Signal()
    layout_mode_requested = Signal(str)

    def __init__(self, collapsed: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self._collapsed = bool(collapsed)
        self._layout_mode = "multi"
        self._signature: tuple[Any, ...] | None = None
        self._screen_signature: tuple[Any, ...] | None = None
        self._width_anim: QParallelAnimationGroup | None = None
        self.screen_rows: dict[str, ScreenRow] = {}
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.rail = QFrame(self)
        self.rail.setObjectName("Rail")
        self.rail.setFixedWidth(self.WIDTH_RAIL)
        rail_layout = QVBoxLayout(self.rail)
        rail_layout.setContentsMargins(0, 16, 0, 14)
        rail_layout.setSpacing(0)
        rail_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.rail_logo = QLabel(self.rail)
        self.rail_logo.setObjectName("RailLogo")
        self.rail_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rail_logo.setFixedSize(38, 38)
        pixmap = QPixmap(str(PROJECT_ROOT / "src" / "nightcamp" / "desktop" / "assets" / "logo.svg"))
        if pixmap.isNull():
            self.rail_logo.setText("N")
        else:
            self.rail_logo.setPixmap(pixmap.scaled(38, 38, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        rail_layout.addWidget(self.rail_logo, 0, Qt.AlignmentFlag.AlignHCenter)
        rail_layout.addSpacing(26)
        self.rail_multi = RailButton("▦", "หลายจอ", self.rail)
        self.rail_single = RailButton("▣", "จอเดียว", self.rail)
        self.rail_multi.clicked.connect(lambda: self.layout_mode_requested.emit("multi"))
        self.rail_single.clicked.connect(lambda: self.layout_mode_requested.emit("single"))
        rail_layout.addWidget(self.rail_multi, 0, Qt.AlignmentFlag.AlignHCenter)
        rail_layout.addSpacing(8)
        rail_layout.addWidget(self.rail_single, 0, Qt.AlignmentFlag.AlignHCenter)
        rail_layout.addStretch(1)
        self.rail_panel = RailButton("◧", "แถบ", self.rail)
        self.rail_settings = RailButton("⚙", "ตั้งค่า", self.rail)
        self.rail_menu = RailButton("☰", "เมนู", self.rail)
        self.rail_panel.clicked.connect(self.toggle_requested.emit)
        self.rail_settings.clicked.connect(self.settings_requested.emit)
        self.rail_menu.clicked.connect(self.menu_requested.emit)
        rail_layout.addWidget(self.rail_panel, 0, Qt.AlignmentFlag.AlignHCenter)
        rail_layout.addSpacing(3)
        rail_layout.addWidget(self.rail_settings, 0, Qt.AlignmentFlag.AlignHCenter)
        rail_layout.addSpacing(3)
        rail_layout.addWidget(self.rail_menu, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addWidget(self.rail)

        self.panel = QFrame(self)
        self.panel.setObjectName("SidePanel")
        self.panel.setFixedWidth(self.WIDTH_PANEL)
        panel_layout = QVBoxLayout(self.panel)
        panel_layout.setContentsMargins(14, 17, 14, 14)
        panel_layout.setSpacing(0)
        header = QWidget(self.panel)
        header.setFixedHeight(34)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(5, 0, 5, 0)
        header_layout.setSpacing(6)
        title = QLabel("จอ", header)
        title.setObjectName("PanelTitle")
        self.panel_meta = QLabel("ยังไม่เปิดจอ", header)
        self.panel_meta.setObjectName("PanelMeta")
        header_layout.addWidget(title)
        header_layout.addStretch(1)
        header_layout.addWidget(self.panel_meta)
        panel_layout.addWidget(header)
        panel_layout.addSpacing(13)
        self.screens_widget = QWidget(self.panel)
        self.screens_layout = QVBoxLayout(self.screens_widget)
        self.screens_layout.setContentsMargins(0, 0, 0, 0)
        self.screens_layout.setSpacing(6)
        panel_layout.addWidget(self.screens_widget)
        panel_layout.addStretch(1)
        quick_row = QHBoxLayout()
        quick_row.setContentsMargins(0, 0, 0, 0)
        quick_row.setSpacing(6)
        btn_add_screen = QPushButton("＋ เพิ่มจอ", self.panel)
        btn_add_screen.setObjectName("QuickButton")
        btn_add_screen.setProperty("primary", "true")
        btn_add_screen.setFixedHeight(33)
        btn_add_screen.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_add_screen.clicked.connect(self.add_pane_requested.emit)
        btn_reload_all = QPushButton("⟳ รีเฟรชทั้งหมด", self.panel)
        btn_reload_all.setObjectName("QuickButton")
        btn_reload_all.setFixedHeight(33)
        btn_reload_all.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_reload_all.clicked.connect(self.reload_all_requested.emit)
        quick_row.addWidget(btn_add_screen)
        quick_row.addWidget(btn_reload_all)
        panel_layout.addLayout(quick_row)
        panel_layout.addSpacing(10)
        self.btn_manage = QPushButton("จัดการบัญชี…", self.panel)
        self.btn_manage.setObjectName("PanelLinkButton")
        self.btn_manage.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_manage.clicked.connect(self.manage_accounts_requested.emit)
        panel_layout.addWidget(self.btn_manage)
        version = QLabel(f"Nightcamp Viewer · v{__version__}", self.panel)
        version.setObjectName("PanelVersion")
        version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        panel_layout.addWidget(version)
        outer.addWidget(self.panel)
        self.set_layout_mode_ui(self._layout_mode)
        self.set_collapsed(self._collapsed, animate=False)

    @property
    def collapsed(self) -> bool:
        return self._collapsed

    def set_layout_mode_ui(self, mode: str) -> None:
        self._layout_mode = mode if mode in {"multi", "single"} else "multi"
        self.rail_multi.set_active(self._layout_mode == "multi")
        self.rail_single.set_active(self._layout_mode == "single")

    def set_collapsed(self, collapsed: bool, *, animate: bool = False) -> None:
        self._collapsed = bool(collapsed)
        self.panel.setVisible(not self._collapsed)
        self.rail_panel.set_active(not self._collapsed)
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

    def refresh_accounts(self, accounts: list[AccountConfig], active_id: str | None, pane_states: dict[str, str], pane_numbers: dict[str, int]) -> None:
        by_id = {account.id: account for account in accounts}
        items = []
        for account_id, number in pane_numbers.items():
            account = by_id.get(account_id)
            if account is None:
                continue
            items.append((account_id, account.display_name or account.id, number, pane_states.get(account_id, "idle"), account_id == active_id))
        signature = tuple(items)
        if signature != self._screen_signature:
            while self.screens_layout.count():
                item = self.screens_layout.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.setParent(None)
                    widget.deleteLater()
            self.screen_rows.clear()
            if not items:
                placeholder = QLabel("ยังไม่เปิดจอ", self.screens_widget)
                placeholder.setObjectName("SidebarEmpty")
                self.screens_layout.addWidget(placeholder)
            else:
                for account_id, title, number, state, active in items:
                    row = ScreenRow(account_id, title, number, state, active, self.screens_widget)
                    row.clicked.connect(self.account_clicked.emit)
                    row.close_requested.connect(self.close_account_requested.emit)
                    row.edit_requested.connect(self.edit_account_requested.emit)
                    self.screens_layout.addWidget(row)
                    self.screen_rows[account_id] = row
            self._screen_signature = signature
        ready = sum(1 for state in pane_states.values() if state == "ok")
        self.panel_meta.setText(f"{ready}/{len(pane_states)} ออนไลน์" if pane_states else "ยังไม่เปิดจอ")
