"""Technician health-check window (PySide6) — strictly read-only.

This window can do exactly three things, none of which change any machine
setting:

  * Run Check     — read adapters/IPs, ping devices, hash files; show a verdict.
  * Import Bundle — install a .gsbundle the developer handed over, into the
                    app's own per-user store (never anywhere else).
  * (re)load      — show which bundle is active.

It imports nothing from the bundle-builder or any settings-changing code. The
heavy lifting lives in app.engine / app.bundle, which are unit-tested headless.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QScrollArea, QFrame, QMessageBox, QFileDialog,
)
from PySide6.QtCore import Qt, QThread, Signal

from app.core.models import CheckResult, PrecheckReport, OverallStatus
from app.core.appstore import bundle_store_dir, ensure_home
from app.bundle.manifest import BundleManifest, FrameDef, load_manifest
from app.bundle.reader import import_bundle, verify_bundle
from app.engine.checks import run_frame_check
from app.ui.theme import (
    APP_STYLESHEET, PRIMARY_BUTTON, SECONDARY_BUTTON, OVERALL_COLORS, OVERALL_BG,
    status_badge, section_header, horizontal_line,
)


class CheckWorker(QThread):
    finished = Signal(object)   # PrecheckReport
    failed = Signal(str)

    def __init__(self, frame: FrameDef, bundle_dir: Path):
        super().__init__()
        self._frame = frame
        self._bundle_dir = bundle_dir

    def run(self):
        try:
            report = run_frame_check(self._frame, self._bundle_dir)
            self.finished.emit(report)
        except Exception as e:  # never let the worker crash the UI
            self.failed.emit(str(e))


class ResultRow(QFrame):
    def __init__(self, result: CheckResult, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet(
            "QFrame { background-color: #ffffff; border: 1px solid #e0e0e0; border-radius: 3px; }"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)

        layout.addWidget(status_badge(result.status), 0, Qt.AlignmentFlag.AlignTop)

        info = QVBoxLayout()
        title = QLabel(result.title)
        title.setStyleSheet("font-weight: bold; border: none;")
        info.addWidget(title)

        if result.expected or result.actual:
            row = QHBoxLayout()
            if result.expected:
                row.addWidget(QLabel(f"Expected: {result.expected}"))
            if result.actual:
                row.addWidget(QLabel(f"Actual: {result.actual}"))
            row.addStretch()
            info.addLayout(row)

        if result.details:
            det = QLabel(result.details)
            det.setStyleSheet("color: #555; font-size: 11px; border: none;")
            det.setWordWrap(True)
            info.addWidget(det)

        layout.addLayout(info, 1)


class TechnicianWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        ensure_home()
        self._manifest: Optional[BundleManifest] = None
        self._worker: Optional[CheckWorker] = None

        self.setWindowTitle("Ground Station — Health Check")
        self.resize(880, 660)
        self.setMinimumSize(720, 520)
        self.setStyleSheet(APP_STYLESHEET)

        self._build_ui()
        self._load_bundle()

    # -- UI construction -------------------------------------------------- #
    def _build_ui(self):
        root = QWidget()
        root.setObjectName("root")
        main = QVBoxLayout(root)
        main.setContentsMargins(16, 16, 16, 16)
        main.setSpacing(10)

        self._bundle_label = QLabel("Bundle: —")
        self._bundle_label.setStyleSheet("color: #555;")
        import_btn = QPushButton("Import Bundle…")
        import_btn.setStyleSheet(SECONDARY_BUTTON)
        import_btn.clicked.connect(self._on_import)

        top = QHBoxLayout()
        top.addWidget(self._bundle_label)
        top.addStretch()
        top.addWidget(import_btn)
        main.addLayout(top)
        main.addWidget(horizontal_line())

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Airframe:"))
        self._frame_combo = QComboBox()
        self._frame_combo.setMinimumWidth(220)
        controls.addWidget(self._frame_combo)
        controls.addStretch()
        self._run_btn = QPushButton("Run Check")
        self._run_btn.setStyleSheet(PRIMARY_BUTTON)
        self._run_btn.clicked.connect(self._on_run)
        controls.addWidget(self._run_btn)
        main.addLayout(controls)

        status_row = QHBoxLayout()
        status_row.addWidget(QLabel("Overall Status:"))
        self._status_label = QLabel("—")
        self._status_label.setStyleSheet("font-size: 14px; font-weight: bold; padding: 4px 12px;")
        status_row.addWidget(self._status_label)
        status_row.addStretch()
        main.addLayout(status_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._results_host = QWidget()
        self._results_layout = QVBoxLayout(self._results_host)
        self._results_layout.setSpacing(4)
        self._results_layout.addStretch()
        scroll.setWidget(self._results_host)
        main.addWidget(scroll, 1)

        self.setCentralWidget(root)

    # -- Bundle loading --------------------------------------------------- #
    def _load_bundle(self):
        store = bundle_store_dir()
        self._frame_combo.clear()
        self._manifest = None

        verification = verify_bundle(store) if (store / "manifest.json").exists() else None
        if verification is None:
            self._bundle_label.setText("Bundle: none imported — use “Import Bundle…”")
            self._run_btn.setEnabled(False)
            return
        if not verification.ok:
            self._bundle_label.setText("Bundle: INVALID — re-import (see details on import)")
            self._run_btn.setEnabled(False)
            return

        self._manifest = verification.manifest
        for frame in self._manifest.frames:
            self._frame_combo.addItem(frame.display_name, frame.id)
        has_frames = self._frame_combo.count() > 0
        self._run_btn.setEnabled(has_frames)
        self._bundle_label.setText(
            f"Bundle: v{self._manifest.version}  |  built {self._manifest.created_at}"
            f"  |  {self._frame_combo.count()} airframe(s)"
        )

    def _current_frame(self) -> Optional[FrameDef]:
        if not self._manifest:
            return None
        return self._manifest.frame(self._frame_combo.currentData())

    # -- Actions ---------------------------------------------------------- #
    def _on_import(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select bundle file", "", "Ground Station bundle (*.gsbundle);;All files (*)"
        )
        if not path:
            return
        result = import_bundle(Path(path), bundle_store_dir())
        if result.ok:
            QMessageBox.information(self, "Bundle Imported",
                                    "The configuration bundle was imported and verified.")
            self._clear_results()
            self._load_bundle()
        else:
            QMessageBox.critical(self, "Import Failed",
                                 f"The bundle could not be imported.\n\n{result.error}")

    def _on_run(self):
        frame = self._current_frame()
        if not frame:
            return
        self._run_btn.setEnabled(False)
        self._clear_results()
        self._set_status("Running…", running=True)

        self._worker = CheckWorker(frame, bundle_store_dir())
        self._worker.finished.connect(self._on_done)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _on_done(self, report: PrecheckReport):
        self._run_btn.setEnabled(True)
        overall = report.overall_status
        color = OVERALL_COLORS[overall]
        bg = OVERALL_BG[overall]
        self._status_label.setText(overall.value)
        self._status_label.setStyleSheet(
            f"color: {color}; background-color: {bg}; border: 2px solid {color};"
            " font-size: 14px; font-weight: bold; padding: 4px 16px; border-radius: 4px;"
        )
        for category in report.categories:
            self._results_layout.insertWidget(self._results_layout.count() - 1,
                                              section_header(category.name))
            for result in category.results:
                self._results_layout.insertWidget(self._results_layout.count() - 1,
                                                  ResultRow(result))

    def _on_failed(self, message: str):
        self._run_btn.setEnabled(True)
        self._set_status("Error")
        QMessageBox.critical(self, "Check Error", f"The check could not run:\n{message}")

    # -- Helpers ---------------------------------------------------------- #
    def _set_status(self, text: str, running: bool = False):
        self._status_label.setText(text)
        self._status_label.setStyleSheet(
            "font-size: 14px; font-weight: bold; padding: 4px 12px;"
            + (" color: #1565c0;" if running else "")
        )

    def _clear_results(self):
        while self._results_layout.count() > 1:
            item = self._results_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        self._set_status("—")
