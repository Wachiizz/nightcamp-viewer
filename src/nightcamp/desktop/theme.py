"""Dark amber theme for the native Nightcamp Viewer window."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication

COLORS = {
    "bg": "#0a1114",
    "panel": "#0e181c",
    "panel2": "#132328",
    "panel3": "#0a1518",
    "border": "#1f3437",
    "border2": "#2d474a",
    "text": "#edf5f0",
    "soft": "#c4d4cf",
    "muted": "#8ea7a1",
    "faint": "#5f7873",
    "amber": "#ffb057",
    "amber_hover": "#ffc277",
    "amber_ink": "#2a1808",
    "green": "#6ad4a7",
    "red": "#ff7e76",
    "blue": "#76b9ff",
}

_QSS = """
* {
    color: %(text)s;
    font-family: "Segoe UI", "Leelawadee UI", "Tahoma";
    font-size: 10pt;
}
QMainWindow, QDialog {
    background: %(bg)s;
}
QWidget#Root { background: %(bg)s; }
QToolTip {
    background: %(panel2)s;
    color: #f0e0c5;
    border: 1px solid #45605c;
    padding: 5px 7px;
}

/* ---------------- Left rail ---------------- */
QFrame#Sidebar {
    background: #080f12;
    border-right: 1px solid #17282b;
}
QLabel#LogoLabel {
    background: transparent;
    padding: 3px;
}
QLabel#SidebarVersion {
    color: #48625e;
    font-size: 8pt;
}
QFrame#NavButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 10px;
}
QFrame#NavButton:hover { background: #122227; }
QFrame#NavButton[selected="true"] {
    background: #251d12;
    border-color: #4b381f;
}
QFrame#NavButton QLabel#NavIcon {
    color: #6f8782;
    font-size: 16pt;
    background: transparent;
}
QFrame#NavButton QLabel#NavText {
    color: #6f8782;
    font-size: 8pt;
    background: transparent;
}
QFrame#NavButton[selected="true"] QLabel#NavIcon,
QFrame#NavButton[selected="true"] QLabel#NavText { color: %(amber)s; }
QFrame#NavButton[notified="true"] QLabel#NavIcon,
QFrame#NavButton[notified="true"] QLabel#NavText { color: %(amber)s; }

/* ---------------- Top bar and tabs ---------------- */
QFrame#TopBar {
    background: #0b1519;
    border-bottom: 1px solid #172a2d;
}
QScrollArea#TabScroll {
    background: transparent;
    border: 0;
}
QScrollArea#TabScroll > QWidget > QWidget { background: transparent; }
QFrame#PaneTab {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 9px;
}
QFrame#PaneTab:hover { background: #122226; }
QFrame#PaneTab[selected="true"] {
    background: #182b2a;
    border-color: #2b4845;
}
QFrame#PaneTab QLabel#TabBadge {
    background: %(amber)s;
    color: %(amber_ink)s;
    border-radius: 9px;
    font-size: 8pt;
    font-weight: 700;
    padding: 1px 7px;
}
QFrame#PaneTab QLabel#TabName {
    color: #b8cbc5;
    font-size: 10pt;
    font-weight: 600;
}
QFrame#PaneTab[selected="true"] QLabel#TabName { color: #fff3e3; }
QToolButton#TabClose {
    background: transparent;
    border: 0;
    color: #6c8480;
    font-size: 13pt;
    padding: 0 3px;
}
QToolButton#TabClose:hover { color: #ff9c94; }
QPushButton#AddPaneButton {
    background: transparent;
    border: 1px dashed #38524f;
    border-radius: 9px;
    color: %(amber)s;
    font-size: 16pt;
    font-weight: 500;
    padding: 2px 11px;
}
QPushButton#AddPaneButton:hover { background: #1a2820; border-color: %(amber)s; }
QPushButton#TopGhostButton {
    background: transparent;
    border: 1px solid #253b3d;
    border-radius: 8px;
    color: #a3bbb5;
    padding: 6px 10px;
    font-size: 9pt;
}
QPushButton#TopGhostButton:hover { color: #fff0db; border-color: #54706a; background: #132227; }
QLabel#PaneCountLabel { color: #68837d; font-size: 9pt; }
QFrame#LayoutToggle {
    background: #091417;
    border: 1px solid #243b3e;
    border-radius: 9px;
}
QPushButton#SegmentButton {
    background: transparent;
    border: 0;
    border-radius: 7px;
    padding: 5px 11px;
    color: #829d96;
    font-size: 9pt;
}
QPushButton#SegmentButton:hover { color: #e8f3ed; background: #152729; }
QPushButton#SegmentButton:checked {
    background: #263c36;
    color: #ffe9c9;
    font-weight: 600;
}
QComboBox#SingleAccountCombo {
    background: #0b171a;
    border: 1px solid #2a4547;
    border-radius: 8px;
    padding: 5px 26px 5px 10px;
    color: #f0dcbf;
    font-size: 9.5pt;
}
QFrame#StatusBar {
    background: #081215;
    border-top: 1px solid #15282b;
}
QFrame#StatusBar QLabel#StatusText {
    color: #7b9690;
    font-size: 8.5pt;
    background: transparent;
}

/* ---------------- Game panes ---------------- */
QFrame#GamePane {
    background: #050a0c;
    border: 1px solid #1b2c2f;
}
QFrame#PaneBar {
    background: #0c171b;
    border: 0;
    border-bottom: 1px solid #17282b;
}
QLabel#PaneDot { font-size: 9pt; background: transparent; }
QLabel#PaneTitle {
    color: #d6e6e0;
    font-size: 9.5pt;
    font-weight: 600;
    background: transparent;
}
QLabel#PaneUser {
    color: #657f79;
    font-size: 9pt;
    background: transparent;
}
QLabel#PaneState {
    color: #68817c;
    font-size: 8.5pt;
    background: transparent;
}
QToolButton#PaneButton {
    background: transparent;
    border: 0;
    border-radius: 5px;
    color: #8ea8a1;
    font-size: 11pt;
    padding: 2px 7px;
}
QToolButton#PaneButton:hover { color: %(amber)s; background: #1b2b2a; }
QToolButton#PaneButton:disabled { color: #3f5551; }
QWidget#WebHost { background: #050a0c; }
QWidget#LoadingOverlay, QWidget#ErrorOverlay {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #0d1a1d, stop:0.55 #0a1316, stop:1 #080f12);
}
QLabel#OverlayMark {
    color: #d49146;
    font-size: 32pt;
    font-weight: 700;
    background: transparent;
}
QLabel#OverlayTitle {
    color: #eaf4ef;
    font-size: 15pt;
    font-weight: 600;
    background: transparent;
}
QLabel#OverlaySub {
    color: #7c9891;
    font-size: 9.5pt;
    background: transparent;
}
QProgressBar#LoadProgress {
    background: #15262a;
    border: 1px solid #284043;
    border-radius: 4px;
    max-height: 7px;
    min-height: 7px;
}
QProgressBar#LoadProgress::chunk { background: %(amber)s; border-radius: 3px; }

/* ---------------- Empty state ---------------- */
QWidget#EmptyState {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0d181c, stop:1 #080f12);
}
QLabel#EmptyMark { color: #2f4a49; font-size: 44pt; background: transparent; }
QLabel#EmptyTitle { color: #dcebe5; font-size: 17pt; font-weight: 600; background: transparent; }
QLabel#EmptySub { color: #7c9690; font-size: 10pt; background: transparent; }

/* ---------------- Generic controls ---------------- */
QPushButton {
    background: #182a2c;
    border: 1px solid #2b4748;
    border-radius: 8px;
    padding: 7px 14px;
    color: #dfede8;
    font-size: 9.5pt;
}
QPushButton:hover { border-color: #5b7670; color: #fff3e1; }
QPushButton:pressed { background: #101f21; }
QPushButton:disabled { color: #56706b; border-color: #203537; }
QPushButton#PrimaryButton {
    background: %(amber)s;
    border: 1px solid %(amber)s;
    color: %(amber_ink)s;
    font-weight: 700;
}
QPushButton#PrimaryButton:hover { background: %(amber_hover)s; border-color: %(amber_hover)s; color: #201205; }
QPushButton#DangerButton {
    background: transparent;
    border: 1px solid #623b37;
    color: #ffaaa3;
}
QPushButton#DangerButton:hover { background: #3b211f; border-color: #b25e56; }
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit {
    background: #0a1417;
    border: 1px solid #2a4245;
    border-radius: 8px;
    padding: 8px 10px;
    color: #e8f3ee;
    selection-background-color: #8a5c2e;
    font-size: 10pt;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {
    border-color: #b57d46;
    background: #0c171a;
}
QLineEdit:disabled { color: #607b75; background: #0a1315; }
QComboBox::drop-down { border: 0; width: 26px; }
QComboBox QAbstractItemView {
    background: #101d21;
    border: 1px solid #2a4245;
    color: #e8f3ee;
    selection-background-color: #263e3b;
    outline: 0;
}
QCheckBox { spacing: 8px; color: #c5d7d1; }
QLabel#DialogTitle { font-size: 18pt; font-weight: 650; color: #f0f6f2; background: transparent; }
QLabel#DialogSubtitle { color: #79958e; font-size: 9.5pt; background: transparent; }
QLabel#FieldLabel { color: #a7bdb7; font-size: 9.5pt; background: transparent; }
QLabel#HintLabel { color: #6e8983; font-size: 8.5pt; background: transparent; }
QLabel#SectionLabel { color: %(amber)s; font-size: 8pt; font-weight: 700; background: transparent; }
QFrame#DialogCard {
    background: #0e191d;
    border: 1px solid #1f3437;
    border-radius: 12px;
}
QDialog#AccountManagerDialog { background: #0b1417; }

/* ---------------- Account table ---------------- */
QTableWidget {
    background: #0a1417;
    alternate-background-color: #0c191c;
    border: 1px solid #1f3437;
    border-radius: 8px;
    gridline-color: transparent;
    color: #d6e5e0;
    selection-background-color: #203a36;
    selection-color: #fff4e4;
    outline: 0;
}
QTableWidget::item {
    padding: 7px 9px;
    border-bottom: 1px solid #14262a;
}
QTableWidget::item:selected { background: #213c37; color: #fff4e4; }
QHeaderView::section {
    background: #0d191c;
    color: #849e98;
    border: 0;
    border-bottom: 1px solid #203539;
    padding: 8px 9px;
    font-size: 8.5pt;
    font-weight: 600;
}
QTableCornerButton::section { background: #0d191c; border: 0; }

/* ---------------- Scrollbars / menus ---------------- */
QScrollBar:vertical {
    background: transparent; width: 10px; margin: 1px;
}
QScrollBar::handle:vertical {
    background: #2a4546; min-height: 28px; border-radius: 4px; margin: 1px;
}
QScrollBar::handle:vertical:hover { background: #3e5d5b; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 1px; }
QScrollBar::handle:horizontal { background: #2a4546; min-width: 28px; border-radius: 4px; margin: 1px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QMenu {
    background: #101d21;
    border: 1px solid #2b4446;
    padding: 5px;
}
QMenu::item { padding: 7px 24px 7px 12px; border-radius: 5px; color: #d9e8e2; }
QMenu::item:selected { background: #223b37; color: #fff1dd; }
QMenu::item:disabled { color: #5d7872; }
QMenu::separator { height: 1px; background: #22393b; margin: 5px 8px; }
QMessageBox { background: #0f1b1e; }
QMessageBox QLabel { color: #e1eee9; }
QMessageBox QPushButton { min-width: 82px; }
QSplitter::handle { background: #071013; width: 7px; }
QToolTip { font-size: 9pt; }
"""


def stylesheet() -> str:
    return _QSS % COLORS


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(stylesheet())


def qcolor(name: str) -> QColor:
    return QColor(COLORS.get(name, name))
