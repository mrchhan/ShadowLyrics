"""Where ShadowLyrics finds its files.

RES  — read-only app files (fonts, static, assets). Inside the installed .exe these live in the bundle.
HOME — your own files (.env keys, videos, uploads). Installed app: %LOCALAPPDATA%\\ShadowLyrics.
       Running from the source folder: the folder itself (as before).
"""
import os
import sys

FROZEN = getattr(sys, "frozen", False)
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = getattr(sys, "_MEIPASS", SRC) if FROZEN else SRC

if FROZEN:
    base = os.getenv("LOCALAPPDATA") or os.path.expanduser("~")
    HOME = os.path.join(base, "ShadowLyrics")
else:
    HOME = SRC
os.makedirs(HOME, exist_ok=True)

# The installer ships its own FFmpeg next to the app — use it unless the user chose another one
_ff = os.path.join(RES, "ffmpeg", "ffmpeg.exe" if os.name == "nt" else "ffmpeg")
if os.path.exists(_ff):
    os.environ.setdefault("FFMPEG_PATH", _ff)
    os.environ.setdefault("FFPROBE_PATH", os.path.join(os.path.dirname(_ff), "ffprobe.exe" if os.name == "nt" else "ffprobe"))

# A windowed .exe has no console: send messages to a log file instead
if FROZEN and (sys.stdout is None or sys.stderr is None):
    _log = open(os.path.join(HOME, "shadowlyrics.log"), "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _log
    sys.stderr = sys.stderr or _log
