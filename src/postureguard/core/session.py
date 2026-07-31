"""Session logic: converts a stream of per-frame verdicts into decisions.

Responsibilities:
  - Debounce: a bad verdict must persist before it becomes an alert.
  - Cooldowns: don't spam the same alert.
  - Break reminders after continuous sitting.
  - Positive feedback after sustained good posture.
  - Accumulate good/bad seconds and compute a live posture score.

Time is injected (``now``) so this is fully unit-testable without sleeping.
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from .analyzer import PostureLabel, PostureResult
from ..config import MonitorConfig


class EventType(str, Enum):
    NONE = "none"
    BAD_POSTURE = "bad_posture"
    GOOD_PRAISE = "good_praise"
    BREAK = "break"


@dataclass
class SessionEvent:
    type: EventType
    label: Optional[PostureLabel] = None
    message: str = ""


@dataclass
class SessionStats:
    good_seconds: float = 0.0
    bad_seconds: float = 0.0

    @property
    def total(self) -> float:
        return self.good_seconds + self.bad_seconds

    @property
    def score(self) -> int:
        """Posture score 0-100 = share of monitored time in good posture."""
        if self.total < 1e-6:
            return 100
        return round(100.0 * self.good_seconds / self.total)


class SessionManager:
    def __init__(self, cfg: MonitorConfig):
        self.cfg = cfg
        self.stats = SessionStats()

        self._last_ts: Optional[float] = None
        self._bad_since: Optional[float] = None
        self._good_since: Optional[float] = None
        self._sitting_since: Optional[float] = None

        self._last_bad_alert: float = -1e9
        self._last_praise: float = -1e9
        self._last_break: float = -1e9
        self._current_label: PostureLabel = PostureLabel.NO_PERSON

    def update(self, result: PostureResult, now: float) -> SessionEvent:
        # accumulate elapsed time into good/bad buckets
        if self._last_ts is not None:
            dt = max(0.0, now - self._last_ts)
            if result.label == PostureLabel.GOOD:
                self.stats.good_seconds += dt
            elif result.label != PostureLabel.NO_PERSON:
                self.stats.bad_seconds += dt
        self._last_ts = now
        self._current_label = result.label

        # presence / sitting tracking
        if result.label == PostureLabel.NO_PERSON:
            self._reset_presence()
            return SessionEvent(EventType.NONE)
        if self._sitting_since is None:
            self._sitting_since = now

        # break reminder takes priority — it's about time seated, not posture
        if now - self._sitting_since >= self.cfg.break_reminder_sec and \
           now - self._last_break >= self.cfg.alert_cooldown_sec:
            self._last_break = now
            self._sitting_since = now  # restart the sitting clock
            return SessionEvent(
                EventType.BREAK, None,
                "You've been sitting for a while. Stand up, stretch your neck "
                "and shoulders, and rest your eyes for a moment.",
            )

        if result.is_good:
            return self._handle_good(now)
        return self._handle_bad(result, now)

    # ---- internals ---- #
    def _handle_good(self, now: float) -> SessionEvent:
        self._bad_since = None
        if self._good_since is None:
            self._good_since = now

        held = now - self._good_since
        if held >= self.cfg.good_posture_praise_sec and \
           now - self._last_praise >= self.cfg.good_posture_praise_sec:
            self._last_praise = now
            self._good_since = now
            mins = int(self.cfg.good_posture_praise_sec // 60)
            return SessionEvent(
                EventType.GOOD_PRAISE, PostureLabel.GOOD,
                f"Great posture! You've kept a healthy position for "
                f"{mins} minutes.",
            )
        return SessionEvent(EventType.NONE)

    def _handle_bad(self, result: PostureResult, now: float) -> SessionEvent:
        self._good_since = None
        if self._bad_since is None:
            self._bad_since = now

        held = now - self._bad_since
        if held >= self.cfg.bad_posture_hold_sec and \
           now - self._last_bad_alert >= self.cfg.alert_cooldown_sec:
            self._last_bad_alert = now
            return SessionEvent(EventType.BAD_POSTURE, result.label,
                                result.message)
        return SessionEvent(EventType.NONE)

    def _reset_presence(self):
        self._bad_since = None
        self._good_since = None
        self._sitting_since = None
