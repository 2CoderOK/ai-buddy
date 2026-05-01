"""
AI Buddy — central configuration.
Edit values here to tune every aspect of the app without touching logic files.
"""

from pathlib import Path

# Project root — one level above this file (src/)
BASE_DIR = Path(__file__).parent.parent

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
DB_PATH = BASE_DIR / "data" / "activity_tracker.db"

# ---------------------------------------------------------------------------
# Tracker  (window-sampling thread)
# ---------------------------------------------------------------------------
POLL_INTERVAL_SECONDS: int = 10  # How often the active window is sampled

# ---------------------------------------------------------------------------
# Buddy / LLM analysis
# ---------------------------------------------------------------------------
ANALYSIS_INTERVAL_MINUTES: int = 10  # How often the buddy checks in
ANALYSIS_LOOKBACK_MINUTES: int = 10  # "Recent" window shown to the LLM
DAILY_LOOKBACK_HOURS: int = 10  # "Today's total" context window

# Path to the GGUF model file.
# Download: https://huggingface.co/unsloth/Qwen3.5-2B-GGUF
# Recommended file :  Qwen3.5-2B-Q4_K_M.gguf  (~1.3 GB)
# To use a larger/GPU model, update MODEL_PATH and see README for llama-cpp
# GPU build instructions.
MODEL_PATH = BASE_DIR / "models" / "Qwen3.5-2B-Q4_K_M.gguf"

N_CTX: int = 4096  # Context window (tokens)
N_THREADS: int = 4  # CPU threads for llama.cpp inference
MAX_TOKENS: int = 180  # Max reply length — keeps notifications concise
TEMPERATURE: float = 0.7

# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------
APP_NAME: str = "AI Buddy"
NOTIFICATION_DURATION: int = 8  # Seconds the toast stays visible

# ---------------------------------------------------------------------------
# Agent personality
# ---------------------------------------------------------------------------
# Path to the Markdown file that holds the LLM system prompt.
INSTRUCTIONS_PATH = BASE_DIR / "AGENT.md"

# Optionally set your name so the buddy can address you personally.
USER_NAME: str = "Friend"

# ---------------------------------------------------------------------------
# Working hours
# ---------------------------------------------------------------------------
# Controls when the buddy coaches you vs. stays silent.
# Format per day:
#   (start_hour, end_hour)  — working window (24-hour integers)
#   None                    — fully off; no coaching at all
#   "flexible"              — relaxed day; no pressure, but activity is acknowledged
#
# Defaults match a Mon–Thu 10-22 / Fri 10-18 / Sat off / Sun flexible schedule.
WORKING_HOURS: dict = {
    "Monday": (10, 22),
    "Tuesday": (10, 22),
    "Wednesday": (10, 22),
    "Thursday": (10, 22),
    "Friday": (10, 18),
    "Saturday": None,  # Always off — no coaching
    "Sunday": "flexible",  # Optional — no pressure
}

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOG_PATH = BASE_DIR / "logs" / "buddy.log"
LOG_LEVEL: str = "INFO"  # DEBUG | INFO | WARNING | ERROR
