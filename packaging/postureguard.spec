# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for PostureGuard.

Bundles MediaPipe's model/data files (which PyInstaller misses by default) and
produces a windowed, single-folder app. Build with:

    pyinstaller packaging/postureguard.spec        # from the project root
"""
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs
import mediapipe, os

mp_dir = os.path.dirname(mediapipe.__file__)

# MediaPipe ships .tflite / .binarypb model files under mediapipe/modules.
datas = collect_data_files("mediapipe", includes=["**/*.tflite", "**/*.binarypb",
                                                  "**/*.txt", "**/*.pbtxt"])
binaries = collect_dynamic_libs("mediapipe")

block_cipher = None

a = Analysis(
    ["../run.py"],
    pathex=["../src"],
    binaries=binaries,
    datas=datas,
    hiddenimports=["mediapipe", "cv2", "PyQt6", "pyqtgraph", "plyer",
                   "plyer.platforms", "plyer.platforms.win.notification",
                   "plyer.platforms.macosx.notification",
                   "plyer.platforms.linux.notification"],
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib.tests", "PyQt5"],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="PostureGuard",
    debug=False,
    strip=False,
    upx=False,
    console=False,          # windowed app, no terminal
)

coll = COLLECT(
    exe, a.binaries, a.datas,
    strip=False, upx=False,
    name="PostureGuard",
)
