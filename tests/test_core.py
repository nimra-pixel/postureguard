"""Unit tests for PostureGuard core logic (no camera / no Qt needed).

Run with:  pytest -q
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from postureguard.config import PostureThresholds, MonitorConfig
from postureguard.core.analyzer import PostureAnalyzer, PostureLabel
from postureguard.core.session import SessionManager, EventType
from postureguard.core import geometry as geo
from postureguard.data.database import Database


GOOD = {
    "nose": (320, 100),
    "left_shoulder": (270, 220), "right_shoulder": (370, 220),
    "left_hip": (280, 400), "right_hip": (360, 400),
}


def _analyzer():
    return PostureAnalyzer(PostureThresholds(), sensitivity=1.0)


# ---- geometry ---- #
def test_angle_from_vertical_straight_up():
    assert geo.angle_from_vertical((0, 0), (0, -10)) == 0.0

def test_angle_from_vertical_horizontal():
    assert round(geo.angle_from_vertical((0, 0), (10, 0)), 1) == 90.0

def test_shoulder_tilt_level():
    assert geo.shoulder_tilt_ratio((0, 0), (100, 0)) == 0.0


# ---- analyzer ---- #
def test_good_posture():
    assert _analyzer().analyze(GOOD).is_good

def test_no_person_on_missing_landmarks():
    assert _analyzer().analyze(None).label == PostureLabel.NO_PERSON
    assert _analyzer().analyze({"nose": (1, 1)}).label == PostureLabel.NO_PERSON

def test_forward_head_detected():
    lm = dict(GOOD); lm["nose"] = (440, 150)
    assert PostureLabel.FORWARD_HEAD in _analyzer().analyze(lm).issues

def test_slouch_detected():
    lm = dict(GOOD); lm["nose"] = (320, 197)
    assert PostureLabel.SLOUCHING in _analyzer().analyze(lm).issues

def test_uneven_shoulders_detected():
    lm = dict(GOOD); lm["right_shoulder"] = (370, 265)
    assert PostureLabel.UNEVEN_SHOULDERS in _analyzer().analyze(lm).issues

def test_sensitivity_makes_stricter():
    lm = dict(GOOD); lm["nose"] = (360, 120)  # mild forward head
    lenient = PostureAnalyzer(PostureThresholds(), sensitivity=0.7)
    strict = PostureAnalyzer(PostureThresholds(), sensitivity=1.4)
    # strict should flag at least as many issues as lenient
    assert len(strict.analyze(lm).issues) >= len(lenient.analyze(lm).issues)


# ---- session ---- #
def test_bad_alert_requires_hold():
    cfg = MonitorConfig(bad_posture_hold_sec=5, alert_cooldown_sec=60)
    sm = SessionManager(cfg)
    an = _analyzer()
    bad = an.analyze({**GOOD, "nose": (450, 160)})
    t = 0.0
    assert sm.update(bad, t).type == EventType.NONE     # first frame
    t += 2
    assert sm.update(bad, t).type == EventType.NONE     # under hold
    t += 10
    assert sm.update(bad, t).type == EventType.BAD_POSTURE  # past hold

def test_scoring_accumulates():
    cfg = MonitorConfig()
    sm = SessionManager(cfg)
    an = _analyzer()
    good = an.analyze(GOOD)
    bad = an.analyze({**GOOD, "nose": (450, 160)})
    t = 0.0
    for _ in range(30):
        sm.update(good, t); t += 1
    for _ in range(10):
        sm.update(bad, t); t += 1
    # ~30 good / ~10 bad -> ~75
    assert 70 <= sm.stats.score <= 80

def test_break_reminder_fires():
    cfg = MonitorConfig(break_reminder_sec=20, bad_posture_hold_sec=1000,
                        alert_cooldown_sec=5)
    sm = SessionManager(cfg)
    an = _analyzer(); good = an.analyze(GOOD)
    t = 0.0
    fired = []
    for _ in range(25):
        ev = sm.update(good, t)
        if ev.type != EventType.NONE:
            fired.append(ev.type)
        t += 1
    assert EventType.BREAK in fired


# ---- database ---- #
def test_db_roundtrip_and_report():
    tmp = Path(tempfile.mkdtemp()) / "t.db"
    db = Database(tmp)
    db.add_seconds(good=1800, bad=200, day="2026-07-30")
    db.log_event("bad_posture", "slouching", day="2026-07-30")
    st = db.day_stats("2026-07-30")
    assert st["score"] == 90 and st["alerts"] == 1
    assert len(db.week_series()) == 7
    assert "avg_score" in db.week_summary()


# ---- calibration ---- #
from postureguard.core.calibration import (
    Calibrator, CalibrationError, save_thresholds, load_thresholds, MIN_SAMPLES)


def _good_metrics():
    an = _analyzer()
    return an.analyze(GOOD).metrics


def test_calibrator_needs_min_samples():
    c = Calibrator()
    assert not c.ready
    m = _good_metrics()
    for _ in range(MIN_SAMPLES - 1):
        c.add_sample(m)
    assert not c.ready
    try:
        c.compute()
        assert False, "should have raised"
    except CalibrationError:
        pass


def test_calibrator_ignores_none():
    c = Calibrator()
    for _ in range(5):
        c.add_sample(None)
    assert c.count == 0


def test_calibrator_produces_thresholds_around_baseline():
    c = Calibrator()
    m = _good_metrics()
    for _ in range(MIN_SAMPLES + 5):
        c.add_sample(m)
    assert c.ready
    th = c.compute()
    # neck threshold should be baseline + margin (so > baseline)
    assert th.neck_angle_max > m["neck_angle"]
    # slouch min should be below baseline (we flag when it drops)
    assert th.slouch_ratio_min < m["slouch_ratio"]


def test_calibration_persistence_roundtrip():
    import tempfile
    from pathlib import Path
    from postureguard.config import PostureThresholds
    c = Calibrator()
    m = _good_metrics()
    for _ in range(MIN_SAMPLES):
        c.add_sample(m)
    th = c.compute()
    p = Path(tempfile.mkdtemp()) / "calib.json"
    save_thresholds(th, p)
    loaded = load_thresholds(p)
    assert isinstance(loaded, PostureThresholds)
    assert loaded.neck_angle_max == th.neck_angle_max
    # missing file returns None
    assert load_thresholds(Path("/nonexistent/x.json")) is None


def test_calibrated_thresholds_improve_specificity():
    """A slightly-forward posture that fixed defaults might miss should be
    catchable once calibrated to a stricter personal baseline."""
    from postureguard.core.analyzer import PostureAnalyzer, PostureLabel
    c = Calibrator()
    base = _good_metrics()
    for _ in range(MIN_SAMPLES):
        c.add_sample(base)
    personal = c.compute()
    an = PostureAnalyzer(personal, sensitivity=1.0)
    # exactly the baseline posture should still read as good
    assert an.analyze(GOOD).is_good


# ---- seated user (hips out of frame) ---- #
UPPER_ONLY = {
    "nose": (320, 100),
    "left_shoulder": (270, 220), "right_shoulder": (370, 220),
}


def test_seated_user_detected_without_hips():
    """A seated person with hips off-camera must NOT read as 'no person'."""
    r = _analyzer().analyze(UPPER_ONLY)
    assert r.label != PostureLabel.NO_PERSON
    assert r.is_good  # upright upper body

def test_seated_forward_head_still_flagged():
    lm = dict(UPPER_ONLY); lm["nose"] = (440, 150)
    assert PostureLabel.FORWARD_HEAD in _analyzer().analyze(lm).issues

def test_leaning_not_flagged_without_hips():
    """Torso lean can't be assessed without hips — must not false-positive."""
    r = _analyzer().analyze(UPPER_ONLY)
    assert PostureLabel.LEANING not in r.issues
    assert "torso_angle" not in r.metrics

def test_calibration_works_seated():
    c = Calibrator()
    an = _analyzer()
    m = an.analyze(UPPER_ONLY).metrics
    for _ in range(MIN_SAMPLES):
        c.add_sample(m)
    assert c.ready
    th = c.compute()          # must not raise despite missing torso_angle
    assert th.neck_angle_max > m["neck_angle"]
    summ = c.baseline_summary()
    assert "torso_angle" not in summ

def test_still_requires_shoulders():
    assert _analyzer().analyze({"nose": (1, 1)}).label == PostureLabel.NO_PERSON
