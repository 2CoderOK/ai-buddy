"""
AI Buddy — LLM analysis layer.

Loads the GGUF model once, then fires an analysis every
ANALYSIS_INTERVAL_MINUTES and sends the result as a notification.

Module API (used by main.py):
    buddy.run(stop_event)
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta
from typing import List, Optional, Tuple

import config
import db
import notifier
import pause_state

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Module-level LLM state (loaded once, reused across analysis cycles)
# ---------------------------------------------------------------------------
_llm = None
_llm_ready = threading.Event()  # set when model is fully loaded


# ---------------------------------------------------------------------------
# Model management
# ---------------------------------------------------------------------------


def _load_model() -> bool:
    """Load the GGUF model.  Returns True on success."""
    global _llm

    if not config.MODEL_PATH.exists():
        msg = (
            f"Model not found at:\n{config.MODEL_PATH}\n\n"
            "Download Qwen 3.5 2B Q4_K_M GGUF from "
            "https://huggingface.co/unsloth/Qwen3.5-2B-GGUF "
            "and place it in the models/ folder."
        )
        log.error(msg)
        notifier.send(f"{config.APP_NAME} — Model Missing", msg)
        return False

    try:
        from llama_cpp import Llama  # type: ignore[import]

        log.info("Loading model: %s …", config.MODEL_PATH.name)
        notifier.send(
            config.APP_NAME, "Loading AI model… this takes ~30 s on first run."
        )

        _llm = Llama(
            model_path=str(config.MODEL_PATH),
            n_ctx=config.N_CTX,
            n_threads=config.N_THREADS,
            verbose=False,
        )
        log.info("Model loaded successfully.")
        return True

    except Exception:
        log.exception("Failed to load model.")
        notifier.send(
            f"{config.APP_NAME} — Error", "Could not load AI model. Check buddy.log."
        )
        return False


# ---------------------------------------------------------------------------
# Schedule helpers
# ---------------------------------------------------------------------------


def _build_schedule_table() -> str:
    """Render config.WORKING_HOURS as a Markdown table for the system prompt."""
    lines = [
        "| Day | Working hours | Off hours |",
        "|-----|--------------|-----------|",
    ]
    for day, hours in config.WORKING_HOURS.items():
        if hours is None:
            lines.append(f"| {day} | — (always off) | all day |")
        elif hours == "flexible":
            lines.append(f"| {day} | flexible — treat any activity as optional | — |")
        else:
            start, end = hours
            lines.append(
                f"| {day} | {start:02d}:00 – {end:02d}:00 | "
                f"before {start:02d}:00 and after {end:02d}:00 |"
            )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Prompt building
# ---------------------------------------------------------------------------


def _fmt_duration(seconds: int) -> str:
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m}m"
    if m:
        return f"{m}m {s}s"
    return f"{s}s"


def _fmt_rows(rows: List[Tuple[str, str, int]], limit: int = 10) -> str:
    if not rows:
        return "  (no activity recorded)"
    lines = []
    for app, title, secs in rows[:limit]:
        lines.append(f"  • {app} — {title[:70]} ({_fmt_duration(secs)})")
    return "\n".join(lines)


def _build_user_message(
    recent: List[Tuple[str, str, int]],
    daily: List[Tuple[str, str, int]],
    now: datetime,
) -> str:
    return (
        f"Current time: {now.strftime('%A, %Y-%m-%d %H:%M')}\n\n"
        f"[Last {config.ANALYSIS_LOOKBACK_MINUTES} minutes]\n"
        f"{_fmt_rows(recent)}\n\n"
        f"[Today's totals]\n"
        f"{_fmt_rows(daily)}"
    )


# ---------------------------------------------------------------------------
# LLM inference
# ---------------------------------------------------------------------------


def _query_llm(user_message: str) -> Optional[str]:
    if _llm is None:
        return None

    system_prompt = config.INSTRUCTIONS_PATH.read_text(encoding="utf-8")
    system_prompt = system_prompt.replace("{{SCHEDULE}}", _build_schedule_table())

    try:
        result = _llm.create_chat_completion(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            max_tokens=config.MAX_TOKENS,
            temperature=config.TEMPERATURE,
        )
        reply: str = result["choices"][0]["message"]["content"].strip()
        # Collapse excessive whitespace / newlines
        return " ".join(reply.split())
    except Exception:
        log.exception("LLM inference error.")
        return None


# ---------------------------------------------------------------------------
# Single analysis cycle
# ---------------------------------------------------------------------------


def _run_analysis() -> None:
    if pause_state.is_paused():
        log.info("Paused — skipping analysis cycle.")
        return

    now = datetime.now()
    recent_since = now - timedelta(minutes=config.ANALYSIS_LOOKBACK_MINUTES)
    day_since = now.replace(hour=0, minute=0, second=0, microsecond=0)

    recent = db.get_summary(recent_since)
    daily = db.get_summary(day_since)

    if not recent and not daily:
        log.info("No activity data — skipping analysis cycle.")
        return

    user_msg = _build_user_message(recent, daily, now)
    log.debug("Prompt sent to LLM:\n%s", user_msg)

    reply = _query_llm(user_msg)
    if reply:
        log.info("Buddy reply: %s", reply)
        notifier.send(config.APP_NAME, reply)
    else:
        log.warning("LLM returned no reply.")


# ---------------------------------------------------------------------------
# Main blocking loop  (called from its own daemon thread in main.py)
# ---------------------------------------------------------------------------


def run(stop_event: threading.Event) -> None:
    """Load the model, then fire analyses at the configured interval."""
    if not _load_model():
        return  # already sent an error notification

    notifier.send(
        config.APP_NAME,
        f"Ready! I'll check in every {config.ANALYSIS_INTERVAL_MINUTES} min. "
        "Stay focused.",
    )

    interval_secs = config.ANALYSIS_INTERVAL_MINUTES * 60

    # Wait for the first full interval before the first analysis so the
    # tracker has meaningful data to report on.
    stop_event.wait(interval_secs)

    while not stop_event.is_set():
        try:
            _run_analysis()
        except Exception:
            log.exception("Unexpected error in analysis cycle.")
        stop_event.wait(interval_secs)

    log.info("Buddy loop stopped.")
