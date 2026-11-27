"""API keys belong to whoever is using the app — never to the app itself.

KEY_MODE=local   (default, desktop/PC): keys the user enters in Settings are saved to .env on THEIR computer.
KEY_MODE=browser (public website):      each visitor's keys stay in their own browser and are sent with
                                        their requests only. The server never stores them and ignores
                                        any keys of its own.
"""
import contextvars
import os

NAMES = ("PEXELS_API_KEY", "PIXABAY_API_KEY", "OPENAI_API_KEY", "JAMENDO_CLIENT_ID")
_request_keys: contextvars.ContextVar = contextvars.ContextVar("request_keys", default=None)


def mode() -> str:
    return "browser" if os.getenv("KEY_MODE", "local").lower() == "browser" else "local"


def get(name: str) -> str:
    supplied = _request_keys.get() or {}
    if mode() == "browser":
        return (supplied.get(name) or "").strip()
    return (supplied.get(name) or os.getenv(name) or "").strip()


def use(keys: dict | None):
    """Bind a visitor's keys to the current request / render thread."""
    clean = {k: str(v).strip() for k, v in (keys or {}).items() if k in NAMES and v}
    return _request_keys.set(clean)
