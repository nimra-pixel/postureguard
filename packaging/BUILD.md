# 📦 Building a standalone app

PostureGuard ships as Python, but you can package it into a double-clickable
app with **PyInstaller** — no Python install required on the target machine.

## Prerequisites
- Build on the **same OS** you want to ship to (PyInstaller doesn't
  cross-compile — build the `.exe` on Windows, the app on macOS, etc.).
- Python 3.10+ with the project dependencies installed.

## Windows

```bat
packaging\build_windows.bat
```

Output: `dist\PostureGuard\PostureGuard.exe` (plus its support folder).
Zip the whole `dist\PostureGuard` folder to distribute it.

## macOS / Linux

```bash
bash packaging/build_unix.sh
```

Output: `dist/PostureGuard/`.

To produce a macOS `.app` bundle, add a `BUNDLE()` block to
`postureguard.spec` (PyInstaller docs cover the few extra lines), then rebuild.

## Notes & gotchas

- **MediaPipe data files.** MediaPipe stores its pose models as `.tflite` /
  `.binarypb` files that PyInstaller doesn't detect automatically. The spec
  file already collects them via `collect_data_files("mediapipe", ...)`, so
  they're bundled — don't remove that.
- **First launch is slow.** A one-folder PyInstaller build unpacks nothing at
  runtime, but Windows Defender may scan the new binary on first run.
- **Camera permission (macOS).** The OS will prompt for camera access on first
  launch; the user must approve it in System Settings → Privacy → Camera.
- **Size.** Expect ~300–500 MB — OpenCV, MediaPipe, and Qt are large. That's
  normal for a bundled CV app. Use `--onefile` only if you accept a slower
  startup (it unpacks to a temp dir each launch).
- **Icon.** Add `icon="path/to/icon.ico"` (Windows) or `.icns` (macOS) to the
  `EXE(...)` call in the spec to brand the executable.

## Verifying the build

After building, launch the app, click **Calibrate**, run a 5-second capture,
then **Start Monitoring** and confirm alerts fire — that exercises the camera,
MediaPipe bundling, notifications, and the database in one pass.
