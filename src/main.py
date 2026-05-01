"""
AI Buddy — main entry point.

Starts two daemon threads (tracker + buddy) and then hands the main thread
to pystray so the app lives in the system tray.

Run with a console (first-run / debugging):
    python main.py

Run silently in the background:
    Windows:  pythonw main.py
    macOS:    python main.py &   (or via a launchd plist)
"""

from __future__ import annotations

import logging
import sys
import threading

if sys.platform not in ("win32", "darwin"):
    print(f"Unsupported platform: {sys.platform}")
    sys.exit(1)

import config

# ---------------------------------------------------------------------------
# Logging setup  (must happen before importing project modules that log)
# ---------------------------------------------------------------------------
config.LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(config.LOG_PATH, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger(__name__)

import tracker  # noqa: E402 — imported after logging is ready
import buddy  # noqa: E402
import notifier  # noqa: E402
import pause_state  # noqa: E402

# ---------------------------------------------------------------------------
# Shared stop signal
# ---------------------------------------------------------------------------
_stop = threading.Event()


# ---------------------------------------------------------------------------
# System-tray icon helpers
# ---------------------------------------------------------------------------


def _make_icon_image():
    """Generate a simple coloured circle icon via Pillow."""
    from PIL import Image, ImageDraw, ImageFont  # type: ignore[import]

    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Blue circle background
    draw.ellipse([2, 2, size - 2, size - 2], fill=(59, 130, 246, 255))

    # White "AI" text — try a real font, fall back gracefully
    try:
        font = ImageFont.truetype("arial.ttf", 20)
        draw.text((13, 18), "AI", fill="white", font=font)
    except Exception:
        # Pillow's built-in bitmap font (tiny but always available)
        draw.text((18, 22), "AI", fill="white")

    return img


def _on_quit(icon, _item) -> None:
    log.info("Quit requested from system tray.")
    _stop.set()
    icon.stop()


# ---------------------------------------------------------------------------
# Pause helpers
# ---------------------------------------------------------------------------


def _is_paused() -> bool:
    return pause_state.is_paused()


def _on_pause_30(icon, _item) -> None:
    pause_state.pause_for_minutes(3)
    log.info("Notifications paused for 30 minutes.")
    icon.update_menu()


def _on_pause(icon, _item) -> None:
    pause_state.pause_indefinitely()
    log.info("Notifications paused indefinitely.")
    icon.update_menu()


def _on_resume(icon, _item) -> None:
    pause_state.resume()
    log.info("Notifications resumed.")
    icon.update_menu()


def _status_label(_item) -> str:
    """Dynamic text for the top status menu item."""
    from datetime import datetime

    pu = pause_state.get_raw()
    if pu is None:
        return f"{config.APP_NAME}  \u2713  Running"
    if pu is True:
        return f"{config.APP_NAME}  \u23f8  Paused"
    # timed pause
    remaining = pu - datetime.now()
    total_secs = max(0, int(remaining.total_seconds()))
    mins, secs = divmod(total_secs, 60)
    resume_str = pu.strftime("%H:%M")
    return f"{config.APP_NAME}  \u23f8  Paused until {resume_str} ({mins}m {secs:02d}s)"


def _run_tray() -> None:
    """Runs on the main thread (required by pystray on all platforms)."""
    try:
        import pystray  # type: ignore[import]
        from pystray import Menu, MenuItem

        image = _make_icon_image()

        def _running(_item=None) -> bool:
            return not _is_paused()

        def _paused(_item=None) -> bool:
            return _is_paused()

        menu = Menu(
            MenuItem(_status_label, None, enabled=False),
            Menu.SEPARATOR,
            MenuItem(
                f"Check-in every {config.ANALYSIS_INTERVAL_MINUTES} min",
                None,
                enabled=False,
            ),
            MenuItem(
                f"Poll every {config.POLL_INTERVAL_SECONDS}s", None, enabled=False
            ),
            Menu.SEPARATOR,
            MenuItem("Pause for 30 min", _on_pause_30, visible=_running),
            MenuItem("Pause", _on_pause, visible=_running),
            MenuItem("Resume", _on_resume, visible=_paused),
            Menu.SEPARATOR,
            MenuItem("Quit", _on_quit),
        )
        icon = pystray.Icon(config.APP_NAME, image, config.APP_NAME, menu)
        log.info("System tray icon created.")

        # Background thread: refreshes the menu every second so the
        # countdown ticks and expired timed-pauses are detected promptly.
        def _menu_ticker() -> None:
            while not _stop.is_set():
                icon.update_menu()
                _stop.wait(1)

        threading.Thread(target=_menu_ticker, name="menu-ticker", daemon=True).start()

        icon.run()  # blocks until icon.stop() is called

    except Exception:
        log.exception("System tray unavailable — running headless. Use Ctrl-C to stop.")
        try:
            _stop.wait()
        except KeyboardInterrupt:
            _stop.set()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    log.info("=" * 60)
    log.info("AI Buddy starting.")
    log.info("  Poll interval : %ds", config.POLL_INTERVAL_SECONDS)
    log.info("  Analysis every: %d min", config.ANALYSIS_INTERVAL_MINUTES)
    log.info("  Model         : %s", config.MODEL_PATH)
    log.info("=" * 60)

    # --- Tracker thread ---
    t_tracker = threading.Thread(
        target=tracker.run,
        args=(_stop,),
        name="tracker",
        daemon=True,
    )
    t_tracker.start()
    log.info("Tracker thread started.")

    # --- Buddy (LLM) thread ---
    # Model loading is slow (~30 s); let it happen in the background so the
    # tray icon appears immediately and the tracker starts right away.
    t_buddy = threading.Thread(
        target=buddy.run,
        args=(_stop,),
        name="buddy",
        daemon=True,
    )
    t_buddy.start()
    log.info("Buddy thread started.")

    # --- System tray (blocks main thread) ---
    _run_tray()

    # --- Graceful shutdown ---
    _stop.set()
    log.info("Waiting for threads to finish…")
    t_tracker.join(timeout=config.POLL_INTERVAL_SECONDS + 2)
    t_buddy.join(timeout=5)
    log.info("AI Buddy stopped.")


if __name__ == "__main__":
    main()
