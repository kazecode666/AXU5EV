"""Studio palette and native widget styling."""

import os
from pathlib import Path

from PySide6.QtCore import QDir, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette, QIcon
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QToolButton

PLOT_BG = "#ffffff"
AXIS_TEXT = "#3d5568"
AXIS_LINE = "#9cb1bd"
CURSOR = "#546d7e"
CURVE_COLORS = ("#008782", "#DF8228", "#7359C2", "#286DC1")

STYLES = """
QFrame#comparison { background: #fbfcfd; border: 1px solid #dfe9ed; border-radius: 12px; }
QFrame#instrument { background: #F3F8F9; border: 0; border-radius: 12px; }
QFrame#connection, QFrame#feedbackStrip, QFrame#paper, QFrame#waveform {
    background: white; border: 1px solid #E3EBEF; border-radius: 13px;
}
QWidget { color: #15283b; font-size: 14px; font-family: "Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei"; }
QToolButton#fold { background: transparent; padding: 3px 2px; border: 0; font-weight: 600; color: #19555f; }
QMenu::item { padding: 5px 25px; }
QMainWindow, QTabWidget::pane, QScrollArea, QScrollArea > QWidget > QWidget { background: #F3F6F8; }
QTabWidget::pane, QScrollArea { border: 0; }
QLabel#demo { color: #795118; background: #fbf1d7; padding: 4px 9px; border-radius: 12px; font-weight: 600; }
QLabel#measureName { color: #4a6379; font-size: 14px; }
QLabel#measureValue { color: #173f4c; font-family: "Consolas", "DejaVu Sans Mono", monospace; font-size: 20px; font-weight: 600; }
QLabel#sectionTitle { color: #244e60; font-size: 15px; font-weight: 600; }
QLabel#title { font-size: 18px; font-weight: 700; }
QLabel#muted, QLabel#detail { color: #486177; }
QLabel#diagValue { color: #173f4c; font-weight: 600; }
QLabel#badge { padding: 4px 10px; color: #526275; background: #eaf0f4; border-radius: 8px; }
QLabel#badge[online="true"] { color: #00695d; background: #ddf4ec; }
QWidget#driveStrip QPushButton { padding: 4px 9px; min-height: 22px; font-weight: 600; }
QWidget#driveStrip QPushButton:enabled { color: #00675f; border: 1px solid #64b4a8; background: #e5f6f2; }
QWidget#driveStrip QPushButton:hover { background: #cef0e9; }
QWidget#driveStrip QPushButton:focus { border: 2px solid #00695d; padding: 3px 8px; }
QLabel#pin { color: #526675; font-size: 13px; font-weight: 600; }
QLabel#pin[tone="on"] { color: #00715c; }
QLabel#pin[tone="fault"] { color: #b11e32; }
QLabel#pin[tone="wait"] { color: #925300; }
QLabel#response { color: #116450; padding: 6px 0; }
QLabel#response[alert="true"] { color: #9a2d3f; font-weight: 600; }
QGroupBox { background: #ffffff; border: 1px solid #d6e1e7; border-radius: 12px;
            margin-top: 9px; padding: 8px 8px 6px 8px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 6px; color: #176565; }
QPushButton, QToolButton, QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit, QPlainTextEdit {
    background: #f8fafc; border: 1px solid #DCE5EA; border-radius: 8px; padding: 5px 9px;
}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus { border-color: #41B2A6; background: #F0FBF9; }
QComboBox, QSpinBox, QDoubleSpinBox { padding-right: 22px; }
QComboBox::drop-down { subcontrol-origin: border; subcontrol-position: right center; width: 23px; border: 0; }
QComboBox::down-arrow, QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image: url(studioicons:down.svg); width: 12px; height: 12px; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image: url(studioicons:up.svg); width: 12px; height: 12px; }
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button {
    subcontrol-origin: padding; width: 19px; border: 0;
}
QSpinBox::up-button, QDoubleSpinBox::up-button { subcontrol-position: top right; }
QSpinBox::down-button, QDoubleSpinBox::down-button { subcontrol-position: bottom right; }
QCheckBox { spacing: 6px; }
QCheckBox::indicator { width: 14px; height: 14px; background: #f8fafc; border: 1px solid #8199aa; border-radius: 4px; }
QCheckBox::indicator:hover, QCheckBox::indicator:focus { border-color: #088894; }
QCheckBox::indicator:checked { image: url(studioicons:check.svg); background: #007b7c; border-color: #007b7c; }
QCheckBox::indicator:disabled { background-color: #e7edef; border-color: #bccbd4; }
QPushButton:hover, QToolButton:hover { background: #e7f2f4; }
QPushButton:pressed, QToolButton:pressed { background: #d0e7ea; }
QPushButton:disabled, QToolButton:disabled, QComboBox:disabled, QLineEdit:disabled,
QSpinBox:disabled, QDoubleSpinBox:disabled {
    color: #82939F; background: #F6F8FA; border-color: #dce4e9;
}
QPushButton#primary { background: #007b74; color: #ffffff; font-weight: 700; }
QPushButton#primary:hover:enabled { background: #006363; }
QPushButton#primary:pressed:enabled { background: #004c50; }
QPushButton#primary:disabled { background: #e0e9ea; color: #5c7178; }
QPushButton#stop { background: #c72b3b; border: 1px solid #a23142; color: #ffffff; font-weight: 700; }
QPushButton#stop:hover:enabled { background: #972d40; }
QPushButton#stop:pressed:enabled { background: #7e2435; }
QPushButton#stop:disabled { background: #D8515E; color: white; border-color: #D8515E; }
QPushButton#plotZoom { background: #edf4f6; border: 0; font-size: 12px; padding: 0; color: #175b70; }
QPushButton#plotZoom:hover { background: #c9e6e7; }
QSplitter::handle:hover { background: #70bdb5; }
QPushButton#check { background: #fff; padding: 4px 8px; border: none; border-bottom: 1px solid #e5edf3; text-align: left; }
QPushButton#link[alert="true"] { font-weight: 600; color: #B02439; background: #FFE9EC; }
QPushButton#check:hover { color: #006b65; background: #eff9f6; }
QPushButton#task { font-size: 14px; background: white; border: none; text-align: left; font-weight: 500; padding: 5px 13px; }
QPushButton#task:hover { background: #f1f8fa; }
QPushButton#task:checked { background: #ddf4ee; color: #006b65; font-weight: 600; border-left: 3px solid #007b74; }
QPushButton#nav { background: white; font-size: 15px; font-weight: 600; padding: 8px 13px; border: 0; border-radius: 9px; }
QPushButton#link { color: #225272; border: 0; padding: 4px 7px; background: transparent; }
QPushButton#link:hover, QPushButton#nav:hover, QPushButton:checked { background: #def4ef; color: #006b65; }
QLabel#warning { background: #fff2d7; color: #834800; padding: 7px; border-radius: 8px; }
QLabel#readings { color: #29495f; font-family: "Consolas", "Microsoft YaHei UI", "Microsoft YaHei"; font-size: 14px; }
QLabel#analysisValue { color: #006d69; font: bold 17px "Consolas"; padding-bottom: 1px; }
QLabel#metric { color: #15283b; font-family: "Consolas", "DejaVu Sans Mono", monospace; font-size: 24px; font-weight: 600; }
QLabel#diagValue { background: transparent; }
QLabel#metricName { font-size: 14px; color: #4a6379; }
QSplitter::handle { background: #F3F6F8; }
QTabBar::tab { color: #486177; border-top-left-radius: 7px; border-top-right-radius: 7px; padding: 8px 17px; background: #e6edf1; margin-right: 3px; }
QTabBar::tab:selected { color: #005f64; background: #ffffff; border-bottom: 2px solid #007b74; }
QHeaderView::section { background: #F3F7F8; color: #324b60; padding: 5px 8px; border: 0; }
QTableWidget::item { padding-left: 7px; }
QTableWidget {
    color: #15283b; background: #ffffff; alternate-background-color: #f5f8fa;
    gridline-color: #d6e1e7; selection-color: #005C58; selection-background-color: #E3F6F2;
}
QMenu, QComboBox QAbstractItemView { background: #ffffff; gridline-color: #d6e1e7; }
QMenu::item:selected { color: #005C58; background: #E3F6F2; }
QTableWidget, QListWidget { border: none; outline: 0; background: #fff; }
QTableWidget::item { border: 0; }
QListWidget::item { border-radius: 8px; padding: 6px; }
QTableWidget::item:selected, QListWidget::item:selected { background: #E3F6F2; color: #005C58; }
QTableWidget::item:selected:first, QListWidget::item:selected { border-left: 3px solid #009789; }
QLabel#muted[alert="true"], QLabel#detail[alert="true"] {
    background: #FCE4E7; color: #AC2035; padding: 5px 8px; border-radius: 8px; font-weight: 600;
}
QPushButton[header="true"] { padding: 0; border-radius: 9px; font-weight: 600; }
QLabel#connectionState { color: #41596A; font-size: 14px; font-weight: 600; padding-right: 7px; }
QLabel#refValue, QLabel#actualValue { font: bold 20px "Consolas", "DejaVu Sans Mono"; }
QLabel#refValue { color: #A45814; }
QLabel#actualValue { color: #007B74; }
QLabel#symbol { color: #19394B; font: bold 15px "Consolas"; }
QDoubleSpinBox { font-family: "Consolas", "DejaVu Sans Mono", monospace; font-size: 15px; }
QDoubleSpinBox#cellSpin { padding: 1px 3px; font-size: 14px; border-radius: 8px; }
QDoubleSpinBox#cellSpin::up-button, QDoubleSpinBox#cellSpin::down-button { width: 1px; height: 0; }
QDoubleSpinBox#cellSpin::up-arrow, QDoubleSpinBox#cellSpin::down-arrow { image: none; }
QDoubleSpinBox[entry="pending"] { background: #EAF4FD; border: 1px solid #93BCD9; }
QDoubleSpinBox[entry="edited"] { background: #FFF5E5; border: 1px solid #EEA64A; color: #9D4B08; }
QPushButton#tool { min-width: 18px; padding: 6px 5px; border: 0; background: transparent; }
QPushButton#tool:hover { background: #E6F5F3; }
QPushButton#link { border-radius: 8px; }
QToolButton:checked, QPushButton#nav:checked { background: #E3F6F2; color: #00766F; border-radius: 9px; border: none; }
QComboBox, QToolButton { padding-top: 6px; padding-bottom: 6px; }
QFrame#divider { background: #dce6eb; border: none; }
QToolButton[dropdown="true"], QComboBox[dropdown="true"] {
    padding: 5px 25px 5px 8px; min-height: 22px;
}
QToolButton[dropdown="true"]::menu-indicator, QToolButton[dropdown="true"]::menu-arrow {
    subcontrol-origin: border; subcontrol-position: right center; right: 5px;
    width: 13px; height: 13px; image: url(studioicons:down.svg);
}
QToolButton[dropdown="true"]::menu-button {
    subcontrol-origin: border; subcontrol-position: right center; width: 22px;
    border: none; border-left: 1px solid #d2e0e6;
}
QToolButton[dropdown="true"]::menu-button:hover { background: #d6efea; }
QComboBox[dropdown="true"] { padding-right: 15px; }
QComboBox[dropdown="true"]::down-arrow { width: 13px; height: 13px; }
QToolTip { background: white; color: #213B4C; border: 1px solid #D8E4E9; padding: 5px; }
QProgressBar { border: 1px solid #b9c8d2; border-radius: 4px; background: #ffffff; text-align: center; }
QProgressBar::chunk { background: #19817f; }
QScrollBar:vertical { width: 9px; background: #ecf1f4; border: 0; }
QScrollBar::handle:vertical { background: #a6b9c4; margin: 1px; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #8099a7; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


def icon_button(button, name, hint):
    if isinstance(button, QToolButton):
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    button.setIcon(QIcon(f"studioicons:{name}.svg"))
    button.setIconSize(QSize(16, 16))
    button.setToolTip(hint)
    button.setAccessibleName(hint)
    return button


def shadow(widget):
    # Only static panels. Keep the high-frequency viewport out of the effect buffer.
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(10)
    effect.setOffset(0, 2)
    effect.setColor(QColor(20, 55, 76, 18))
    widget.setGraphicsEffect(effect)


def set_alert(label, active):
    if bool(label.property("alert")) != active:
        label.setProperty("alert", active)
        label.style().unpolish(label)
        label.style().polish(label)


UI_SCALES = (100, 90, 110, 125)


def saved_scale(settings):
    value = settings.value("uiScale", "100")
    return next((n for n in UI_SCALES if str(n) == str(value)), 100)


def configure_scale(settings):
    # Run once before QApplication. Qt already accounts for per-monitor DPI.
    percent = saved_scale(settings)
    if percent != 100:
        try:
            base = float(os.environ.get("QT_SCALE_FACTOR", "1"))
        except ValueError:
            base = 1
        os.environ["QT_SCALE_FACTOR"] = str(base * percent / 100)


def style(app):
    QDir.setSearchPaths("studioicons", [str(Path(__file__).with_name("icons").resolve())])
    app.setStyle("Fusion")
    if "Microsoft YaHei UI" in QFontDatabase.families():
        app.setFont(QFont("Microsoft YaHei UI", 10))
    palette = app.style().standardPalette()
    for role, color in {
        QPalette.ColorRole.Window: "#F3F6F8", QPalette.ColorRole.Base: "#ffffff",
        QPalette.ColorRole.WindowText: "#15283b", QPalette.ColorRole.Text: "#15283b",
        QPalette.ColorRole.Highlight: "#D9F3EF", QPalette.ColorRole.HighlightedText: "#005C58",
        QPalette.ColorRole.ToolTipBase: "#ffffff", QPalette.ColorRole.ToolTipText: "#15283b",
    }.items():
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(STYLES)
