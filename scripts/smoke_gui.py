"""Offscreen smoke test for the GUIs — no display required.

Constructs each window under Qt's 'offscreen' platform and renders a sample
report, so PySide6 API mistakes are caught in CI / on a headless machine
without a monitor. Run via:  make smoke

Exit code 0 = the GUI code constructs and renders cleanly.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# Force offscreen rendering and an isolated app home before Qt / app imports.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_tmp_home = tempfile.mkdtemp(prefix="gshc_smoke_")
os.environ["GSHC_HOME"] = _tmp_home

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.core.models import PrecheckReport, CheckCategory  # noqa: E402
from app.core.result import make_pass, make_fail, make_warning, make_skipped  # noqa: E402


def main() -> int:
    app = QApplication(sys.argv)

    from app.ui.theme import apply_light_theme
    apply_light_theme(app)

    from app.ui.tech_window import TechnicianWindow
    w = TechnicianWindow()
    w.show()

    category = CheckCategory(name="Network Interfaces", results=[
        make_pass("a", "Network Interfaces", "Adapter — Found", actual="Ethernet 1"),
        make_fail("b", "Network Interfaces", "Adapter — Wrong IP",
                  expected="192.168.1.100/24", actual="192.168.1.5/24", details="Fix the static IP."),
        make_warning("c", "Network Interfaces", "Optional adapter missing", details="Non-blocking."),
        make_skipped("d", "Network Interfaces", "Dependent ping skipped", details="Interface failed."),
    ])
    report = PrecheckReport(profile_id="copter", profile_name="Copter", categories=[category])
    w._on_done(report)

    assert w._status_label.text() == "NOT READY", w._status_label.text()
    assert w._results_layout.count() >= 5

    print(f"SMOKE OK: TechnicianWindow renders under PySide6 "
          f"{__import__('PySide6').__version__} (overall={w._status_label.text()})")
    app.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
