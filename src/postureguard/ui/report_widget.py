"""Report tab: today's summary cards + a 7-day trend chart.

Uses pyqtgraph if available for a live chart; otherwise renders a compact
text summary so the app still works without the optional dependency.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QGridLayout, QGroupBox,
)

from ..data.database import Database

try:
    import pyqtgraph as pg
    _HAS_PG = True
except Exception:
    _HAS_PG = False


def _card(title: str, value: str) -> QGroupBox:
    box = QGroupBox()
    lay = QVBoxLayout(box)
    v = QLabel(value); v.setStyleSheet("font-size:26px; font-weight:700;")
    t = QLabel(title); t.setStyleSheet("color:#888;")
    v.setAlignment(Qt.AlignmentFlag.AlignCenter)
    t.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lay.addWidget(v); lay.addWidget(t)
    return box, v


class ReportWidget(QWidget):
    def __init__(self, db: Database):
        super().__init__()
        self.db = db
        root = QVBoxLayout(self)

        # today cards
        cards = QGridLayout()
        self._score_box, self._score_val = _card("Today's score", "—")
        self._good_box, self._good_val = _card("Good time", "—")
        self._bad_box, self._bad_val = _card("Poor time", "—")
        self._alert_box, self._alert_val = _card("Alerts today", "—")
        for i, box in enumerate((self._score_box, self._good_box,
                                 self._bad_box, self._alert_box)):
            cards.addWidget(box, 0, i)
        root.addLayout(cards)

        # weekly trend
        trend_group = QGroupBox("7-Day Trend")
        tl = QVBoxLayout(trend_group)
        if _HAS_PG:
            self.plot = pg.PlotWidget()
            self.plot.setBackground(None)
            self.plot.setYRange(0, 100)
            self.plot.showGrid(x=False, y=True, alpha=0.2)
            tl.addWidget(self.plot)
        else:
            self.trend_text = QLabel("Install pyqtgraph for the trend chart.")
            self.trend_text.setWordWrap(True)
            tl.addWidget(self.trend_text)
        root.addWidget(trend_group, 1)

        # weekly summary line
        self.summary = QLabel()
        self.summary.setStyleSheet("font-size:14px;")
        self.summary.setWordWrap(True)
        root.addWidget(self.summary)

        self.refresh()

    def refresh(self):
        today = self.db.day_stats()
        self._score_val.setText(str(today["score"]))
        self._good_val.setText(self._fmt(today["good_seconds"]))
        self._bad_val.setText(self._fmt(today["bad_seconds"]))
        self._alert_val.setText(str(today["alerts"]))

        series = self.db.week_series()
        summ = self.db.week_summary()
        days = [d[5:] for d, _ in series]     # MM-DD
        scores = [s for _, s in series]

        if _HAS_PG:
            self.plot.clear()
            x = list(range(len(scores)))
            self.plot.plot(x, scores, pen=pg.mkPen(width=3),
                           symbol='o', symbolSize=8)
            ax = self.plot.getAxis('bottom')
            ax.setTicks([list(zip(x, days))])
        else:
            self.trend_text.setText(
                "  ".join(f"{d}:{s}" for d, s in zip(days, scores)))

        arrow = "▲" if summ["trend"] > 0 else ("▼" if summ["trend"] < 0 else "—")
        self.summary.setText(
            f"Weekly average: <b>{summ['avg_score']}</b>  {arrow} "
            f"{abs(summ['trend'])} pts   ·   Good: {summ['good_hours']} h   ·   "
            f"Poor: {summ['bad_hours']} h   ·   Alerts: {summ['alerts']}")

    @staticmethod
    def _fmt(seconds: float) -> str:
        m = int(seconds // 60)
        if m < 60:
            return f"{m} min"
        return f"{m // 60}h {m % 60}m"
