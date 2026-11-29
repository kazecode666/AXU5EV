"""Studio palette and native widget styling."""

from pathlib import Path

from PySide6.QtCore import QDir
from PySide6.QtGui import QFont, QFontDatabase

STYLES = """
QWidget { color: #e4edf6; font-size: 13px; }
QMainWindow, QTabWidget::pane, QScrollArea, QScrollArea > QWidget > QWidget { background: #0f1823; }
QTabWidget::pane, QScrollArea { border: 0; }
QFrame#connection { background: #172633; border: 1px solid #304252; border-radius: 9px; }
QFrame#waveform { background: #182837; border: 1px solid #2c4152; border-radius: 11px; }
QLabel#demo { color: #efd3a0; background: #3b3429; padding: 4px 9px; border-radius: 6px; font-weight: 600; }
QLabel#title { font-size: 21px; font-weight: 700; }
QLabel#muted, QLabel#detail { color: #a8bccc; }
QLabel#badge { padding: 4px 10px; color: #efc589; background: #372e27; border-radius: 5px; }
QLabel#badge[online="true"] { color: #74ead8; background: #153934; }
QLabel#response { color: #b7eadc; padding: 6px 0; }
QGroupBox { background: #152331; border: 1px solid #2b3e50; border-radius: 9px;
            margin-top: 9px; padding: 8px 8px 6px 8px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 6px; color: #9bd9d6; }
QPushButton, QToolButton, QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit, QPlainTextEdit {
    background: #1c2d3d; border: 1px solid #3a5063; border-radius: 8px; padding: 5px 9px;
}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus { border-color: #73c8c1; }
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
QCheckBox::indicator { width: 14px; height: 14px; background: #1c2d3d; border: 1px solid #6e8696; border-radius: 4px; }
QCheckBox::indicator:hover, QCheckBox::indicator:focus { border-color: #97dcd4; }
QCheckBox::indicator:checked { image: url(studioicons:check.svg); background: #71d5c4; border-color: #71d5c4; }
QCheckBox::indicator:disabled { background-color: #364957; border-color: #536572; }
QPushButton:hover, QToolButton:hover { background: #294152; }
QPushButton:pressed, QToolButton:pressed { background: #355366; }
QPushButton:disabled, QToolButton:disabled, QComboBox:disabled, QLineEdit:disabled,
QSpinBox:disabled, QDoubleSpinBox:disabled {
    color: #91a0ae; background: #16212c; border-color: #2c3947;
}
QPushButton#primary { background: #57d5c0; color: #0c2423; font-weight: 700; }
QPushButton#primary:disabled { background: #273f40; color: #9baaaa; }
QPushButton#stop { background: #982e3c; border: 1px solid #cf5a64; color: #fff3f4; font-weight: 700; }
QPushButton#stop:disabled { background: #3c292d; color: #a78589; border-color: #553338; }
QTabBar::tab { color: #a8bccc; border-top-left-radius: 7px; border-top-right-radius: 7px; padding: 8px 17px; background: #162331; margin-right: 3px; }
QTabBar::tab:selected { color: #89ebdd; background: #1b3440; border-bottom: 2px solid #57d5c0; }
QHeaderView::section { background: #213445; color: #c5dcea; padding: 5px 8px; border: 0; }
QTableWidget::item { padding-left: 7px; }
QTableWidget {
    color: #e4edf6; background: #152331; alternate-background-color: #1b2c3b;
    gridline-color: #2b3e50; selection-color: #f5fffd; selection-background-color: #346165;
}
QMenu, QComboBox QAbstractItemView { background: #152331; gridline-color: #2b3e50; }
QMenu::item:selected { background: #346165; }
QProgressBar { border: 1px solid #395064; border-radius: 4px; background: #152331; text-align: center; }
QProgressBar::chunk { background: #287f77; }
QScrollBar:vertical { width: 9px; background: #111e29; border: 0; }
QScrollBar::handle:vertical { background: #435d70; margin: 1px; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #668396; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


def style(app):
    QDir.setSearchPaths("studioicons", [str(Path(__file__).with_name("icons").resolve())])
    app.setStyle("Fusion")
    if "Microsoft YaHei UI" in QFontDatabase.families():
        app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setStyleSheet(STYLES)
