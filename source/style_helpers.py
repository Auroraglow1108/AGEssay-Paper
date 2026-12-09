"""Shared widgets and the original three appearance modes."""
import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from theme import STYLE


def label(text="", kind=None):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(True)
    if kind:
        widget.setObjectName(kind)
    return widget


def button(text, action, primary=False):
    widget = QPushButton(text)
    widget.clicked.connect(action)
    if primary:
        widget.setObjectName("primary")
    return widget


def card():
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(22, 20, 22, 20)
    layout.setSpacing(13)
    return frame, layout


class Page(QScrollArea):
    def __init__(self, title, subtitle):
        super().__init__()
        self.setWidgetResizable(True)
        content = QWidget()
        self.setWidget(content)
        self.box = QVBoxLayout(content)
        self.box.setContentsMargins(36, 30, 36, 30)
        self.box.setSpacing(16)
        self.box.addWidget(label(title, "heading"))
        self.box.addWidget(label(subtitle, "muted"))


CONTRAST = {
    "#101113": "#000000", "#0b0c0e": "#050505", "#181a1e": "#121212",
    "#2a2d33": "#676767", "#979ba5": "#c6c6c6",
}
PAPER = {
    "#101113": "#fafafa", "#f4f4f5": "#17191d", "#0b0c0e": "#f1f2f4",
    "#24262b": "#e3e5e9", "#979ba5": "#656b75", "#181a1e": "#ffffff",
    "#2a2d33": "#dce0e6", "#202227": "#ffffff", "#35383f": "#c5cbd3",
    "#2c2f35": "#eceff3", "#676b75": "#777e89", "#383b43": "#e1e5eb",
    "#666b75": "#969ca5", "#1b1d21": "#edf0f3", "#25272c": "#dce0e5",
    "#f0f0f2": "#17191d", "#fff": "#30343a", "#999ea8": "#636a75",
    "#1b1d22": "#e9ecf0", "#15171b": "#ffffff", "#33363d": "#cdd2d9",
    "#4a4e58": "#cad4e3", "#9096a1": "#777f8b", "#363a43": "#dce3ed",
    "#30333a": "#d9dfe6", "#a9adb6": "#666d77", "#292c33": "#e3e8ef",
    "#262930": "#e1e5eb", "#343842": "#dde5f0", "#1b1e23": "#f5f6f8",
    "#24272e": "#eef0f4", "#b3b8c3": "#454d59", "#14161a": "#edf0f3",
    "#454a54": "#b5bdc9", "#23262d": "#e6eaf0", "#c1c6d0": "#555f70",
    "#2c3039": "#ffffff", "#666": "#a7afbb", "#142820": "#ecfdf5", "#6ee7b7": "#047857",
}


def apply_theme(theme):
    colors = {"contrast": CONTRAST, "paper": PAPER}.get(theme, {})
    style = re.sub(r"#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3}", lambda match: colors.get(match[0], match[0]), STYLE)
    if theme == "paper":
        style += (
            "QPushButton#primary{color:white;}"
            "QPushButton#nav:checked,QTabBar::tab:selected,QToolTip,QTableWidget::item:selected{color:#17191d;}"
            "QTableWidget{selection-color:#17191d;}"
        )
    QApplication.instance().setStyleSheet(style)
