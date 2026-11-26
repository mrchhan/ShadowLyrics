#!/usr/bin/env bash
# ShadowLyrics launcher for macOS / Linux
cd "$(dirname "$0")"
command -v ffmpeg >/dev/null || { echo "FFmpeg not found. Install it: brew install ffmpeg  (Mac)  /  sudo apt install ffmpeg  (Linux)"; exit 1; }
PY=$(command -v python3 || command -v python)
[ -z "$PY" ] && { echo "Python 3.10+ is needed: https://www.python.org/downloads/"; exit 1; }
if [ ! -d .venv ]; then
  echo "First run: setting up ShadowLyrics..."
  "$PY" -m venv .venv && .venv/bin/pip install --upgrade pip && .venv/bin/pip install -r requirements.txt || exit 1
  .venv/bin/pip install -r requirements-optional.txt || echo "Optional extras skipped — the app still works."
fi
[ -f .env ] || cp .env.example .env
.venv/bin/python desktop.py
