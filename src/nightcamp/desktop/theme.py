"""Midnight navy / indigo theme for the native Nightcamp Viewer window."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication

COLORS = {
    "bg": "#050914",
    "panel": "#0a1324",
    "panel2": "#101d36",
    "panel3": "#070f1e",
    "border": "#172642",
    "border2": "#29416b",
    "text": "#eff4ff",
    "soft": "#c4d4ef",
    "muted": "#8da5ce",
    "faint": "#5e7398",
    "primary": "#6b9cff",
    "primary2": "#8a7dff",
    "primary_hover": "#8bb5ff",
    "on_primary": "#061127",
    "success": "#4fe0b0",
    "warning": "#ffc36b",
    "danger": "#ff7b8f",
    "info": "#63c8ff",
}

# Primary colors are reproducible from COLORS for callers that want them in code.
PRIMARY = COLORS["primary"]
SUCCESS = COLORS["success"]
WARNING = COLORS["warning"]
DANGER = COLORS["danger"]
MUTED = COLORS["muted"]

_QSS = r"""
* {
    color: %(text)s;
    font-family: "Segoe UI Variable Text", "Segoe UI", "Leelawadee UI", "Tahoma";
    font-size: 10pt;
}
QMainWindow, QDialog { background: %(bg)s; }
QWidget#Root {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #080f20, stop:0.45 #050a16, stop:1 #0a1225);
}
QToolTip {
    background: #11203a;
    color: #e8f0ff;
    border: 1px solid #4165a3;
    padding: 5px 7px;
    font-size: 9pt;
}

/* ================= Left rail ================= */
QFrame#Sidebar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #070d1d, stop:1 #040812);
    border-right: 1px solid #14223f;
}
QLabel#LogoLabel { background: transparent; padding: 2px; }
QLabel#LogoWord {
    color: #7188b5;
    font-size: 7pt;
    font-weight: 700;
    letter-spacing: 1px;
    background: transparent;
}
QLabel#SidebarVersion { color: #4f648c; font-size: 8pt; }
QFrame#NavButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 12px;
}
QFrame#NavButton:hover { background: #0e1b32; border-color: #1c3158; }
QFrame#NavButton[selected="true"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1b346b, stop:1 #101e3d);
    border: 1px solid #4269b3;
}
QFrame#NavButton QLabel#NavIcon {
    color: #7189b1;
    font-size: 16pt;
    background: transparent;
}
QFrame#NavButton QLabel#NavText {
    color: #7189b1;
    font-size: 8pt;
    background: transparent;
}
QFrame#NavButton[selected="true"] QLabel#NavIcon,
QFrame#NavButton[selected="true"] QLabel#NavText,
QFrame#NavButton[notified="true"] QLabel#NavIcon,
QFrame#NavButton[notified="true"] QLabel#NavText { color: #d9e8ff; }
QFrame#NavButton[notified="true"] QLabel#NavIcon { color: #8ab7ff; }

/* ================= Top bar / tabs ================= */
QFrame#TopBar { background: #070e1d; border-bottom: 1px solid #142441; }
QScrollArea#TabScroll { background: transparent; border: 0; }
QScrollArea#TabScroll > QWidget > QWidget { background: transparent; }
QFrame#PaneTab {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 11px;
}
QFrame#PaneTab:hover { background: #0e1b32; border-color: #1a2f55; }
QFrame#PaneTab[selected="true"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #162d5b, stop:1 #101d3c);
    border: 1px solid #3a61ab;
}
QFrame#PaneTab QLabel#TabBadge {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #8ab8ff, stop:1 #7e7fff);
    color: %(on_primary)s;
    border-radius: 9px;
    font-size: 8pt;
    font-weight: 800;
    padding: 1px 7px;
}
QFrame#PaneTab QLabel#TabName {
    color: #afc3e4;
    font-size: 10pt;
    font-weight: 600;
}
QFrame#PaneTab[selected="true"] QLabel#TabName { color: #f4f8ff; }
QToolButton#TabClose {
    background: transparent;
    border: 0;
    color: #6d84ad;
    font-size: 13pt;
    padding: 0 3px;
}
QToolButton#TabClose:hover { color: #ff9baa; }
QPushButton#AddPaneButton {
    background: transparent;
    border: 1px dashed #36558f;
    border-radius: 10px;
    color: #92b9ff;
    font-size: 16pt;
    font-weight: 400;
    padding: 2px 11px;
}
QPushButton#AddPaneButton:hover { background: #13254a; border-color: #78a6ff; }
QPushButton#AddPaneButton:disabled { color: #40577f; border-color: #1b2d4b; }
QFrame#LayoutToggle {
    background: #060e1c;
    border: 1px solid #1d3156;
    border-radius: 10px;
}
QPushButton#SegmentButton {
    background: transparent;
    border: 0;
    border-radius: 8px;
    padding: 5px 12px;
    color: #8198be;
    font-size: 9pt;
}
QPushButton#SegmentButton:hover { color: #e8f1ff; background: #10203a; }
QPushButton#SegmentButton:checked {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2f55a3, stop:1 #3e3d9a);
    color: #f5f8ff;
    font-weight: 600;
}
QComboBox#SingleAccountCombo {
    background: #09162d;
    border: 1px solid #29436f;
    border-radius: 9px;
    padding: 5px 26px 5px 11px;
    color: #dce9ff;
    font-size: 9.5pt;
}
QComboBox#SingleAccountCombo:hover { border-color: #4f76bd; }
QPushButton#MoreMenuButton {
    background: #0a162e;
    border: 1px solid #223b66;
    border-radius: 9px;
    color: #9ab5e0;
    font-size: 15pt;
    padding: 2px 12px;
}
QPushButton#MoreMenuButton:hover { background: #13264a; border-color: #5884d2; color: #fff; }
QLabel#PaneCountLabel { color: #6d86b0; font-size: 9pt; }

/* ================= Status bar ================= */
QFrame#StatusBar { background: #050b17; border-top: 1px solid #13213e; }
QFrame#StatusBar QLabel#StatusText {
    color: #748bb4;
    font-size: 8.5pt;
    background: transparent;
}

/* ================= Game panes ================= */
QFrame#GamePane { background: #030710; border: 1px solid #15243f; }
QFrame#PaneBar {
    background: #081123;
    border: 0;
    border-bottom: 1px solid #142341;
}
QLabel#PaneDot { font-size: 9pt; background: transparent; }
QLabel#PaneTitle {
    color: #e8effd;
    font-size: 9.5pt;
    font-weight: 650;
    background: transparent;
}
QLabel#PaneUser { color: #748eb5; font-size: 9pt; background: transparent; }
QLabel#PaneState { color: #7e98c1; font-size: 8.5pt; background: transparent; }
QToolButton#PaneButton {
    background: transparent;
    border: 0;
    border-radius: 6px;
    color: #89a8d8;
    font-size: 11pt;
    padding: 2px 7px;
}
QToolButton#PaneButton:hover { color: #c3dbff; background: #162b51; }
QToolButton#PaneButton:disabled { color: #415576; }
QWidget#WebHost { background: #030710; }
QWidget#LoadingOverlay, QWidget#ErrorOverlay {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #0b1934, stop:0.55 #081227, stop:1 #040a18);
}
QLabel#OverlayMark { background: transparent; }
QLabel#OverlayTitle { color: #eaf1ff; font-size: 15pt; font-weight: 600; background: transparent; }
QLabel#OverlaySub { color: #829bc3; font-size: 9.5pt; background: transparent; }
QProgressBar#LoadProgress {
    background: #0d1c36;
    border: 1px solid #2a4678;
    border-radius: 4px;
    max-height: 7px;
    min-height: 7px;
}
QProgressBar#LoadProgress::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #67a0ff, stop:1 #8d7fff);
    border-radius: 3px;
}

/* ================= Empty state ================= */
QWidget#EmptyState {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0a162c, stop:1 #040915);
}
QLabel#EmptyMark { color: #2b4a7e; font-size: 44pt; background: transparent; }
QLabel#EmptyTitle { color: #e4edff; font-size: 17pt; font-weight: 600; background: transparent; }
QLabel#EmptySub { color: #86a0ca; font-size: 10pt; background: transparent; }

/* ================= Generic controls ================= */
QPushButton {
    background: #101d36;
    border: 1px solid #253c63;
    border-radius: 9px;
    padding: 7px 14px;
    color: #d6e3fa;
    font-size: 9.5pt;
}
QPushButton:hover { border-color: #5580ca; color: #ffffff; background: #142646; }
QPushButton:pressed { background: #0b1930; }
QPushButton:disabled { color: #50658a; border-color: #1b2d4c; background: #0b152a; }
QPushButton#PrimaryButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6497ff, stop:1 #8a7bff);
    border: 1px solid #8da8ff;
    color: %(on_primary)s;
    font-weight: 700;
}
QPushButton#PrimaryButton:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7dacff, stop:1 #9f92ff); color: #040b19; }
QPushButton#PrimaryButton:pressed { background: #5686e8; }
QPushButton#PrimaryButton:disabled { background: #223458; border-color: #2b4269; color: #758db4; }
QPushButton#DangerButton {
    background: transparent;
    border: 1px solid #67425a;
    color: #ffa5b5;
}
QPushButton#DangerButton:hover { background: #321a2a; border-color: #bd6a88; color: #ffd1da; }
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit {
    background: #071224;
    border: 1px solid #253d65;
    border-radius: 9px;
    padding: 8px 10px;
    color: #eaf2ff;
    selection-background-color: #314e8a;
    font-size: 10pt;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {
    border-color: #6b9cff;
    background: #091830;
}
QLineEdit:disabled { color: #5f769d; background: #081122; }
QComboBox::drop-down { border: 0; width: 26px; }
QComboBox QAbstractItemView {
    background: #0d1b34;
    border: 1px solid #2a4574;
    color: #e6efff;
    selection-background-color: #223a68;
    outline: 0;
}
QCheckBox { spacing: 8px; color: #bccfee; }
QCheckBox::indicator { width: 15px; height: 15px; }
QCheckBox::indicator:unchecked { border: 1px solid #38578c; border-radius: 4px; background: #08142a; }
QCheckBox::indicator:checked { border: 1px solid #7c9dff; border-radius: 4px; background: #648fff; }
QLabel#DialogTitle { font-size: 18pt; font-weight: 650; color: #f1f6ff; background: transparent; }
QLabel#DialogSubtitle { color: #8ba5cf; font-size: 9.5pt; background: transparent; }
QLabel#FieldLabel { color: #a9c0e6; font-size: 9.5pt; background: transparent; }
QLabel#HintLabel { color: #7896c2; font-size: 8.5pt; background: transparent; }
QLabel#SectionLabel { color: #89b5ff; font-size: 8pt; font-weight: 700; background: transparent; }
QFrame#DialogCard {
    background: #0a152a;
    border: 1px solid #1c3154;
    border-radius: 14px;
}
QDialog#AccountManagerDialog {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #071022, stop:1 #050a16);
}

/* ================= Account table ================= */
QTableWidget {
    background: #060f20;
    alternate-background-color: #08142a;
    border: 1px solid #1a2f52;
    border-radius: 10px;
    gridline-color: transparent;
    color: #cfdff8;
    selection-background-color: #1b355f;
    selection-color: #ffffff;
    outline: 0;
}
QTableWidget::item { padding: 7px 9px; border-bottom: 1px solid #0f1e37; }
QTableWidget::item:selected { background: #1b355e; color: #ffffff; }
QHeaderView::section {
    background: #08152b;
    color: #809cc8;
    border: 0;
    border-bottom: 1px solid #1b3153;
    padding: 8px 9px;
    font-size: 8.5pt;
    font-weight: 600;
}
QTableCornerButton::section { background: #08152b; border: 0; }

/* ================= Scrollbars / menus / message boxes ================= */
QScrollBar:vertical { background: transparent; width: 10px; margin: 1px; }
QScrollBar::handle:vertical { background: #2a446f; min-height: 28px; border-radius: 4px; margin: 1px; }
QScrollBar::handle:vertical:hover { background: #42649b; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 1px; }
QScrollBar::handle:horizontal { background: #2a446f; min-width: 28px; border-radius: 4px; margin: 1px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QMenu {
    background: #0c1a31;
    border: 1px solid #2a4574;
    padding: 6px;
    border-radius: 9px;
}
QMenu::item { padding: 8px 26px 8px 14px; border-radius: 6px; color: #d6e4fa; }
QMenu::item:selected { background: #1c3661; color: #ffffff; }
QMenu::item:disabled { color: #536b91; }
QMenu::separator { height: 1px; background: #1f365c; margin: 5px 8px; }
QMessageBox { background: #0a162a; }
QMessageBox QLabel { color: #dfeaff; }
QMessageBox QPushButton { min-width: 82px; }
QSplitter::handle { background: #040914; width: 7px; }
"""


def stylesheet() -> str:
    return _QSS % COLORS


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI Variable Text", 10))
    app.setStyleSheet(stylesheet())


def qcolor(name: str) -> QColor:
    return QColor(COLORS.get(name, name))


__all__ = ["COLORS", "DANGER", "MUTED", "PRIMARY", "SUCCESS", "WARNING", "apply_theme", "qcolor", "stylesheet"]
