#!/usr/bin/env bash
# Build PostureGuard on macOS or Linux.
# Run from the project root:  bash packaging/build_unix.sh
set -e

echo "Installing build dependencies..."
pip install -r requirements.txt
pip install pyinstaller

echo "Building..."
pyinstaller packaging/postureguard.spec --noconfirm --clean

echo
echo "Done. Your app is in:  dist/PostureGuard/"
echo "On macOS you can wrap it as a .app bundle by adding a BUNDLE() step to the spec."
