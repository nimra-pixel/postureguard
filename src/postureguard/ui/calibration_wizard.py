"""Calibration wizard (PyQt6 dialog).

Walks the user through a 5-second capture of their good sitting posture, then
derives and saves personalized thresholds. Runs its own short-lived camera loop
on a QThread so the main monitoring worker isn't disturbed.
"""
from __future__ import annotations

import time

import cv2
import numpy as np
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QProgressBar,
)

from ..config import AppConfig, CALIBRATION_PATH
from ..core.analyzer import PostureAnalyzer
from ..core.pose_estimator import PoseEstimator
from ..core.calibration import Calibrator, save_thresholds, MIN_SAMPLES


CAPTURE_SECONDS = 5.0


class _CaptureWorker(QThread):
    frame_ready = pyqtSignal(np.ndarray)
    sample_ready = pyqtSignal(object)      # metrics dict or None
    person_state = pyqtSignal(bool)
    error = pyqtSignal(str)

    def __init__(self, cfg: AppConfig):
        super().__init__()
        self.cfg = cfg
        self._running = False

    def stop(self):
        self._running = False

    def run(self):
        mon = self.cfg.monitor
        try:
            estimator = PoseEstimator(mon)
        except Exception as e:
            self.error.emit(f"Pose engine failed: {e}")
            return
        analyzer = PostureAnalyzer(self.cfg.thresholds, self.cfg.sensitivity)

        cap = cv2.VideoCapture(mon.cam_index)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, mon.cam_width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, mon.cam_height)
        if not cap.isOpened():
            self.error.emit(f"Cannot open camera {mon.cam_index}")
            return

        self._running = True
        try:
            while self._running:
                ok, frame = cap.read()
                if not ok:
                    self.error.emit("Camera read failed.")
                    break
                frame = cv2.flip(frame, 1)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                landmarks = estimator.estimate(rgb)
                result = analyzer.analyze(landmarks)

                # draw skeleton
                try:
                    import mediapipe as mp
                    if estimator.last_landmarks is not None:
                        mp.solutions.drawing_utils.draw_landmarks(
                            frame, estimator.last_landmarks,
                            mp.solutions.pose.POSE_CONNECTIONS)
                except Exception:
                    pass

                present = result.label.value != "no_person"
                self.person_state.emit(present)
                self.sample_ready.emit(result.metrics if present else None)
                self.frame_ready.emit(frame)
                self.msleep(20)
        finally:
            cap.release()
            estimator.close()


class CalibrationWizard(QDialog):
    """Modal wizard. On success, self.result_thresholds holds the new
    PostureThresholds and they are saved to disk."""

    def __init__(self, cfg: AppConfig, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.result_thresholds = None
        self.calibrator = Calibrator()
        self._capturing = False
        self._capture_start = 0.0

        self.setWindowTitle("Calibrate your posture")
        self.setModal(True)
        self.resize(640, 620)

        root = QVBoxLayout(self)

        self.instruction = QLabel(
            "Sit the way you want to sit — upright, relaxed, shoulders level, "
            "eyes forward. When you're ready, press Start and hold that "
            "position for 5 seconds.")
        self.instruction.setWordWrap(True)
        self.instruction.setStyleSheet("font-size:15px;")
        root.addWidget(self.instruction)

        self.video = QLabel("Camera")
        self.video.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.video.setMinimumSize(560, 420)
        self.video.setStyleSheet(
            "background:#1c1c1e; color:#888; border-radius:10px;")
        root.addWidget(self.video, 1)

        self.status = QLabel("Position yourself in view.")
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setStyleSheet("font-size:14px; color:#888;")
        root.addWidget(self.status)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        root.addWidget(self.progress)

        btn_row = QHBoxLayout()
        self.start_btn = QPushButton("Start")
        self.start_btn.setEnabled(False)
        self.start_btn.setMinimumHeight(40)
        self.start_btn.clicked.connect(self._begin_capture)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setMinimumHeight(40)
        self.cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.start_btn)
        root.addLayout(btn_row)

        # start preview worker
        self.worker = _CaptureWorker(cfg)
        self.worker.frame_ready.connect(self._on_frame)
        self.worker.sample_ready.connect(self._on_sample)
        self.worker.person_state.connect(self._on_person)
        self.worker.error.connect(self._on_error)
        self.worker.start()

    # ---- slots ---- #
    def _on_frame(self, frame: np.ndarray):
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        img = QImage(rgb.data, w, h, ch * w, QImage.Format.Format_RGB888)
        self.video.setPixmap(QPixmap.fromImage(img).scaled(
            self.video.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))

    def _on_person(self, present: bool):
        if not self._capturing:
            self.start_btn.setEnabled(present)
            self.status.setText(
                "Ready — press Start." if present
                else "Position yourself in view.")

    def _on_sample(self, metrics):
        if not self._capturing:
            return
        self.calibrator.add_sample(metrics)
        elapsed = time.time() - self._capture_start
        pct = min(100, int(100 * elapsed / CAPTURE_SECONDS))
        self.progress.setValue(pct)
        remaining = max(0, CAPTURE_SECONDS - elapsed)
        self.status.setText(
            f"Hold still… {remaining:0.1f}s  ({self.calibrator.count} samples)")
        if elapsed >= CAPTURE_SECONDS:
            self._finish_capture()

    def _on_error(self, msg: str):
        self.status.setText("Error: " + msg)
        self.status.setStyleSheet("font-size:14px; color:#d33;")
        self.start_btn.setEnabled(False)

    # ---- capture flow ---- #
    def _begin_capture(self):
        self.calibrator.reset()
        self._capturing = True
        self._capture_start = time.time()
        self.start_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)
        self.instruction.setText("Capturing… keep holding your good posture.")

    def _finish_capture(self):
        self._capturing = False
        if not self.calibrator.ready:
            self.status.setText(
                f"Not enough good samples ({self.calibrator.count}/"
                f"{MIN_SAMPLES}). Try again in better lighting.")
            self.start_btn.setEnabled(True)
            self.cancel_btn.setEnabled(True)
            self.progress.setValue(0)
            return
        self.result_thresholds = self.calibrator.compute()
        save_thresholds(self.result_thresholds, CALIBRATION_PATH)
        base = self.calibrator.baseline_summary()
        self.status.setStyleSheet("font-size:14px; color:#28a745;")
        self.status.setText(
            f"Calibrated! Baseline neck angle {base['neck_angle']}°. "
            "Thresholds saved.")
        self.start_btn.setText("Done")
        self.start_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.start_btn.clicked.disconnect()
        self.start_btn.clicked.connect(self.accept)

    # ---- teardown ---- #
    def closeEvent(self, e):
        self._teardown()
        super().closeEvent(e)

    def reject(self):
        self._teardown()
        super().reject()

    def accept(self):
        self._teardown()
        super().accept()

    def _teardown(self):
        if getattr(self, "worker", None):
            self.worker.stop()
            self.worker.wait(1500)
            self.worker = None
