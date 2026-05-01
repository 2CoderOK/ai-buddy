"""
AI Buddy — window activity tracker.

Supports Windows and macOS.

Module API (used by main.py):
    tracker.run(stop_event)   # blocking; returns when stop_event is set

CLI (standalone usage):
    python tracker.py --track
    python tracker.py --stats today|week|month|all
"""

from __future__ import annotations

import argparse
import logging
import sys
import threading
from datetime import datetime, timedelta
from typing import Optional, Tuple

import psutil

import config
import db

log = logging.getLogger(__name__)

if sys.platform not in ("win32", "darwin"):
    print(f"Unsupported platform: {sys.platform}")
    sys.exit(1)


# ---------------------------------------------------------------------------
# Windows — active window detection
# ---------------------------------------------------------------------------

_WIN_BROWSER_EXES = {
    "chrome.exe",
    "firefox.exe",
    "msedge.exe",
    "brave.exe",
    "opera.exe",
}


def _get_active_window_win() -> Tuple[str, str]:
    import ctypes

    hwnd = ctypes.windll.user32.GetForegroundWindow()

    length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
    window_title: str = buf.value

    pid = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        app_name: str = psutil.Process(pid.value).name()
    except psutil.NoSuchProcess:
        app_name = "Unknown"

    if app_name.lower() in _WIN_BROWSER_EXES:
        parts = window_title.split(" - ")
        if len(parts) > 1:
            window_title = " - ".join(parts[:-1])

    return app_name, window_title


# ---------------------------------------------------------------------------
# macOS — active window detection
#
# Requires:
#   pip install pyobjc-framework-Cocoa pyobjc-framework-Quartz
#
# Window titles need the Screen Recording permission granted to Terminal /
# your Python executable in System Settings → Privacy & Security.
# Without it kCGWindowName returns None and the title falls back to "".
# ---------------------------------------------------------------------------

_MAC_BROWSER_APPS = {
    "google chrome",
    "firefox",
    "safari",
    "microsoft edge",
    "brave browser",
    "opera",
}


def _get_active_window_mac() -> Tuple[str, str]:
    from AppKit import NSWorkspace  # type: ignore[import]
    from Quartz import (  # type: ignore[import]
        CGWindowListCopyWindowInfo,
        kCGNullWindowID,
        kCGWindowListOptionOnScreenOnly,
    )

    workspace = NSWorkspace.sharedWorkspace()
    frontmost = workspace.frontmostApplication()
    app_name: str = frontmost.localizedName() or "Unknown"
    pid: int = frontmost.processIdentifier()

    # Walk the on-screen window list to find this app's frontmost window title.
    window_list = CGWindowListCopyWindowInfo(
        kCGWindowListOptionOnScreenOnly, kCGNullWindowID
    )
    window_title = ""
    for win in window_list:
        if win.get("kCGWindowOwnerPID") == pid and win.get("kCGWindowLayer") == 0:
            window_title = win.get("kCGWindowName") or ""
            if window_title:
                break

    if app_name.lower() in _MAC_BROWSER_APPS:
        parts = window_title.split(" - ")
        if len(parts) > 1:
            window_title = " - ".join(parts[:-1])

    return app_name, window_title


# ---------------------------------------------------------------------------
# Platform dispatcher
# ---------------------------------------------------------------------------


def _get_active_window() -> Tuple[str, str]:
    if sys.platform == "win32":
        return _get_active_window_win()
    return _get_active_window_mac()


# ---------------------------------------------------------------------------
# Tracker loop  (runs in its own thread)
# ---------------------------------------------------------------------------


def run(stop_event: Optional[threading.Event] = None) -> None:
    """
    Poll the active window every POLL_INTERVAL_SECONDS and persist changes to
    the database.  Blocks until *stop_event* is set (or KeyboardInterrupt when
    called directly from the CLI).
    """
    if stop_event is None:
        stop_event = threading.Event()

    db.init_db()

    current_app: Optional[str] = None
    current_title: Optional[str] = None
    current_row_id: Optional[int] = None

    log.info("Tracker started — polling every %ds.", config.POLL_INTERVAL_SECONDS)
    print(f"Tracker running (every {config.POLL_INTERVAL_SECONDS}s). Ctrl-C to stop.")

    try:
        while not stop_event.is_set():
            app_name, window_title = _get_active_window()

            # Skip lock screens / empty desktops
            if not app_name or not window_title:
                stop_event.wait(config.POLL_INTERVAL_SECONDS)
                continue

            now = datetime.now()

            if app_name != current_app or window_title != current_title:
                # New window — insert a fresh row via the db layer
                current_row_id = db.insert_activity(app_name, window_title, now)
                current_app = app_name
                current_title = window_title
                log.debug("Window: [%s] %s", app_name, window_title)
                print(f"  → [{app_name}] {window_title}")
            else:
                # Same window — heartbeat update
                db.update_heartbeat(current_row_id, now)

            stop_event.wait(config.POLL_INTERVAL_SECONDS)

    except KeyboardInterrupt:
        print("\nTracking stopped.")
    finally:
        log.info("Tracker stopped.")


# ---------------------------------------------------------------------------
# CLI stats (preserved from original tracker.py)
# ---------------------------------------------------------------------------


def show_stats(period: str) -> None:
    """Print a formatted screen-time table for the requested period."""
    now = datetime.now()
    if period == "today":
        since = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == "week":
        since = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(
            days=now.weekday()
        )
    elif period == "month":
        since = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    else:
        since = datetime.min

    results = db.get_stats(since)

    W = 90
    print(f"\n--- Statistics: {period.upper()} ---")
    print(f"{'APP NAME':<30} | {'WINDOW / SITE':<{W}} | TIME")
    print("-" * (30 + W + 12))

    for app, title, seconds in results:
        time_str = str(timedelta(seconds=seconds))
        if len(title) > W:
            title = title[: W - 3] + "..."
        print(f"{app:<30} | {title:<{W}} | {time_str}")

    print("-" * (30 + W + 12))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AI Buddy — Activity Tracker")
    parser.add_argument(
        "--track", action="store_true", help="Start tracking (foreground)"
    )
    parser.add_argument(
        "--stats",
        choices=["today", "week", "month", "all"],
        help="Show screen-time statistics",
    )
    args = parser.parse_args()

    if args.track:
        run()
    elif args.stats:
        db.init_db()
        show_stats(args.stats)
    else:
        parser.print_help()
