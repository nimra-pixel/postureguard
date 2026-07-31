"""Cross-platform desktop notifications with graceful fallback.

Tries ``plyer`` first (works on Windows/macOS/Linux). Falls back to a Qt
system-tray balloon message if plyer is unavailable.
"""
from __future__ import annotations

from ..config import APP_NAME

try:
    from plyer import notification as _plyer
    _HAS_PLYER = True
except Exception:  # pragma: no cover
    _HAS_PLYER = False


class Notifier:
    def __init__(self, tray=None):
        # tray: optional QSystemTrayIcon used as a fallback channel
        self._tray = tray

    def notify(self, title: str, message: str, timeout: int = 8):
        if _HAS_PLYER:
            try:
                _plyer.notify(title=f"{APP_NAME} — {title}",
                              message=message, app_name=APP_NAME,
                              timeout=timeout)
                return
            except Exception:
                pass
        # Fallback: Qt tray balloon
        if self._tray is not None:
            try:
                from PyQt6.QtWidgets import QSystemTrayIcon
                self._tray.showMessage(
                    f"{APP_NAME} — {title}", message,
                    QSystemTrayIcon.MessageIcon.Information, timeout * 1000)
            except Exception:
                print(f"[{title}] {message}")
        else:
            print(f"[{title}] {message}")
