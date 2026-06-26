"""Shared visual styling for both apps (PySide6)."""
from __future__ import annotations

from PySide6.QtWidgets import QLabel, QFrame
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
QMainWindow, QWidget#root { background-color: #fafafa; }
QGroupBox { font-weight: bold; border: 1px solid #e0e0e0; border-radius: 4px;
            margin-top: 8px; padding-top: 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; }
QPushButton { border-radius: 4px; padding: 6px 14px; }
QComboBox { padding: 4px; min-height: 22px; }
QLineEdit { padding: 4px; border: 1px solid #bdbdbd; border-radius: 3px; }
QTableWidget { border: 1px solid #e0e0e0; }
"""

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
