"""
AI Buddy — cross-platform notification wrapper.

Windows — tries backends in order:
  1. winotify   — modern Windows 10/11 Action-Center toast
  2. win10toast — legacy balloon tip
  3. tkinter    — modal message box (last resort)

macOS — tries backends in order:
  1. osascript  — built-in AppleScript bridge (always available)
  2. pync       — terminal-notifier wrapper (richer UI; optional)
  3. tkinter    — modal message box (last resort)

All calls are non-blocking (fire-and-forget via a daemon thread).
"""

from __future__ import annotations

import logging
import subprocess
import sys
import threading

import config

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def send(title: str, message: str) -> None:
    """Queue a notification; returns immediately."""
    t = threading.Thread(target=_dispatch, args=(title, message), daemon=True)
    t.start()


# ---------------------------------------------------------------------------
# Internal dispatch — platform-aware backend chain
# ---------------------------------------------------------------------------


def _dispatch(title: str, message: str) -> None:
    if sys.platform == "darwin":
        backends = (_try_osascript, _try_pync, _try_tkinter)
    else:
        backends = (_try_winotify, _try_win10toast, _try_tkinter)

    for backend in backends:
        try:
            backend(title, message)
            return
        except Exception as exc:
            log.debug("Notification backend %s failed: %s", backend.__name__, exc)

    log.error("All notification backends failed for: %s — %s", title, message)


# ---------------------------------------------------------------------------
# Windows backends
# ---------------------------------------------------------------------------


def _try_winotify(title: str, message: str) -> None:
    from winotify import Notification  # type: ignore[import]

    toast = Notification(
        app_id=config.APP_NAME,
        title=title,
        msg=message,
        duration="long",
    )
    toast.show()


def _try_win10toast(title: str, message: str) -> None:
    from win10toast import ToastNotifier  # type: ignore[import]

    notifier = ToastNotifier()
    notifier.show_toast(
        title,
        message,
        duration=config.NOTIFICATION_DURATION,
        threaded=True,
    )


# ---------------------------------------------------------------------------
# macOS backends
# ---------------------------------------------------------------------------


def _try_osascript(title: str, message: str) -> None:
    """Use the built-in AppleScript bridge — no dependencies required."""
    # Escape double-quotes to prevent injection via app/window names
    safe_title = title.replace('"', '\\"')
    safe_msg = message.replace('"', '\\"')
    script = f'display notification "{safe_msg}" with title "{safe_title}"'
    subprocess.run(
        ["osascript", "-e", script],
        check=True,
        capture_output=True,
    )


def _try_pync(title: str, message: str) -> None:
    """pync wraps terminal-notifier for richer macOS toasts.
    Install: brew install terminal-notifier && pip install pync
    """
    import pync  # type: ignore[import]

    pync.notify(message, title=title, appIcon="")


# ---------------------------------------------------------------------------
# Cross-platform fallback
# ---------------------------------------------------------------------------


def _try_tkinter(title: str, message: str) -> None:
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    messagebox.showinfo(title, message, parent=root)
    root.destroy()
