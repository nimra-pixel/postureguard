"""PostureGuard main window (PyQt6).

Tabs:
  - Monitor: live camera view, current status, live score, start/pause.
  - Report:  today's stats + 7-day trend chart and summary.
  - Settings: sensitivity, alert timing, camera index, privacy.

Runs the camera work on a background QThread (MonitorWorker).
"""
from __future__ import annotations

from datetime import date

import cv2
import numpy as np
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QImage, QPixmap, QAction, QIcon
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QTabWidget, QSlider, QSpinBox, QCheckBox, QGroupBox, QFormLayout,
    QSystemTrayIcon, QMenu, QGridLayout,
)

from ..config import AppConfig, DB_PATH, APP_NAME, CALIBRATION_PATH
from ..data.database import Database
from ..core.session import EventType
from ..core.calibration import load_thresholds
from .monitor_worker import MonitorWorker
from .calibration_wizard import CalibrationWizard
from .notifier import Notifier
from . import report_widget


class MainWindow(QMainWindow):
    def __init__(self, cfg: AppConfig):
        super().__init__()
        self.cfg = cfg
        self.db = Database(DB_PATH)
        self.worker: MonitorWorker | None = None
        self._score = 100

        # Load personalized thresholds if the user has calibrated before.
        saved = load_thresholds(CALIBRATION_PATH)
        self._is_calibrated = saved is not None
        if saved is not None:
            self.cfg.thresholds = saved

        self.setWindowTitle(APP_NAME)
        self.resize(960, 680)

        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        self._build_monitor_tab()
        self._build_report_tab()
        self._build_settings_tab()

        self._setup_tray()
        self.notifier = Notifier(self.tray)

        # periodic DB flush of accumulated seconds
        self._pending_good = 0.0
        self._pending_bad = 0.0
        self._flush_timer = QTimer(self)
        self._flush_timer.timeout.connect(self._flush_stats)
        self._flush_timer.start(15000)  # every 15s

    # ---------------- Monitor tab ---------------- #
    def _build_monitor_tab(self):
        w = QWidget()
        root = QVBoxLayout(w)

        self.video_label = QLabel("Camera preview")
        self.video_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.video_label.setMinimumSize(640, 480)
        self.video_label.setStyleSheet(
            "background:#1c1c1e; color:#888; border-radius:10px;")
        root.addWidget(self.video_label, 1)

        # status row
        row = QHBoxLayout()
        self.status_label = QLabel("Idle")
        self.status_label.setStyleSheet("font-size:18px; font-weight:600;")
        self.score_label = QLabel("Score: 100")
        self.score_label.setStyleSheet("font-size:18px; font-weight:600;")
        row.addWidget(self.status_label)
        row.addStretch()
        row.addWidget(self.score_label)
        root.addLayout(row)

        # controls
        ctrl = QHBoxLayout()
        self.start_btn = QPushButton("▶ Start Monitoring")
        self.pause_btn = QPushButton("⏸ Pause")
        self.calibrate_btn = QPushButton("🎯 Calibrate")
        self.pause_btn.setEnabled(False)
        self.start_btn.clicked.connect(self._toggle_start)
        self.pause_btn.clicked.connect(self._toggle_pause)
        self.calibrate_btn.clicked.connect(self._open_calibration)
        for b in (self.start_btn, self.pause_btn, self.calibrate_btn):
            b.setMinimumHeight(40)
            ctrl.addWidget(b)
        root.addLayout(ctrl)

        # calibration status line
        self.calib_label = QLabel()
        self.calib_label.setStyleSheet("color:#888; font-size:12px;")
        self._update_calib_label()
        root.addWidget(self.calib_label)

        self.tabs.addTab(w, "Monitor")

    # ---------------- Report tab ---------------- #
    def _build_report_tab(self):
        self.report = report_widget.ReportWidget(self.db)
        self.tabs.addTab(self.report, "Report")

    # ---------------- Settings tab ---------------- #
    def _build_settings_tab(self):
        w = QWidget()
        form = QFormLayout(w)

        self.sens_slider = QSlider(Qt.Orientation.Horizontal)
        self.sens_slider.setRange(50, 150)   # 0.5x .. 1.5x
        self.sens_slider.setValue(int(self.cfg.sensitivity * 100))
        self.sens_slider.valueChanged.connect(self._on_sensitivity)
        self.sens_readout = QLabel(f"{self.cfg.sensitivity:.2f}×")
        srow = QHBoxLayout(); srow.addWidget(self.sens_slider); srow.addWidget(self.sens_readout)
        sw = QWidget(); sw.setLayout(srow)
        form.addRow("Sensitivity", sw)

        self.hold_spin = QSpinBox(); self.hold_spin.setRange(2, 60)
        self.hold_spin.setValue(int(self.cfg.monitor.bad_posture_hold_sec))
        self.hold_spin.setSuffix(" s")
        self.hold_spin.valueChanged.connect(
            lambda v: setattr(self.cfg.monitor, "bad_posture_hold_sec", float(v)))
        form.addRow("Bad-posture hold before alert", self.hold_spin)

        self.cooldown_spin = QSpinBox(); self.cooldown_spin.setRange(15, 600)
        self.cooldown_spin.setValue(int(self.cfg.monitor.alert_cooldown_sec))
        self.cooldown_spin.setSuffix(" s")
        self.cooldown_spin.valueChanged.connect(
            lambda v: setattr(self.cfg.monitor, "alert_cooldown_sec", float(v)))
        form.addRow("Alert cooldown", self.cooldown_spin)

        self.break_spin = QSpinBox(); self.break_spin.setRange(10, 180)
        self.break_spin.setValue(int(self.cfg.monitor.break_reminder_sec // 60))
        self.break_spin.setSuffix(" min")
        self.break_spin.valueChanged.connect(
            lambda v: setattr(self.cfg.monitor, "break_reminder_sec", float(v * 60)))
        form.addRow("Break reminder after", self.break_spin)

        self.cam_spin = QSpinBox(); self.cam_spin.setRange(0, 5)
        self.cam_spin.setValue(self.cfg.monitor.cam_index)
        self.cam_spin.valueChanged.connect(
            lambda v: setattr(self.cfg.monitor, "cam_index", v))
        form.addRow("Camera index", self.cam_spin)

        self.privacy_check = QCheckBox("Process video locally only — never store frames")
        self.privacy_check.setChecked(True)
        self.privacy_check.setEnabled(False)  # always on; informational
        form.addRow("Privacy", self.privacy_check)

        self.tabs.addTab(w, "Settings")

    def _on_sensitivity(self, v):
        self.cfg.sensitivity = v / 100.0
        self.sens_readout.setText(f"{self.cfg.sensitivity:.2f}×")

    # ---------------- Calibration ---------------- #
    def _update_calib_label(self):
        if self._is_calibrated:
            self.calib_label.setText(
                "✅ Using your personalized posture baseline. "
                "Re-calibrate anytime.")
        else:
            self.calib_label.setText(
                "ℹ Using default thresholds. Click Calibrate for accuracy "
                "tuned to you.")

    def _open_calibration(self):
        # pause live monitoring so the two camera loops don't clash
        was_running = self.worker is not None
        if was_running:
            self.worker.set_paused(True)

        wizard = CalibrationWizard(self.cfg, self)
        accepted = wizard.exec()
        if accepted and wizard.result_thresholds is not None:
            self.cfg.thresholds = wizard.result_thresholds
            self._is_calibrated = True
            self._update_calib_label()
            # apply new thresholds immediately by restarting the worker
            if was_running:
                self._restart_worker()
                was_running = False  # already resumed via restart
        if was_running and self.worker is not None:
            self.worker.set_paused(False)

    def _restart_worker(self):
        if self.worker:
            self.worker.stop(); self.worker.wait(2000); self.worker = None
        self._start_worker()

    # ---------------- Tray ---------------- #
    def _setup_tray(self):
        self.tray = QSystemTrayIcon(self)
        self.tray.setIcon(self.style().standardIcon(
            self.style().StandardPixmap.SP_ComputerIcon))
        menu = QMenu()
        show_act = QAction("Show", self); show_act.triggered.connect(self.showNormal)
        quit_act = QAction("Quit", self); quit_act.triggered.connect(self.close)
        menu.addAction(show_act); menu.addAction(quit_act)
        self.tray.setContextMenu(menu)
        self.tray.setToolTip(APP_NAME)
        self.tray.show()

    # ---------------- Worker control ---------------- #
    def _start_worker(self):
        self.worker = MonitorWorker(self.cfg)
        self.worker.frame_ready.connect(self._on_frame)
        self.worker.result_ready.connect(self._on_result)
        self.worker.event_ready.connect(self._on_event)
        self.worker.stats_tick.connect(self._on_stats_tick)
        self.worker.error.connect(self._on_error)
        self.worker.start()
        self.start_btn.setText("■ Stop Monitoring")
        self.pause_btn.setEnabled(True)
        self.pause_btn.setText("⏸ Pause")
        self.status_label.setText("Monitoring…")

    def _toggle_start(self):
        if self.worker is None:
            self._start_worker()
        else:
            self.worker.stop(); self.worker.wait(2000)
            self.worker = None
            self.start_btn.setText("▶ Start Monitoring")
            self.pause_btn.setEnabled(False)
            self.pause_btn.setText("⏸ Pause")
            self.status_label.setText("Idle")

    def _toggle_pause(self):
        if not self.worker:
            return
        paused = self.pause_btn.text().startswith("⏸")
        self.worker.set_paused(paused)
        self.pause_btn.setText("▶ Resume" if paused else "⏸ Pause")

    # ---------------- Signal handlers ---------------- #
    def _on_frame(self, frame: np.ndarray):
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        img = QImage(rgb.data, w, h, ch * w, QImage.Format.Format_RGB888)
        pix = QPixmap.fromImage(img).scaled(
            self.video_label.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation)
        self.video_label.setPixmap(pix)

    def _on_result(self, result):
        if result is None:
            return
        if result.is_good:
            self.status_label.setText("✅ Good posture")
            self.status_label.setStyleSheet(
                "font-size:18px; font-weight:600; color:#28a745;")
        elif result.label.value == "no_person":
            self.status_label.setText("No person detected")
            self.status_label.setStyleSheet(
                "font-size:18px; font-weight:600; color:#888;")
        else:
            self.status_label.setText("⚠ " + result.label.value.replace("_", " ").title())
            self.status_label.setStyleSheet(
                "font-size:18px; font-weight:600; color:#e0603c;")

    def _on_event(self, event):
        titles = {
            EventType.BAD_POSTURE: "Posture alert",
            EventType.GOOD_PRAISE: "Nice work",
            EventType.BREAK: "Break time",
        }
        self.notifier.notify(titles.get(event.type, APP_NAME), event.message)
        kind = event.type.value
        label = event.label.value if event.label else None
        self.db.log_event(kind, label)

    def _on_stats_tick(self, good_delta: float, bad_delta: float):
        self._pending_good += good_delta
        self._pending_bad += bad_delta
        total = self._pending_good + self._pending_bad
        # live score from today's DB + pending
        today = self.db.day_stats()
        g = today["good_seconds"] + self._pending_good
        b = today["bad_seconds"] + self._pending_bad
        self._score = 100 if (g + b) < 1e-6 else round(100 * g / (g + b))
        self.score_label.setText(f"Score: {self._score}")

    def _flush_stats(self):
        if self._pending_good or self._pending_bad:
            self.db.add_seconds(self._pending_good, self._pending_bad)
            self._pending_good = self._pending_bad = 0.0
            self.report.refresh()

    def _on_error(self, msg: str):
        self.status_label.setText("Error: " + msg)
        self.status_label.setStyleSheet(
            "font-size:16px; font-weight:600; color:#d33;")

    # ---------------- Close ---------------- #
    def closeEvent(self, e):
        if self.worker:
            self.worker.stop(); self.worker.wait(2000)
        self._flush_stats()
        self.tray.hide()
        super().closeEvent(e)
