"""Studio palette and native widget styling."""

from pathlib import Path

from PySide6.QtCore import QDir
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette

PLOT_BG = "#ffffff"
AXIS_TEXT = "#3d5568"
AXIS_LINE = "#778e9e"
CURSOR = "#546d7e"
CURVE_COLORS = ("#007778", "#a24e16", "#754591", "#2264ad")

STYLES = """
QWidget { color: #15283b; font-size: 14px; font-family: "Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei"; }
QToolButton#fold { background: transparent; padding: 3px 2px; border: 0; font-weight: 600; color: #19555f; }
QMenu::item { padding: 5px 25px; }
QMainWindow, QTabWidget::pane, QScrollArea, QScrollArea > QWidget > QWidget { background: #f1f4f8; }
QTabWidget::pane, QScrollArea { border: 0; }
QFrame#connection { background: #ffffff; border: 1px solid #c6d4de; border-radius: 6px; }
QFrame#waveform { background: #ffffff; border: 1px solid #c4d3dd; border-radius: 5px; }
QLabel#demo { color: #795118; background: #fbf1d7; padding: 4px 9px; border-radius: 6px; font-weight: 600; }
QFrame#feedbackStrip { background: #ffffff; border: 1px solid #b8d2d5; border-radius: 5px; }
QLabel#monitorStatus { color: #1e5a64; font-weight: 600; border-right: 1px solid #b1cbd0; padding-right: 9px; }
QLabel#measureName { color: #355b67; font-size: 12px; }
QLabel#measureValue { color: #173f4c; font-family: Consolas; font-size: 20px; font-weight: 600; }
QLabel#sectionTitle { color: #244e60; font-size: 15px; font-weight: 600; }
QLabel#title { font-size: 18px; font-weight: 700; }
QLabel#muted, QLabel#detail { color: #486177; }
QLabel#diagValue { color: #173f4c; font-weight: 600; }
QLabel#badge { padding: 4px 10px; color: #526275; background: #eaf0f4; border-radius: 5px; }
QLabel#badge[online="true"] { color: #00695d; background: #ddf4ec; }
QLabel#response { color: #116450; padding: 6px 0; }
QLabel#response[alert="true"], QLabel#detail[alert="true"] { color: #9a2d3f; font-weight: 600; }
QGroupBox { background: #ffffff; border: 1px solid #d6e1e7; border-radius: 6px;
            margin-top: 9px; padding: 8px 8px 6px 8px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 6px; color: #176565; }
QPushButton, QToolButton, QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit, QPlainTextEdit {
    background: #f8fafc; border: 1px solid #b9c9d5; border-radius: 5px; padding: 5px 9px;
}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus { border-color: #007a83; }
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
    color: #68798b; background: #f0f3f5; border-color: #dce4e9;
}
QPushButton#primary { background: #007b74; color: #ffffff; font-weight: 700; }
QPushButton#primary:hover:enabled { background: #006363; }
QPushButton#primary:pressed:enabled { background: #004c50; }
QPushButton#primary:disabled { background: #e0e9ea; color: #5c7178; }
QPushButton#stop { background: #c72b3b; border: 1px solid #a23142; color: #ffffff; font-weight: 700; }
QPushButton#stop:hover:enabled { background: #972d40; }
QPushButton#stop:pressed:enabled { background: #7e2435; }
QPushButton#stop:disabled { background: #f5e9ea; color: #91686f; border-color: #e6cbd0; }
QPushButton#plotZoom { background: #edf4f6; border: 0; font-size: 12px; padding: 0; color: #175b70; }
QPushButton#plotZoom:hover { background: #c9e6e7; }
QSplitter::handle:hover { background: #70bdb5; }
QPushButton#check { background: #fff; padding: 4px 8px; border: none; border-bottom: 1px solid #e5edf3; text-align: left; }
QPushButton#check:hover { color: #006b65; background: #eff9f6; }
QPushButton#task { font-size: 14px; background: white; border: none; text-align: left; font-weight: 500; padding: 5px 13px; }
QPushButton#task:hover { background: #f1f8fa; }
QPushButton#task:checked { background: #ddf4ee; color: #006b65; font-weight: 600; border-left: 3px solid #007b74; }
QPushButton#nav { background: white; font-size: 15px; font-weight: 600; padding: 10px 14px; border: 0; border-radius: 0; }
QPushButton#nav:checked { color: #006b65; border-bottom: 3px solid #007b74; }
QPushButton#link { color: #225272; border: 0; padding: 4px 7px; background: transparent; }
QPushButton#link:hover, QPushButton#nav:hover, QPushButton:checked { background: #def4ef; color: #006b65; }
QFrame#paper { background: white; border: 1px solid #d7e0e9; border-radius: 6px; }
QLabel#warning { background: #fff2d7; color: #834800; padding: 7px; border-radius: 5px; }
QLabel#analysisValue { color: #006d69; font: bold 17px "Consolas"; padding-bottom: 1px; }
QLabel#metric { color: #15283b; font-family: Consolas; font-size: 24px; font-weight: 600; }
QLabel#diagValue { background: white; }
QLabel#metricName { font-size: 13px; color: #4a6379; }
QSplitter::handle { background: #f1f4f8; }
QTabBar::tab { color: #486177; border-top-left-radius: 7px; border-top-right-radius: 7px; padding: 8px 17px; background: #e6edf1; margin-right: 3px; }
QTabBar::tab:selected { color: #005f64; background: #ffffff; border-bottom: 2px solid #007b74; }
QHeaderView::section { background: #eaf1f5; color: #324b60; padding: 5px 8px; border: 0; }
QTableWidget::item { padding-left: 7px; }
QTableWidget {
    color: #15283b; background: #ffffff; alternate-background-color: #f5f8fa;
    gridline-color: #d6e1e7; selection-color: #ffffff; selection-background-color: #1c6775;
}
QMenu, QComboBox QAbstractItemView { background: #ffffff; gridline-color: #d6e1e7; }
QMenu::item:selected { color: white; background: #1c6775; }
QProgressBar { border: 1px solid #b9c8d2; border-radius: 4px; background: #ffffff; text-align: center; }
QProgressBar::chunk { background: #19817f; }
QScrollBar:vertical { width: 9px; background: #ecf1f4; border: 0; }
QScrollBar::handle:vertical { background: #a6b9c4; margin: 1px; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #8099a7; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


def set_alert(label, active):
    if bool(label.property("alert")) != active:
        label.setProperty("alert", active)
        label.style().unpolish(label)
        label.style().polish(label)


def style(app):
    QDir.setSearchPaths("studioicons", [str(Path(__file__).with_name("icons").resolve())])
    app.setStyle("Fusion")
    if "Microsoft YaHei UI" in QFontDatabase.families():
        app.setFont(QFont("Microsoft YaHei UI", 10))
    palette = app.style().standardPalette()
    for role, color in {
        QPalette.ColorRole.Window: "#f1f4f8", QPalette.ColorRole.Base: "#ffffff",
        QPalette.ColorRole.WindowText: "#15283b", QPalette.ColorRole.Text: "#15283b",
        QPalette.ColorRole.Highlight: "#1c6775", QPalette.ColorRole.HighlightedText: "#ffffff",
        QPalette.ColorRole.ToolTipBase: "#ffffff", QPalette.ColorRole.ToolTipText: "#15283b",
    }.items():
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(STYLES)
