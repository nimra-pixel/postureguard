"""Local SQLite storage for posture history.

Privacy note: only aggregate metrics are stored — never webcam frames.
"""
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Tuple


SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_stats (
    day           TEXT PRIMARY KEY,      -- YYYY-MM-DD
    good_seconds  REAL NOT NULL DEFAULT 0,
    bad_seconds   REAL NOT NULL DEFAULT 0,
    alerts        INTEGER NOT NULL DEFAULT 0,
    updated_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ts         TEXT NOT NULL,
    kind       TEXT NOT NULL,            -- bad_posture / break / good_praise
    label      TEXT
);
"""


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = str(path)
        with closing(self._conn()) as c:
            c.executescript(SCHEMA)
            c.commit()

    def _conn(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    # ---- writes ---- #
    def add_seconds(self, good: float, bad: float, day: str | None = None):
        day = day or date.today().isoformat()
        now = datetime.now().isoformat(timespec="seconds")
        with closing(self._conn()) as c:
            c.execute(
                """INSERT INTO daily_stats(day, good_seconds, bad_seconds, updated_at)
                   VALUES(?,?,?,?)
                   ON CONFLICT(day) DO UPDATE SET
                     good_seconds = good_seconds + excluded.good_seconds,
                     bad_seconds  = bad_seconds  + excluded.bad_seconds,
                     updated_at   = excluded.updated_at""",
                (day, good, bad, now),
            )
            c.commit()

    def log_event(self, kind: str, label: str | None = None,
                  day: str | None = None):
        ts = datetime.now().isoformat(timespec="seconds")
        with closing(self._conn()) as c:
            c.execute("INSERT INTO events(ts, kind, label) VALUES(?,?,?)",
                      (ts, kind, label))
            if kind == "bad_posture":
                d = day or date.today().isoformat()
                c.execute(
                    """INSERT INTO daily_stats(day, alerts, updated_at)
                       VALUES(?,?,?)
                       ON CONFLICT(day) DO UPDATE SET
                         alerts = alerts + 1,
                         updated_at = excluded.updated_at""",
                    (d, 1, datetime.now().isoformat(timespec="seconds")),
                )
            c.commit()

    # ---- reads ---- #
    def day_stats(self, day: str | None = None) -> Dict[str, float]:
        day = day or date.today().isoformat()
        with closing(self._conn()) as c:
            row = c.execute("SELECT * FROM daily_stats WHERE day=?",
                            (day,)).fetchone()
        if not row:
            return {"good_seconds": 0.0, "bad_seconds": 0.0, "alerts": 0,
                    "score": 100}
        good, bad = row["good_seconds"], row["bad_seconds"]
        total = good + bad
        score = 100 if total < 1e-6 else round(100 * good / total)
        return {"good_seconds": good, "bad_seconds": bad,
                "alerts": row["alerts"], "score": score}

    def week_series(self, end: date | None = None
                    ) -> List[Tuple[str, int]]:
        """Return [(YYYY-MM-DD, score), ...] for the trailing 7 days."""
        end = end or date.today()
        out = []
        for i in range(6, -1, -1):
            d = (end - timedelta(days=i)).isoformat()
            out.append((d, self.day_stats(d)["score"]))
        return out

    def week_summary(self, end: date | None = None) -> Dict[str, float]:
        series = self.week_series(end)
        scores = [s for _, s in series]
        end = end or date.today()
        total_good = total_bad = total_alerts = 0.0
        for i in range(7):
            d = (end - timedelta(days=6 - i)).isoformat()
            st = self.day_stats(d)
            total_good += st["good_seconds"]
            total_bad += st["bad_seconds"]
            total_alerts += st["alerts"]
        avg = round(sum(scores) / len(scores)) if scores else 100
        trend = scores[-1] - scores[0]
        return {"avg_score": avg, "trend": trend,
                "good_hours": round(total_good / 3600, 1),
                "bad_hours": round(total_bad / 3600, 1),
                "alerts": int(total_alerts)}
