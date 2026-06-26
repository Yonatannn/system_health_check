"""Shared visual styling for both apps (PySide6)."""
from __future__ import annotations

from PySide6.QtWidgets import QLabel, QFrame, QApplication
from PySide6.QtGui import QPalette, QColor
from PySide6.QtCore import Qt

from app.core.models import CheckStatus, OverallStatus

STATUS_COLORS = {
    CheckStatus.PASS: "#2e7d32",
    CheckStatus.WARNING: "#e65100",
    CheckStatus.FAIL: "#c62828",
    CheckStatus.SKIPPED: "#757575",
}

OVERALL_COLORS = {
    OverallStatus.READY: "#2e7d32",
    OverallStatus.READY_WITH_WARNINGS: "#e65100",
    OverallStatus.NOT_READY: "#c62828",
}

OVERALL_BG = {
    OverallStatus.READY: "#e8f5e9",
    OverallStatus.READY_WITH_WARNINGS: "#fff3e0",
    OverallStatus.NOT_READY: "#ffebee",
}

APP_STYLESHEET = """
QMainWindow, QDialog, QWidget#root { background-color: #fafafa; }
QLabel { color: #212121; background: transparent; }
QGroupBox { font-weight: bold; color: #212121; border: 1px solid #e0e0e0;
            border-radius: 4px; margin-top: 8px; padding-top: 10px;
            background-color: #ffffff; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; }
QPushButton { border-radius: 4px; padding: 6px 14px; }
QComboBox { padding: 4px; min-height: 22px; color: #212121;
            background-color: #ffffff; border: 1px solid #bdbdbd; border-radius: 3px; }
QComboBox QAbstractItemView { color: #212121; background-color: #ffffff;
            selection-background-color: #1565c0; selection-color: #ffffff; }
QLineEdit { padding: 4px; color: #212121; background-color: #ffffff;
            border: 1px solid #bdbdbd; border-radius: 3px; }
QTableWidget { border: 1px solid #e0e0e0; background-color: #ffffff; color: #212121; }
QScrollArea { background-color: #fafafa; border: none; }
QScrollArea > QWidget > QWidget { background-color: #fafafa; }
QPlainTextEdit, QTextEdit { background-color: #ffffff; color: #212121;
            border: 1px solid #e0e0e0; }
"""


def apply_light_theme(app: QApplication) -> None:
    """Pin the app to a consistent light theme, independent of the OS appearance.

    Without this, macOS dark mode (or a dark Windows theme) makes the
    hard-coded light styling unreadable — light text on light panels, and an
    unstyled results area falling back to system black. Forcing the Fusion
    style + an explicit light palette guarantees the same legible look on every
    machine, dark mode or not.
    """
    app.setStyle("Fusion")
    role = QPalette.ColorRole
    group = QPalette.ColorGroup
    pal = QPalette()
    pal.setColor(role.Window, QColor("#fafafa"))
    pal.setColor(role.WindowText, QColor("#212121"))
    pal.setColor(role.Base, QColor("#ffffff"))
    pal.setColor(role.AlternateBase, QColor("#f0f0f0"))
    pal.setColor(role.Text, QColor("#212121"))
    pal.setColor(role.Button, QColor("#f0f0f0"))
    pal.setColor(role.ButtonText, QColor("#212121"))
    pal.setColor(role.ToolTipBase, QColor("#ffffff"))
    pal.setColor(role.ToolTipText, QColor("#212121"))
    pal.setColor(role.PlaceholderText, QColor("#9e9e9e"))
    pal.setColor(role.Highlight, QColor("#1565c0"))
    pal.setColor(role.HighlightedText, QColor("#ffffff"))
    for r in (role.Text, role.WindowText, role.ButtonText):
        pal.setColor(group.Disabled, r, QColor("#9e9e9e"))
    app.setPalette(pal)
    app.setStyleSheet(APP_STYLESHEET)

PRIMARY_BUTTON = (
    "QPushButton { background-color: #1565c0; color: white; padding: 8px 18px;"
    " border-radius: 4px; font-weight: bold; font-size: 13px; }"
    "QPushButton:hover { background-color: #1976d2; }"
    "QPushButton:disabled { background-color: #bdbdbd; }"
)

SECONDARY_BUTTON = (
    "QPushButton { background-color: #37474f; color: white; padding: 8px 16px;"
    " border-radius: 4px; font-weight: bold; }"
    "QPushButton:hover { background-color: #455a64; }"
)


def status_badge(status: CheckStatus) -> QLabel:
    label = QLabel(status.value)
    color = STATUS_COLORS.get(status, "#757575")
    label.setStyleSheet(
        f"color: white; background-color: {color}; padding: 2px 8px;"
        " border-radius: 3px; font-weight: bold; font-size: 11px;"
    )
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setFixedWidth(80)
    return label


def section_header(text: str) -> QLabel:
    label = QLabel(text)
    font = label.font()
    font.setBold(True)
    font.setPointSize(10)
    label.setFont(font)
    label.setStyleSheet("color: #1565c0; padding-top: 6px; padding-bottom: 2px;")
    return label


def horizontal_line() -> QFrame:
    line = QFrame()
    line.setFrameShape(QFrame.Shape.HLine)
    line.setFrameShadow(QFrame.Shadow.Sunken)
    return line
