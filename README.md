<h1 align="center">🪑 PostureGuard</h1>

<p align="center">
  <b>AI-based real-time workspace posture monitoring & correction — for your desktop.</b><br>
  Watches your sitting posture through the webcam, nudges you when you slouch,
  celebrates when you sit well, and tracks your progress over time.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white">
  <img src="https://img.shields.io/badge/PyQt6-desktop-41CD52?logo=qt&logoColor=white">
  <img src="https://img.shields.io/badge/MediaPipe-Pose-00A98F?logo=google&logoColor=white">
  <img src="https://img.shields.io/badge/OpenCV-4.8+-5C3EE8?logo=opencv&logoColor=white">
  <img src="https://img.shields.io/badge/tests-18%20passing-brightgreen">
  <img src="https://img.shields.io/badge/License-MIT-green">
</p>

---

## 📌 Overview

**PostureGuard** is a desktop application that runs quietly in the background
and uses pose estimation to analyze the position of your head, neck, shoulders,
and back while you work. When it detects poor posture that persists for a set
period, it fires a native desktop notification with corrective guidance. It
rewards sustained good posture, reminds you to take breaks, and builds a daily
posture score plus a 7-day improvement trend — all processed **locally**, with
webcam frames never stored.

## ✨ Features

| Feature | Status |
|---|---|
| Continuous posture monitoring via webcam | ✅ |
| Detects forward-head, slouching, leaning, and uneven shoulders | ✅ |
| Debounced alerts — only fires after poor posture *persists* | ✅ |
| Positive feedback for sustained good posture | ✅ |
| Break reminders after continuous sitting | ✅ |
| Daily posture score + good/poor time tracking | ✅ |
| Weekly report with trend chart | ✅ |
| Adjustable sensitivity, alert timing, and camera | ✅ |
| **One-tap calibration** — learns *your* good-posture baseline | ✅ |
| Runs in the background with a system-tray icon | ✅ |
| Privacy-first: local processing, no frame storage | ✅ |
| **Packageable** into a standalone desktop app (PyInstaller) | ✅ |

## 🖼️ How it works

The app is a clean pipeline (see the architecture diagram in
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)):

1. **Capture** — OpenCV pulls frames from your webcam.
2. **Pose** — MediaPipe Pose extracts body landmarks.
3. **Analyze** — joint angles are computed and classified into a posture verdict
   (good / forward-head / slouching / leaning / uneven shoulders).
4. **Session logic** — a debounced state machine decides when to alert, praise,
   or remind, and accumulates good/poor time into a live score.
5. **UI + alerts + storage** — a PyQt6 dashboard shows the live view and score,
   native notifications deliver guidance, and SQLite records daily aggregates
   for the weekly report.

All heavy work runs on a background thread so the interface stays smooth.

## 🚀 Quick start

```bash
git clone https://github.com/nimra-pixel/postureguard.git
cd postureguard

python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python run.py
```

Click **Start Monitoring**, sit as you normally would, and PostureGuard takes
it from there. Minimize it — it keeps running in the tray.

## 🧠 What counts as "bad posture"

| Issue | Signal used |
|---|---|
| **Forward head** | Neck vector angle from vertical exceeds a threshold. |
| **Slouching** | Vertical nose-to-shoulder gap collapses (head sinks). |
| **Leaning** | Shoulder–hip torso line tilts from vertical. |
| **Uneven shoulders** | Vertical shoulder offset relative to shoulder width. |

Thresholds live in [`config.py`](src/postureguard/config.py) and are globally
scaled by the **Sensitivity** slider in Settings, so you can calibrate to your
own camera angle and seating.

## 🎯 Calibration

Fixed thresholds can't know your camera angle or how you sit. Click
**Calibrate**, hold your best upright posture for 5 seconds, and PostureGuard
records your personal baseline (median of the captured frames, so a stray frame
doesn't skew it) and derives thresholds relative to *you*. The baseline is saved
to `~/.postureguard/calibration.json` and loaded automatically on every launch.
Re-calibrate anytime — new seat, new desk, new monitor height.

## 📦 Standalone app

You can package PostureGuard into a double-clickable app (no Python needed on
the target machine) with PyInstaller. See
[`packaging/BUILD.md`](packaging/BUILD.md):

```bash
pip install pyinstaller
pyinstaller packaging/postureguard.spec --noconfirm --clean
# -> dist/PostureGuard/
```

The spec bundles MediaPipe's model files (which PyInstaller misses by default),
so the built app works out of the box.

## ⚙️ Configuration

Everything tunable is in `src/postureguard/config.py` or the Settings tab:
sensitivity, how long bad posture must persist before an alert, alert cooldown,
break-reminder interval, and camera index. Privacy is on by default and cannot
be turned into frame storage from the UI.

## 🧪 Tests

Core logic (geometry, posture classification, session debounce, scoring, and the
database) is fully unit-tested and runs without a camera or GUI:

```bash
pip install pytest
pytest -q          # 18 passing
```

## 🗂️ Project structure

```
postureguard/
├── run.py
├── requirements.txt
├── src/postureguard/
│   ├── config.py            # thresholds, timing, palette
│   ├── app.py               # entry point
│   ├── core/
│   │   ├── geometry.py       # pure angle/ratio math (tested)
│   │   ├── analyzer.py       # landmarks -> posture verdict (tested)
│   │   ├── pose_estimator.py # MediaPipe wrapper
│   │   ├── session.py        # debounce, scoring, reminders (tested)
│   │   └── calibration.py    # per-user baseline -> thresholds (tested)
│   ├── data/
│   │   └── database.py       # SQLite history + reports (tested)
│   └── ui/
│       ├── main_window.py    # PyQt6 dashboard
│       ├── monitor_worker.py # background QThread
│       ├── report_widget.py  # weekly trend + cards
│       ├── notifier.py       # cross-platform notifications
│       └── calibration_wizard.py  # 5-second calibration dialog
├── tests/test_core.py        # 18 unit tests
├── packaging/
│   ├── postureguard.spec     # PyInstaller build spec
│   ├── build_windows.bat
│   ├── build_unix.sh
│   └── BUILD.md
└── docs/
    ├── ARCHITECTURE.md
    └── LINKEDIN_POST.md
```

## 🔒 Privacy

PostureGuard processes every frame in memory and discards it immediately. Only
numeric aggregates (seconds of good/poor posture, alert counts) are written to a
local SQLite file in your home directory. Nothing leaves your machine.

## 📄 License

MIT — see [LICENSE](LICENSE).

---

<p align="center">Computer Vision · Human Pose Estimation · Ergonomics · Desktop AI</p>
