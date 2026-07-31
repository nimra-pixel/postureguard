# 🚀 Getting started with PostureGuard

Two ways to use it: **run from source** (fastest) or **build a standalone app**
(no Python needed on the target machine).

---

## Prerequisites

- **Python 3.10 or newer** — check with `python --version` (try `python3` if
  `python` isn't found).
- A **webcam**.
- Windows, macOS, or Linux.

---

## Option A — Run from source

### 1. Open a terminal in the project folder
The folder that contains `run.py`.

### 2. Create a virtual environment (recommended)

**Windows**
```bat
python -m venv .venv
.venv\Scripts\activate
```

**macOS / Linux**
```bash
python -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```
(A few hundred MB — OpenCV, MediaPipe, and Qt are large. First install takes a
minute or two.)

### 4. Run
```bash
python run.py
```

### 5. Use it
1. Click **🎯 Calibrate** — hold your best upright posture for 5 seconds so
   detection tunes to your camera and seating.
2. Click **▶ Start Monitoring** — sit normally; you'll get a desktop alert if
   you slouch past your threshold.
3. Minimize the window — it keeps running in the system tray.
4. Open the **Report** tab for your daily score and 7-day trend.

> **First launch:** your OS asks for camera permission — approve it
> (macOS: System Settings → Privacy → Camera).

---

## Option B — Build a standalone app

Produces a double-clickable app that runs without Python installed. Build on the
**same OS** you want to ship to (PyInstaller can't cross-compile).

### 1. Install dependencies + PyInstaller
```bash
pip install -r requirements.txt
pip install pyinstaller
```

### 2. Build

**Windows**
```bat
packaging\build_windows.bat
```
Output: `dist\PostureGuard\PostureGuard.exe`

**macOS / Linux**
```bash
bash packaging/build_unix.sh
```
Output: `dist/PostureGuard/`

To distribute, zip the whole `dist/PostureGuard` folder.

See [`packaging/BUILD.md`](packaging/BUILD.md) for icons, macOS `.app` bundling,
and troubleshooting.

---

## Run the tests (optional)
```bash
pip install pytest
pytest -q          # 18 passing
```

---

## Troubleshooting

| Problem | Fix |
|---|---|
| Camera won't open | Close other apps using it, or change **Camera index** in Settings (try 1 or 2). |
| `python` not found | Use `python3`, or install Python 3.10+ from python.org. |
| No desktop alerts | On Linux, install a notification daemon; the app also falls back to a tray balloon. |
| Alerts too frequent / rare | Adjust **Sensitivity** and **hold before alert** in Settings, or re-**Calibrate**. |
| Frozen app can't find pose model | Rebuild with the provided spec — it bundles MediaPipe's model files. |
| `module 'mediapipe' has no attribute 'solutions'` | Your MediaPipe is too new. Run: `pip uninstall -y mediapipe && pip install mediapipe==0.10.9`. Also ensure `numpy<2.0`. |
