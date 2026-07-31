"""Posture analysis: turn pose landmarks into a structured verdict.

The analyzer is deliberately decoupled from MediaPipe. It accepts a plain dict
of named 2D points, so it can be unit-tested with synthetic data and reused
with any pose backend.
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional

from . import geometry as geo
from ..config import PostureThresholds

Point = geo.Point


class PostureLabel(str, Enum):
    GOOD = "good"
    FORWARD_HEAD = "forward_head"
    SLOUCHING = "slouching"
    LEANING = "leaning"
    UNEVEN_SHOULDERS = "uneven_shoulders"
    NO_PERSON = "no_person"


# Human-readable guidance per problem.
GUIDANCE: Dict[PostureLabel, str] = {
    PostureLabel.FORWARD_HEAD:
        "Your head is leaning forward. Move your screen closer and keep your "
        "neck aligned over your shoulders.",
    PostureLabel.SLOUCHING:
        "You appear to be slouching. Sit back against the chair and keep your "
        "shoulders relaxed.",
    PostureLabel.LEANING:
        "You're leaning to one side. Center yourself and sit squarely over "
        "your hips.",
    PostureLabel.UNEVEN_SHOULDERS:
        "Your shoulders are uneven. Level them out and relax your neck.",
    PostureLabel.GOOD:
        "Great posture! Keep it up.",
    PostureLabel.NO_PERSON:
        "No person detected in the frame.",
}


@dataclass
class PostureResult:
    label: PostureLabel
    issues: List[PostureLabel] = field(default_factory=list)
    metrics: Dict[str, float] = field(default_factory=dict)

    @property
    def is_good(self) -> bool:
        return self.label == PostureLabel.GOOD

    @property
    def message(self) -> str:
        return GUIDANCE[self.label]


# Landmark names the analyzer expects (subset of MediaPipe Pose).
# Minimum landmarks needed to assess posture at all. Hips are NOT required —
# a seated person at a desk usually has their hips below the camera frame, so
# we only need the upper body to be visible. Hips are used opportunistically
# for the torso-lean check when they happen to be in view.
REQUIRED = ("nose", "left_shoulder", "right_shoulder")


class PostureAnalyzer:
    def __init__(self, thresholds: PostureThresholds, sensitivity: float = 1.0):
        self.t = thresholds
        self.sensitivity = sensitivity

    def _scaled(self, value: float) -> float:
        """Higher sensitivity -> stricter (smaller) tolerance."""
        return value / max(self.sensitivity, 1e-3)

    def analyze(self, lm: Optional[Dict[str, Point]]) -> PostureResult:
        if not lm or any(k not in lm for k in REQUIRED):
            return PostureResult(PostureLabel.NO_PERSON)

        nose = lm["nose"]
        lsh, rsh = lm["left_shoulder"], lm["right_shoulder"]

        sh_mid = geo.midpoint(lsh, rsh)
        sh_width = geo.distance(lsh, rsh)

        # --- metrics ---
        neck_angle = geo.angle_from_vertical(sh_mid, nose)
        tilt = geo.shoulder_tilt_ratio(lsh, rsh)
        # vertical gap nose->shoulders, normalized: small = head sunk (slouch)
        slouch_ratio = abs(sh_mid[1] - nose[1]) / (sh_width + 1e-6)

        # Torso lean only when both hips are visible (often not, when seated).
        torso_angle = None
        if "left_hip" in lm and "right_hip" in lm:
            hip_mid = geo.midpoint(lm["left_hip"], lm["right_hip"])
            torso_angle = geo.angle_from_vertical(hip_mid, sh_mid)

        metrics = {
            "neck_angle": round(neck_angle, 1),
            "shoulder_tilt": round(tilt, 3),
            "slouch_ratio": round(slouch_ratio, 3),
        }
        if torso_angle is not None:
            metrics["torso_angle"] = round(torso_angle, 1)

        issues: List[PostureLabel] = []
        if neck_angle > self._scaled(self.t.neck_angle_max):
            issues.append(PostureLabel.FORWARD_HEAD)
        if slouch_ratio < self.t.slouch_ratio_min * self.sensitivity:
            issues.append(PostureLabel.SLOUCHING)
        if torso_angle is not None and \
                torso_angle > self._scaled(self.t.torso_angle_max):
            issues.append(PostureLabel.LEANING)
        if tilt > self._scaled(self.t.shoulder_tilt_max):
            issues.append(PostureLabel.UNEVEN_SHOULDERS)

        if not issues:
            return PostureResult(PostureLabel.GOOD, [], metrics)

        # Primary label = the first/most important issue (priority order).
        return PostureResult(issues[0], issues, metrics)
