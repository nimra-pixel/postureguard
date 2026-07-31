"""Central configuration for PostureGuard.

All tunable thresholds, timings, and paths live here so behavior can be
adjusted without touching logic.
"""
from dataclasses import dataclass, field
from pathlib import Path

APP_NAME = "PostureGuard"
APP_DIR = Path.home() / ".postureguard"
DB_PATH = APP_DIR / "posture_history.db"
CALIBRATION_PATH = APP_DIR / "calibration.json"


@dataclass
class PostureThresholds:
    """Angle/ratio limits that define 'good' vs 'bad' posture.

    Angles are in degrees. These are sensible defaults tuned for a person
    seated facing a laptop webcam; expose them in Settings so users calibrate.
    """
    # Forward-head / neck: angle of the neck vector from vertical.
    # Higher angle = head pushed forward / down.
    neck_angle_max: float = 32.0

    # Torso lean: angle of the shoulder-hip line from vertical.
    torso_angle_max: float = 18.0

    # Shoulder tilt: vertical difference between shoulders as a fraction of
    # shoulder width. 0 = perfectly level.
    shoulder_tilt_max: float = 0.09

    # Slouch: vertical distance nose->shoulder midpoint, normalized by
    # shoulder width. Smaller = head sinking toward shoulders (slouch).
    slouch_ratio_min: float = 0.28


@dataclass
class MonitorConfig:
    cam_index: int = 0
    cam_width: int = 640
    cam_height: int = 480
    process_every_n_frames: int = 2      # skip frames to save CPU

    # A posture verdict must persist this long before it counts (debounce).
    bad_posture_hold_sec: float = 8.0
    good_posture_praise_sec: float = 1200.0   # 20 min of good posture -> praise

    # Minimum seconds between repeated alerts of the same kind.
    alert_cooldown_sec: float = 120.0

    # Break reminder after this much continuous sitting.
    break_reminder_sec: float = 2700.0        # 45 min

    detection_confidence: float = 0.6
    tracking_confidence: float = 0.6
    model_complexity: int = 1                 # 0=fast, 1=balanced, 2=accurate


@dataclass
class AppConfig:
    thresholds: PostureThresholds = field(default_factory=PostureThresholds)
    monitor: MonitorConfig = field(default_factory=MonitorConfig)
    sensitivity: float = 1.0     # global multiplier on thresholds (Settings)
    store_video: bool = False    # privacy: never store frames by default


CONFIG = AppConfig()
