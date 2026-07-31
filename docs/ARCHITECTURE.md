# Architecture

PostureGuard is built as a one-directional pipeline with a clean separation
between the camera/AI work (background thread) and the UI (main thread).

```
Webcam ──▶ Pose estimator ──▶ Analyzer ──▶ Session logic
(OpenCV)   (MediaPipe)         (angles)     (debounce, scoring)
                                                  │
                          ┌───────────────────────┼───────────────────────┐
                          ▼                        ▼                        ▼
                     Main window              Notifier                SQLite DB
                     (live view,          (desktop alerts)          (daily stats)
                      score, tabs)                                        │
                          ▲                                               ▼
                          └────────────────────────────────────────  Report tab
                                                                     (7-day trend)
```

## Why this shape

- **Testability.** `geometry`, `analyzer`, `session`, and `database` have zero
  dependency on MediaPipe or Qt, so the entire decision logic is unit-tested
  with synthetic landmarks and injected timestamps — no camera, no GUI.
- **Responsiveness.** All frame reads and pose inference happen on a
  `MonitorWorker(QThread)`. It talks to the UI only through Qt signals
  (`frame_ready`, `result_ready`, `event_ready`, `stats_tick`), so the window
  never blocks.
- **Swappable pose backend.** The analyzer consumes a plain `{name: (x, y)}`
  dict. Swapping MediaPipe for MoveNet or YOLO-Pose means rewriting only
  `pose_estimator.py`.

## The decision layers

1. **Analyzer (stateless).** Turns one frame's landmarks into a `PostureResult`
   with a primary label, a list of issues, and raw metrics. No timing.
2. **SessionManager (stateful).** Consumes the stream of results and applies:
   - *Debounce* — a bad verdict must persist `bad_posture_hold_sec` before it
     alerts (avoids flapping on a brief lean).
   - *Cooldown* — the same alert won't repeat within `alert_cooldown_sec`.
   - *Break reminders* — after `break_reminder_sec` of continuous presence.
   - *Praise* — after sustained good posture.
   - *Scoring* — accumulates good/poor seconds into a 0–100 score.

Because time is injected as a parameter, each behavior is deterministic and tested.
