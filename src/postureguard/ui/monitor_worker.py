"""Background monitoring worker (runs on a QThread, never the UI thread).

Emits Qt signals with frames, posture results, and session events so the UI
stays responsive. All heavy work (camera read, pose inference) happens here.
"""
from __future__ import annotations

import time

import cv2
import numpy as np
from PyQt6.QtCore import QThread, pyqtSignal

from ..config import AppConfig
from ..core.analyzer import PostureAnalyzer, PostureResult
from ..core.pose_estimator import PoseEstimator
from ..core.session import SessionManager, SessionEvent, EventType


class MonitorWorker(QThread):
    frame_ready = pyqtSignal(np.ndarray)          # annotated BGR frame
    result_ready = pyqtSignal(object)             # PostureResult
    event_ready = pyqtSignal(object)              # SessionEvent
    stats_tick = pyqtSignal(float, float)         # good_sec, bad_sec (delta)
    error = pyqtSignal(str)

    def __init__(self, cfg: AppConfig):
        super().__init__()
        self.cfg = cfg
        self._running = False
        self._paused = False

    def stop(self):
        self._running = False

    def set_paused(self, paused: bool):
        self._paused = paused

    def run(self):
        mon = self.cfg.monitor
        try:
            estimator = PoseEstimator(mon)
        except Exception as e:  # mediapipe init failure
            self.error.emit(f"Pose engine failed to start: {e}")
            return

        analyzer = PostureAnalyzer(self.cfg.thresholds, self.cfg.sensitivity)
        session = SessionManager(mon)

        cap = cv2.VideoCapture(mon.cam_index)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, mon.cam_width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, mon.cam_height)
        if not cap.isOpened():
            self.error.emit(f"Cannot open camera index {mon.cam_index}")
            return

        self._running = True
        frame_no = 0
        last_good = session.stats.good_seconds
        last_bad = session.stats.bad_seconds

        try:
            while self._running:
                if self._paused:
                    self.msleep(100)
                    continue

                ok, frame = cap.read()
                if not ok:
                    self.error.emit("Camera read failed.")
                    break
                frame = cv2.flip(frame, 1)
                frame_no += 1

                result = None
                if frame_no % mon.process_every_n_frames == 0:
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    landmarks = estimator.estimate(rgb)
                    result = analyzer.analyze(landmarks)

                    now = time.time()
                    event = session.update(result, now)

                    # emit accumulated deltas for the DB writer
                    dg = session.stats.good_seconds - last_good
                    db = session.stats.bad_seconds - last_bad
                    if dg or db:
                        self.stats_tick.emit(dg, db)
                        last_good = session.stats.good_seconds
                        last_bad = session.stats.bad_seconds

                    self.result_ready.emit(result)
                    if event.type != EventType.NONE:
                        self.event_ready.emit(event)

                    self._draw_overlay(frame, result, estimator)

                self.frame_ready.emit(frame)
                self.msleep(5)
        finally:
            cap.release()
            estimator.close()

    # -- overlay drawing (skeleton + status banner) -- #
    def _draw_overlay(self, frame, result: PostureResult, estimator):
        from ..core.analyzer import PostureLabel
        try:
            import mediapipe as mp
            if estimator.last_landmarks is not None:
                mp.solutions.drawing_utils.draw_landmarks(
                    frame, estimator.last_landmarks,
                    mp.solutions.pose.POSE_CONNECTIONS)
        except Exception:
            pass

        if result is None:
            return
        good = result.is_good
        color = (60, 200, 90) if good else (60, 90, 235)
        label = "GOOD POSTURE" if good else result.label.value.replace("_", " ").upper()
        cv2.rectangle(frame, (0, 0), (frame.shape[1], 40), color, -1)
        cv2.putText(frame, label, (12, 28), cv2.FONT_HERSHEY_SIMPLEX,
                    0.8, (255, 255, 255), 2, cv2.LINE_AA)
