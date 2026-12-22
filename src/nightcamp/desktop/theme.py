"""Midnight Pro · Frost — a quiet, glassy navy theme for Nightcamp Viewer."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication

COLORS = {
    "bg": "#05070c",
    "panel": "#0b101c",
    "panel2": "#131a2a",
    "panel3": "#090d17",
    "border": "#1b2233",
    "border2": "#2a3650",
    "text": "#f4f6fb",
    "soft": "#c9d0df",
    "muted": "#8f98ab",
    "faint": "#5e6779",
    "primary": "#afc4ff",
    "primary2": "#b9a6ff",
    "primary_hover": "#c7d5ff",
    "on_primary": "#0a1120",
    "success": "#82e2b9",
    "warning": "#ffcf8a",
    "danger": "#ff8b9e",
    "info": "#9dc8ff",
}

PRIMARY = COLORS["primary"]
SUCCESS = COLORS["success"]
WARNING = COLORS["warning"]
DANGER = COLORS["danger"]
MUTED = COLORS["muted"]

_QSS = r"""
* {
    color: #f4f6fb;
    font-family: "Segoe UI Variable Text", "Segoe UI", "Leelawadee UI", "Tahoma";
    font-size: 9.5pt;
    outline: 0;
}
QMainWindow, QDialog { background: #060910; }
QWidget#Root {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0a1020, stop:0.48 #070b14, stop:1 #0a0d19);
}
QToolTip {
    background: #171d2d;
    color: #e8edfb;
    border: 1px solid #33405d;
    border-radius: 5px;
    padding: 5px 8px;
    font-size: 8.5pt;
}

/* ── Sidebar ─────────────────────────────────────────────────────────── */
QFrame#Sidebar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #111624, stop:0.55 #0b101a, stop:1 #080c14);
    border: 0;
    border-right: 1px solid #171e2d;
}
QLabel#BrandLogo { background: transparent; }
QLabel#BrandName { color: #f4f6fb; font-size: 11.5pt; font-weight: 600; background: transparent; }
QLabel#BrandSub { color: #5e6779; font-size: 6.5pt; font-weight: 700; background: transparent; }
QToolButton#SidebarToggle {
    background: transparent; border: 0; border-radius: 9px;
    color: #8f98ab; font-size: 12pt; padding: 2px;
}
QToolButton#SidebarToggle:hover { background: rgba(255,255,255,.07); color: #f4f6fb; }
QLabel#SidebarSectionLabel { color: #687289; font-size: 8pt; font-weight: 600; background: transparent; }
QLabel#SidebarCount {
    color: #9ca6ba; font-size: 7.5pt; font-weight: 600; background: rgba(255,255,255,.045);
    border: 1px solid rgba(255,255,255,.055); border-radius: 6px; padding: 1px 5px;
}
QFrame#AccountCard {
    background: transparent; border: 1px solid transparent; border-radius: 13px;
}
QFrame#AccountCard:hover { background: rgba(255,255,255,.045); }
QFrame#AccountCard[selected="true"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #2a3759, stop:0.55 #1a2239, stop:1 #161c2d);
    border: 1px solid #3c4a6b;
}
QLabel#AccountAvatar {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #d7e1ff, stop:1 #b9adff);
    color: #0a1120; border-radius: 10px; font-size: 10pt; font-weight: 700;
}
QLabel#AccountAvatar[variant="alt"] {
    background: rgba(255,255,255,.055); color: #c9d0df; border: 1px solid rgba(255,255,255,.075);
}
QLabel#AccountPresence {
    background-color: #5e6779; border: 2px solid #0c111c; border-radius: 5px;
}
QLabel#AccountPresence[state="ok"] { background-color: #82e2b9; }
QLabel#AccountPresence[state="warn"] { background-color: #ffcf8a; }
QLabel#AccountPresence[state="bad"] { background-color: #ff8b9e; }
QLabel#AccountName { color: #f4f6fb; font-size: 9.5pt; font-weight: 600; background: transparent; }
QLabel#AccountStatus { color: #8f98ab; font-size: 8pt; background: transparent; }
QLabel#AccountNumber {
    color: #7d899f; font-size: 7.5pt; font-weight: 600; background: rgba(255,255,255,.045);
    border: 1px solid rgba(255,255,255,.055); border-radius: 6px;
}
QPushButton#AddAccountButton {
    background: transparent; border: 1px dashed rgba(255,255,255,.11); border-radius: 11px;
    color: #6d7890; padding: 0 10px; text-align: left; font-size: 8.5pt;
}
QPushButton#AddAccountButton:hover { background: rgba(255,255,255,.04); color: #c9d0df; border-color: rgba(255,255,255,.20); }
QPushButton#AddAccountButton[collapsed="true"] { padding: 0; text-align: center; font-size: 13pt; border-radius: 12px; }
QPushButton#SideNavButton {
    background: transparent; border: 0; border-radius: 10px; color: #929db1;
    padding: 0 8px; text-align: left; font-size: 8.5pt;
}
QPushButton#SideNavButton:hover { background: rgba(255,255,255,.055); color: #f4f6fb; }
QPushButton#SideNavButton[collapsed="true"] { padding: 0; text-align: center; font-size: 12pt; border-radius: 12px; }
QLabel#SidebarVersion { color: #4f596c; font-size: 7.5pt; background: transparent; }

/* ── Top area ────────────────────────────────────────────────────────── */
QWidget#TopArea { background: transparent; }
QLabel#Eyebrow { color: #8f98ab; font-size: 7.5pt; font-weight: 600; background: transparent; }
QLabel#HeroTitle { color: #f4f6fb; font-size: 20pt; font-weight: 600; background: transparent; }
QLabel#TopSub { color: #8f98ab; font-size: 8.5pt; background: transparent; }
QToolButton#RoundButton {
    background: rgba(255,255,255,.045); border: 1px solid rgba(255,255,255,.075);
    border-radius: 16px; color: #b5bfd3; font-size: 11pt; padding: 0;
}
QToolButton#RoundButton:hover { background: rgba(255,255,255,.08); border-color: rgba(255,255,255,.16); color: #f4f6fb; }
QLabel#UpdateDot { background: #ffcf8a; border: 2px solid #0c111b; border-radius: 5px; }
QLabel#TopAvatar {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #cdd9ff, stop:1 #b6a4ff);
    color: #0a1120; border-radius: 16px; font-size: 8.5pt; font-weight: 700;
}
QLabel#StatDot { background: transparent; font-size: 7pt; }
QLabel#StatValue { color: #dfe5f3; font-size: 8.5pt; font-weight: 600; background: transparent; }
QLabel#StatText { color: #8f98ab; font-size: 8.5pt; background: transparent; }
QFrame#LayoutToggle {
    background: rgba(255,255,255,.04); border: 1px solid rgba(255,255,255,.065); border-radius: 11px;
}
QPushButton#SegmentButton {
    background: transparent; border: 0; border-radius: 8px; padding: 5px 11px;
    color: #8f98ab; font-size: 8.5pt;
}
QPushButton#SegmentButton:hover { color: #f4f6fb; background: rgba(255,255,255,.045); }
QPushButton#SegmentButton:checked {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(255,255,255,.17), stop:1 rgba(255,255,255,.085));
    border: 1px solid rgba(255,255,255,.09);
    color: #f4f6fb; font-weight: 600;
}
QComboBox#SingleAccountCombo {
    background: rgba(255,255,255,.045); border: 1px solid rgba(255,255,255,.08);
    border-radius: 10px; padding: 4px 26px 4px 11px; color: #dfe5f3; font-size: 8.5pt;
}
QComboBox#SingleAccountCombo:hover { border-color: #4b5c80; }
QPushButton#MoreMenuButton {
    background: rgba(255,255,255,.045); border: 1px solid rgba(255,255,255,.065);
    border-radius: 10px; color: #9da9bf; font-size: 15pt; padding: 0;
}
QPushButton#MoreMenuButton:hover { background: rgba(255,255,255,.08); border-color: rgba(255,255,255,.16); color: #f4f6fb; }

/* ── Status bar ──────────────────────────────────────────────────────── */
QFrame#StatusBar { background: #070b13; border-top: 1px solid #151c2c; }
QFrame#StatusBar QLabel#StatusText { color: #748198; font-size: 8pt; background: transparent; }

/* ── Panes ───────────────────────────────────────────────────────────── */
QFrame#GamePane {
    background: #0a0e18; border: 1px solid #1a2234; border-radius: 17px;
}
QFrame#GamePane[active="true"] { border: 1px solid #34425f; background: #0b101c; }
QFrame#PaneBar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #131a2b, stop:1 #0c121f);
    border: 0; border-bottom: 1px solid #192133; border-top-left-radius: 16px; border-top-right-radius: 16px;
}
QLabel#PaneDot { font-size: 8pt; background: transparent; }
QLabel#PaneTitle { color: #edf1fb; font-size: 9pt; font-weight: 600; background: transparent; }
QLabel#PaneUser { color: #8490a8; font-size: 8pt; background: transparent; }
QLabel#PaneState { font-size: 8.5pt; background: transparent; }
QToolButton#PaneButton {
    background: transparent; border: 0; border-radius: 8px; color: #8591a8;
    font-size: 10.5pt; padding: 0;
}
QToolButton#PaneButton:hover { color: #edf1fb; background: rgba(255,255,255,.07); }
QToolButton#PaneButton[key="true"] { background: rgba(255,255,255,.055); border: 1px solid rgba(255,255,255,.07); color: #c9d0df; }
QToolButton#PaneButton:disabled { color: #3f4a5e; background: transparent; }
QWidget#WebHost { background: #050912; }
QWidget#LoadingOverlay, QWidget#ErrorOverlay {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #101a30, stop:0.55 #0b1425, stop:1 #070c17);
}
QLabel#OverlayMark { background: transparent; }
QLabel#OverlayTitle { color: #edf2fd; font-size: 14pt; font-weight: 600; background: transparent; }
QLabel#OverlaySub { color: #8f9bb5; font-size: 9pt; background: transparent; }
QProgressBar#LoadProgress {
    background: #101c33; border: 1px solid #2a3d60; border-radius: 4px; max-height: 6px; min-height: 6px;
}
QProgressBar#LoadProgress::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #a9c1ff, stop:1 #bea8ff); border-radius: 3px;
}

/* ── Update notification ─────────────────────────────────────────────── */
QFrame#UpdateToast {
    background: rgba(22,27,41,.97); border: 1px solid rgba(255,255,255,.14); border-radius: 17px;
}
QLabel#ToastIcon {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #d1dcff, stop:1 #bca9ff);
    color: #0a1120; border-radius: 10px; font-size: 11pt; font-weight: 700;
}
QLabel#ToastTitle { color: #f4f6fb; font-size: 9.5pt; font-weight: 600; background: transparent; }
QToolButton#ToastClose { background: transparent; border: 0; color: #6c7890; font-size: 12pt; padding: 0; }
QToolButton#ToastClose:hover { color: #f4f6fb; }
QLabel#ToastBody { color: #a9b4c9; font-size: 8.5pt; background: transparent; }
QPushButton#ToastPrimary {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #d4deff, stop:1 #b9bbff);
    color: #0a1120; border: 0; border-radius: 8px; padding: 4px 11px; font-size: 8.5pt; font-weight: 600;
}
QPushButton#ToastLater { background: transparent; border: 0; color: #a9b4c9; font-size: 8.5pt; padding: 4px 4px; }
QPushButton#ToastLater:hover { color: #f4f6fb; }
QLabel#ToastFoot { color: #68738a; font-size: 7.5pt; padding-top: 5px; border-top: 1px solid rgba(255,255,255,.07); background: transparent; }

/* ── Empty state ─────────────────────────────────────────────────────── */
QWidget#EmptyState {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0c1425, stop:1 #070b14);
    border: 1px solid #1a2336; border-radius: 18px;
}
QLabel#EmptyMark { color: #324663; font-size: 40pt; background: transparent; }
QLabel#EmptyTitle { color: #ecf1fb; font-size: 16pt; font-weight: 600; background: transparent; }
QLabel#EmptySub { color: #8d9ab4; font-size: 9.5pt; background: transparent; }

/* ── Controls / dialogs ──────────────────────────────────────────────── */
QPushButton {
    background: #141c2e; border: 1px solid #26324b; border-radius: 9px;
    padding: 6px 13px; color: #d9e0ef; font-size: 9pt;
}
QPushButton:hover { border-color: #4d608b; color: #ffffff; background: #19243a; }
QPushButton:pressed { background: #0f1626; }
QPushButton:disabled { color: #4b586f; border-color: #1c2639; background: #0e1524; }
QPushButton#PrimaryButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #c9d6ff, stop:1 #b6a7ff);
    border: 1px solid #d5dcff; color: #0a1120; font-weight: 600;
}
QPushButton#PrimaryButton:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #d8e1ff, stop:1 #c8bbff); color: #050a15; }
QPushButton#PrimaryButton:disabled { background: #253251; border-color: #2d3c5d; color: #7381a0; }
QPushButton#DangerButton { background: transparent; border: 1px solid #5d3d4c; color: #ffa9b7; }
QPushButton#DangerButton:hover { background: #2b1c26; border-color: #9b6079; color: #ffd5dc; }
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit, QTextEdit {
    background: #0a1120; border: 1px solid #243150; border-radius: 9px;
    padding: 7px 10px; color: #eaf0fc; selection-background-color: #334b78; font-size: 9.5pt;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus {
    border-color: #7c95d6; background: #0c1729;
}
QLineEdit:disabled { color: #5c6c86; background: #0b1220; }
QComboBox::drop-down { border: 0; width: 25px; }
QComboBox QAbstractItemView {
    background: #111a2d; border: 1px solid #2d3e61; color: #e6edfb;
    selection-background-color: #243859; outline: 0;
}
QCheckBox { spacing: 8px; color: #bdc9dd; }
QCheckBox::indicator { width: 14px; height: 14px; }
QCheckBox::indicator:unchecked { border: 1px solid #3a4b6d; border-radius: 4px; background: #0a1322; }
QCheckBox::indicator:checked { border: 1px solid #a1b4ef; border-radius: 4px; background: #a9b9f3; }
QLabel#DialogTitle { font-size: 17pt; font-weight: 600; color: #f2f6ff; background: transparent; }
QLabel#DialogSubtitle { color: #8e9bb7; font-size: 9pt; background: transparent; }
QLabel#FieldLabel { color: #aab9d5; font-size: 9pt; background: transparent; }
QLabel#HintLabel { color: #7789a8; font-size: 8.25pt; background: transparent; }
QLabel#SectionLabel { color: #a9c1ff; font-size: 8pt; font-weight: 600; background: transparent; }
QFrame#DialogCard { background: #0c1322; border: 1px solid #1d2942; border-radius: 14px; }
QDialog#AccountManagerDialog {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0a1120, stop:1 #060910);
}
QTableWidget {
    background: #080e1b; alternate-background-color: #0b1323; border: 1px solid #1b2843; border-radius: 10px;
    gridline-color: transparent; color: #d3deee; selection-background-color: #223859; selection-color: #ffffff;
}
QTableWidget::item { padding: 7px 9px; border-bottom: 1px solid #111b2e; }
QTableWidget::item:selected { background: #223859; color: #ffffff; }
QHeaderView::section {
    background: #0d172a; color: #8496b6; border: 0; border-bottom: 1px solid #1b2944;
    padding: 8px 9px; font-size: 8.25pt; font-weight: 600;
}
QTableCornerButton::section { background: #0d172a; border: 0; }

/* ── Scrollbars / menus / message boxes ──────────────────────────────── */
QScrollBar:vertical { background: transparent; width: 10px; margin: 1px; }
QScrollBar::handle:vertical { background: #2a3854; min-height: 28px; border-radius: 4px; margin: 1px; }
QScrollBar::handle:vertical:hover { background: #40547c; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 1px; }
QScrollBar::handle:horizontal { background: #2a3854; min-width: 28px; border-radius: 4px; margin: 1px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QMenu { background: #101827; border: 1px solid #2b3b5a; padding: 6px; border-radius: 10px; }
QMenu::item { padding: 8px 26px 8px 14px; border-radius: 6px; color: #d6e0f3; }
QMenu::item:selected { background: #223557; color: #ffffff; }
QMenu::item:disabled { color: #596a88; }
QMenu::separator { height: 1px; background: #1d2c48; margin: 5px 8px; }
QMessageBox { background: #0b1322; }
QMessageBox QLabel { color: #dfe8f8; }
QMessageBox QPushButton { min-width: 82px; }
QSplitter::handle { background: transparent; width: 14px; }

/* ── Frost Dual-Rail sidebar ─────────────────────────────────────────── */
QFrame#Sidebar { background: transparent; border: 0; }
QFrame#Rail {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #111624, stop:0.5 #0b101a, stop:1 #080c14);
    border: 0; border-right: 1px solid #171e2d;
}
QLabel#RailLogo { background: transparent; }
QFrame#RailButton { background: transparent; border: 1px solid transparent; border-radius: 13px; }
QFrame#RailButton:hover { background: rgba(255,255,255,.05); }
QFrame#RailButton[active="true"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 rgba(180,198,255,.22), stop:1 rgba(255,255,255,.04));
    border: 1px solid rgba(180,198,255,.28);
}
QLabel#RailIcon { color: #7888a3; font-size: 15pt; background: transparent; }
QLabel#RailLabel { color: #77859e; font-size: 6.75pt; font-weight: 500; background: transparent; }
QFrame#RailButton[active="true"] QLabel#RailIcon { color: #dfe9ff; }
QFrame#RailButton[active="true"] QLabel#RailLabel { color: #b9c9e9; }
QFrame#SidePanel {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #121725, stop:0.55 #0c111b, stop:1 #080c14);
    border: 0; border-right: 1px solid #171e2d;
}
QLabel#PanelTitle { color: #f4f6fb; font-size: 14pt; font-weight: 600; background: transparent; }
QLabel#PanelMeta { color: #8f98ab; font-size: 8pt; background: transparent; }
QStackedWidget#PanelStack { background: transparent; }
QFrame#ScreenRow { background: transparent; border: 1px solid transparent; border-radius: 14px; }
QFrame#ScreenRow:hover { background: rgba(255,255,255,.045); }
QFrame#ScreenRow[selected="true"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #2a3759, stop:0.55 #1a2239, stop:1 #161c2d);
    border: 1px solid #3c4a6b;
}
QLabel#ScreenNumber { color: #0a1120; border-radius: 11px; font-size: 9.5pt; font-weight: 700; background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #d5e0ff, stop:1 #b7abff); }
QLabel#ScreenNumber[tone="mint"] { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #c9f0e3, stop:1 #8bd5c4); }
QLabel#ScreenName { color: #edf1fb; font-size: 9pt; font-weight: 600; background: transparent; }
QLabel#ScreenStatus { color: #8f98ab; font-size: 8pt; background: transparent; }
QToolButton#ScreenMore { background: transparent; border: 0; color: #64718a; font-size: 12pt; padding: 0; }
QToolButton#ScreenMore:hover { color: #edf1fb; background: rgba(255,255,255,.08); border-radius: 6px; }
QPushButton#QuickButton {
    background: rgba(255,255,255,.035); border: 1px solid rgba(255,255,255,.07); border-radius: 10px;
    color: #c9d0df; font-size: 8.25pt; padding: 0 4px;
}
QPushButton#QuickButton:hover { background: rgba(255,255,255,.07); }
QPushButton#QuickButton[primary="true"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(205,220,255,.19), stop:1 rgba(188,169,255,.12));
    border-color: rgba(193,210,255,.25); color: #f2f6ff;
}
QPushButton#PanelLinkButton { background: transparent; border: 0; color: #8f98ab; font-size: 8pt; padding: 3px 0; }
QPushButton#PanelLinkButton:hover { color: #f4f6fb; }
QLabel#PanelVersion { color: #4f596c; font-size: 7pt; background: transparent; padding-top: 3px; }
QLabel#SidebarEmpty { color: #5e6779; font-size: 8pt; padding: 5px 7px; background: transparent; }


QLabel#PaneZoom { color: #b8c9ff; font-size: 7.5pt; background: rgba(175,196,255,.10); border-radius: 6px; padding: 1px 5px; }
QToolButton#PaneButton[lab="true"] { color: #c7bbff; background: rgba(175,160,255,.075); border: 1px solid rgba(175,160,255,.14); }

"""


def stylesheet() -> str:
    return _QSS


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI Variable Text", 10))
    app.setStyleSheet(stylesheet())


def qcolor(name: str) -> QColor:
    return QColor(COLORS.get(name, name))


__all__ = ["COLORS", "DANGER", "MUTED", "PRIMARY", "SUCCESS", "WARNING", "apply_theme", "qcolor", "stylesheet"]
