"""Per-user calibration.

Instead of relying on fixed thresholds, we capture the user's own good sitting
posture for a few seconds, average the metrics, and derive thresholds relative
to *their* baseline. This handles different camera angles, seating heights, and
body proportions far better than global defaults.

The calibrator is pure logic — it consumes the same metric dicts the analyzer
produces, so it's fully unit-testable without a camera.
"""
from __future__ import annotations

import json
import statistics
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List, Optional

from ..config import PostureThresholds


# How much slack to allow around the baseline before flagging bad posture.
# These are multiplicative/additive margins tuned to feel natural.
NECK_MARGIN_DEG = 10.0        # allow baseline + 10 deg before "forward head"
TORSO_MARGIN_DEG = 8.0        # allow baseline + 8 deg before "leaning"
TILT_MARGIN = 0.05           # allow baseline + 0.05 before "uneven shoulders"
SLOUCH_DROP = 0.80           # slouch if slouch_ratio falls below 80% of baseline

MIN_SAMPLES = 15             # need at least this many good frames to calibrate


class CalibrationError(Exception):
    pass


class Calibrator:
    """Collects metric samples, then produces personalized thresholds."""

    def __init__(self):
        self._samples: List[Dict[str, float]] = []

    def reset(self):
        self._samples.clear()

    def add_sample(self, metrics: Optional[Dict[str, float]]):
        """Add one frame's metrics. Ignores None (no person detected).

        torso_angle may be absent when the user is seated and their hips are
        out of frame — that's fine, we only require the upper-body metrics.
        """
        if not metrics:
            return
        needed = ("neck_angle", "shoulder_tilt", "slouch_ratio")
        if all(k in metrics for k in needed):
            self._samples.append(dict(metrics))

    @property
    def count(self) -> int:
        return len(self._samples)

    @property
    def ready(self) -> bool:
        return self.count >= MIN_SAMPLES

    def _median(self, key: str) -> float:
        return statistics.median(s[key] for s in self._samples)

    def _has(self, key: str) -> bool:
        return all(key in s for s in self._samples)

    def compute(self) -> PostureThresholds:
        """Derive thresholds from the collected baseline. Uses medians so a few
        bad frames (blinked, glanced away) don't skew the result."""
        if not self.ready:
            raise CalibrationError(
                f"Need at least {MIN_SAMPLES} good samples, have {self.count}.")

        base_neck = self._median("neck_angle")
        base_tilt = self._median("shoulder_tilt")
        base_slouch = self._median("slouch_ratio")

        # Torso may be absent for seated users — keep the sensible default then.
        defaults = PostureThresholds()
        if self._has("torso_angle"):
            torso_max = round(self._median("torso_angle") + TORSO_MARGIN_DEG, 1)
        else:
            torso_max = defaults.torso_angle_max

        return PostureThresholds(
            neck_angle_max=round(base_neck + NECK_MARGIN_DEG, 1),
            torso_angle_max=torso_max,
            shoulder_tilt_max=round(base_tilt + TILT_MARGIN, 3),
            slouch_ratio_min=round(base_slouch * SLOUCH_DROP, 3),
        )

    def baseline_summary(self) -> Dict[str, float]:
        """Median baseline metrics, for display in the UI."""
        summary = {
            "neck_angle": round(self._median("neck_angle"), 1),
            "shoulder_tilt": round(self._median("shoulder_tilt"), 3),
            "slouch_ratio": round(self._median("slouch_ratio"), 3),
        }
        if self._has("torso_angle"):
            summary["torso_angle"] = round(self._median("torso_angle"), 1)
        return summary


# --- persistence -------------------------------------------------------- #
def save_thresholds(thresholds: PostureThresholds, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(thresholds), indent=2))


def load_thresholds(path: Path) -> Optional[PostureThresholds]:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text())
        return PostureThresholds(**data)
    except Exception:
        return None
