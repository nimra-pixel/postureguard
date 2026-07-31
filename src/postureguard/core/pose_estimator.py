"""MediaPipe Pose wrapper: raw frame -> named 2D landmark dict.

Isolates the only MediaPipe dependency so the rest of the app stays testable.
"""
from typing import Dict, Optional

import numpy as np
import mediapipe as mp

from ..config import MonitorConfig

Point = tuple

# The classic `mediapipe.solutions` API is required. Some MediaPipe releases
# (0.10.10+) ship without it, raising "module 'mediapipe' has no attribute
# 'solutions'". Detect that early and give an actionable message.
if not hasattr(mp, "solutions"):
    raise ImportError(
        "Your installed MediaPipe does not expose the 'solutions' API "
        f"(version {getattr(mp, '__version__', 'unknown')}). "
        "Install the supported version:  pip install mediapipe==0.10.9  "
        "(and ensure numpy<2.0)."
    )

# MediaPipe Pose landmark indices we care about.
_IDX = {
    "nose": 0,
    "left_shoulder": 11,
    "right_shoulder": 12,
    "left_hip": 23,
    "right_hip": 24,
    "left_ear": 7,
    "right_ear": 8,
}


class PoseEstimator:
    def __init__(self, cfg: MonitorConfig):
        self.cfg = cfg
        self._pose = mp.solutions.pose.Pose(
            model_complexity=cfg.model_complexity,
            min_detection_confidence=cfg.detection_confidence,
            min_tracking_confidence=cfg.tracking_confidence,
            smooth_landmarks=True,
        )
        self._last_raw = None  # keep for optional skeleton drawing

    def estimate(self, rgb_frame: np.ndarray) -> Optional[Dict[str, Point]]:
        """Return {name: (x_px, y_px)} or None if no confident person found."""
        h, w = rgb_frame.shape[:2]
        res = self._pose.process(rgb_frame)
        self._last_raw = res.pose_landmarks
        if not res.pose_landmarks:
            return None

        lm = res.pose_landmarks.landmark
        out: Dict[str, Point] = {}
        for name, idx in _IDX.items():
            p = lm[idx]
            if p.visibility < 0.4:
                continue
            out[name] = (p.x * w, p.y * h)
        return out or None

    @property
    def last_landmarks(self):
        """Raw MediaPipe landmark object, for drawing the skeleton overlay."""
        return self._last_raw

    def close(self):
        self._pose.close()
