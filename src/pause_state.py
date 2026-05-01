"""
AI Buddy — shared pause state.

main.py writes to this module; buddy.py reads from it to skip notifications
while the user has paused the app.
"""

from __future__ import annotations

import threading
from datetime import datetime

_lock = threading.Lock()
# None  → running normally
# True  → paused indefinitely
# datetime → paused until that moment
_until = None  # type: None | bool | datetime


def is_paused() -> bool:
    """Return True if notifications are currently suppressed."""
    global _until
    with _lock:
        if _until is None:
            return False
        if _until is True:
            return True
        if datetime.now() >= _until:
            _until = None
            return False
        return True


def pause_for_minutes(minutes: int) -> None:
    global _until
    from datetime import timedelta

    with _lock:
        _until = datetime.now() + timedelta(minutes=minutes)


def pause_indefinitely() -> None:
    global _until
    with _lock:
        _until = True


def resume() -> None:
    global _until
    with _lock:
        _until = None


def get_raw():
    """Return the raw _until value (for status label rendering), clearing if expired."""
    global _until
    with _lock:
        if isinstance(_until, datetime) and datetime.now() >= _until:
            _until = None
        return _until
