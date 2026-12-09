#!/usr/bin/env bash
# discord-aux-cord: one-time setup for Linux (Bazzite, Fedora, Ubuntu, SteamOS, ...)
set -e
cd "$(dirname "$0")"

echo
echo "=================================================="
echo "  discord-aux-cord: one-time setup (Linux)"
echo "=================================================="
echo

# ---- 1. Python 3.11+ -------------------------------------------------------
PY=""
for cand in python3 python3.14 python3.13 python3.12 python3.11; do
    if command -v "$cand" >/dev/null 2>&1 &&
       "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
        PY="$cand"; break
    fi
done
if [ -z "$PY" ]; then
    echo "Python 3.11+ not found."
    echo "  Fedora:        sudo dnf install python3"
    echo "  Ubuntu/Debian: sudo apt install python3 python3-venv"
    exit 1
fi
echo "[1/3] Using Python: $($PY --version)"

# ---- 2. Virtual environment + packages ------------------------------------
echo
echo "[2/3] Installing packages (takes a minute the first time)..."
if [ ! -x .venv/bin/python ]; then
    if ! "$PY" -m venv .venv; then
        echo "Couldn't create a virtual environment. On Ubuntu/Debian: sudo apt install python3-venv"
        exit 1
    fi
fi
.venv/bin/python -m pip install --upgrade pip --quiet
.venv/bin/python -m pip install -r requirements.txt --quiet
echo "    Done."

# ---- 3. Audio + voice prerequisites ---------------------------------------
echo
echo "[3/3] Checking audio tools..."
missing=""
command -v pactl >/dev/null 2>&1 || missing="$missing pactl"
if ! command -v parec >/dev/null 2>&1 && ! command -v pw-record >/dev/null 2>&1; then
    missing="$missing parec"
fi
if [ -n "$missing" ]; then
    echo "    Missing:$missing"
    echo "      Fedora:        sudo dnf install pulseaudio-utils"
    echo "      Ubuntu/Debian: sudo apt install pulseaudio-utils"
    exit 1
fi
if ! pactl info >/dev/null 2>&1; then
    echo "    Can't talk to the sound server. Is PipeWire (or PulseAudio) running?"
    exit 1
fi
if ! .venv/bin/python -c 'import discord.opus as o; o._load_default(); import sys; sys.exit(0 if o.is_loaded() else 1)' 2>/dev/null; then
    echo "    The Opus voice codec (libopus) is missing."
    echo "      Fedora:        sudo dnf install opus"
    echo "      Ubuntu/Debian: sudo apt install libopus0"
    exit 1
fi
echo "    All good."
chmod +x start.sh 2>/dev/null || true

echo
echo "=================================================="
echo "  Setup complete! Follow the rest of README.md,"
echo "  then run ./start.sh"
echo "=================================================="
