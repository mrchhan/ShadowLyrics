"""Run ShadowLyrics as a desktop app: starts the engine locally and opens it in its own window."""
import os
import socket
import threading
import time
import webbrowser

from engine.paths import RES  # noqa: F401  (sets up paths/logging for the installed app)
import uvicorn

from app import app


def free_port(pref=8765):
    for p in [pref] + list(range(8766, 8800)):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    return pref


if __name__ == "__main__":
    port = free_port(int(os.getenv("PORT", "8765")))
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.1)
    url = f"http://127.0.0.1:{port}"
    print(f"ShadowLyrics is running at {url}")
    opened = False
    try:
        import webview  # pip install pywebview  → native window
        here = RES
        # Windows needs an .ico for the window icon (a .png crashes the window); other systems use the .png
        icon = os.path.join(here, "assets", "icon.ico" if os.name == "nt" else "icon.png")
        webview.create_window("ShadowLyrics", url, width=1320, height=900, min_size=(900, 640))
        try:
            webview.start(icon=icon) if os.path.exists(icon) else webview.start()
        except TypeError:
            webview.start()
        opened = True
    except Exception as e:  # window extra missing or not supported on this PC → use the browser
        print(f"(Opening in your web browser instead of an app window: {type(e).__name__})")
    if not opened:
        webbrowser.open(url)
        print("Leave this window open while you use ShadowLyrics. Close it (or press Ctrl+C) to quit.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
