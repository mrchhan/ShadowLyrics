"""Run ShadowLyrics as a desktop app: starts the engine locally and opens it in its own window."""
import os
import socket
import threading
import time
import webbrowser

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
    try:
        import webview  # pip install pywebview  → native window
        webview.create_window("ShadowLyrics", url, width=1320, height=900, min_size=(900, 640))
        icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.png")
        try:
            webview.start(icon=icon)  # window icon (Linux/macOS builds; Windows uses the shortcut icon)
        except TypeError:
            webview.start()
    except ImportError:
        print(f"ShadowLyrics is running at {url}  (Ctrl+C to quit)")
        webbrowser.open(url)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
