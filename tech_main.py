"""Entry point for the Technician Health-Check app (read-only).

Run in development:   python tech_main.py
Build to an .exe:     pyinstaller packaging/technician.spec
"""
import sys

from PySide6.QtWidgets import QApplication

from app.ui.theme import apply_light_theme
from app.ui.tech_window import TechnicianWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Ground Station Health Check")
    app.setOrganizationName("GroundStation")
    apply_light_theme(app)

    window = TechnicianWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
