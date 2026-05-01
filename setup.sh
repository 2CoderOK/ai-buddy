#!/usr/bin/env bash
# AI Buddy — macOS setup script
set -euo pipefail

echo "============================================================"
echo " AI Buddy — Setup (macOS)"
echo "============================================================"
echo

# ------------------------------------------------------------
# 1. Python check
# ------------------------------------------------------------
if ! command -v python3 &> /dev/null; then
    echo "ERROR: python3 not found."
    echo "Install Python 3.10+ from https://python.org or via Homebrew:"
    echo "  brew install python"
    exit 1
fi
PY_VER=$(python3 --version 2>&1)
echo "Found $PY_VER"
echo

# ------------------------------------------------------------
# 2. Virtual environment
# ------------------------------------------------------------
if [ ! -d ".venv" ]; then
    echo "Creating virtual environment (.venv)..."
    python3 -m venv .venv
fi
# shellcheck source=/dev/null
source .venv/bin/activate
echo "Virtual environment active."
echo

# ------------------------------------------------------------
# 3. Standard dependencies
# ------------------------------------------------------------
echo "Installing dependencies..."
pip install --quiet --upgrade pip
pip install -r requirements.txt
echo

# ------------------------------------------------------------
# 4. llama-cpp-python (CPU pre-built wheel)
# ------------------------------------------------------------
echo "Installing llama-cpp-python (CPU build)..."
if pip install llama-cpp-python \
    --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu \
    --quiet 2>/dev/null; then
    echo "llama-cpp-python installed (pre-built wheel)."
else
    echo "Pre-built wheel unavailable — building from source (needs Xcode CLT)..."
    pip install llama-cpp-python
fi
echo

# ------------------------------------------------------------
# 5. macOS permissions reminder
# ------------------------------------------------------------
echo "============================================================"
echo " macOS Permissions"
echo "============================================================"
echo
echo "AI Buddy needs two permissions to work correctly:"
echo
echo "  1. Accessibility (optional but recommended)"
echo "     System Settings → Privacy & Security → Accessibility"
echo "     → add Terminal (or your Python executable)"
echo
echo "  2. Screen Recording — required for window title tracking"
echo "     System Settings → Privacy & Security → Screen Recording"
echo "     → add Terminal (or your Python executable)"
echo
echo "Without Screen Recording, app names are still tracked but"
echo "window titles will be empty for most apps."
echo

# ------------------------------------------------------------
# 6. Model download instructions
# ------------------------------------------------------------
echo "============================================================"
echo " Model Setup"
echo "============================================================"
echo
echo "Download the Qwen 3.5 2B Instruct Q4_K_M GGUF model:"
echo
echo "  URL  : https://huggingface.co/unsloth/Qwen3.5-2B-GGUF"
echo "  File : Qwen3.5-2B-Q4_K_M.gguf  (~1.3 GB)"
echo
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODEL_DIR="$SCRIPT_DIR/models"
mkdir -p "$MODEL_DIR"
mkdir -p "$SCRIPT_DIR/data"
mkdir -p "$SCRIPT_DIR/logs"
echo "Place the downloaded file here:"
echo "  $MODEL_DIR/Qwen3.5-2B-Q4_K_M.gguf"
echo

if [ -f "$MODEL_DIR/Qwen3.5-2B-Q4_K_M.gguf" ]; then
    echo "Model file found — you are good to go!"
else
    echo "Model file NOT found yet. Download it before running AI Buddy."
fi
echo

# ------------------------------------------------------------
# 7. Optional: launch agent (run on login)
# ------------------------------------------------------------
PLIST_PATH="$HOME/Library/LaunchAgents/com.aibuddy.app.plist"
PYTHON_PATH="$(pwd)/.venv/bin/python"
MAIN_PATH="$SCRIPT_DIR/src/main.py"

read -r -p "Add AI Buddy to macOS login items (launchd)? [y/N]: " ADD_LAUNCH
if [[ "$ADD_LAUNCH" =~ ^[Yy]$ ]]; then
    cat > "$PLIST_PATH" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
    "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.aibuddy.app</string>
    <key>ProgramArguments</key>
    <array>
        <string>$PYTHON_PATH</string>
        <string>$MAIN_PATH</string>
    </array>
    <key>WorkingDirectory</key>
    <string>$SCRIPT_DIR</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <false/>
    <key>StandardOutPath</key>
    <string>$SCRIPT_DIR/logs/buddy.log</string>
    <key>StandardErrorPath</key>
    <string>$SCRIPT_DIR/logs/buddy.log</string>
</dict>
</plist>
PLIST
    launchctl load "$PLIST_PATH"
    echo "Launch agent installed: $PLIST_PATH"
    echo "AI Buddy will start automatically on next login."
    echo "To remove it:"
    echo "  launchctl unload $PLIST_PATH"
    echo "  rm $PLIST_PATH"
fi
echo

echo "============================================================"
echo " Setup complete!"
echo
echo " Activate the venv before running:"
echo "   source .venv/bin/activate"
echo
echo " Start AI Buddy:"
echo "   python src/main.py          # with console"
echo "   python src/main.py &        # background (check logs/buddy.log)"
echo
echo " View stats:"
echo "   python src/tracker.py --stats today"
echo "   python src/tracker.py --stats week"
echo "============================================================"
