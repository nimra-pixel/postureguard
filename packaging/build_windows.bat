@echo off
REM Build PostureGuard.exe on Windows.
REM Run from the project root:  packaging\build_windows.bat

echo Installing build dependencies...
pip install -r requirements.txt
pip install pyinstaller

echo Building...
pyinstaller packaging\postureguard.spec --noconfirm --clean

echo.
echo Done. Your app is in:  dist\PostureGuard\PostureGuard.exe
pause
