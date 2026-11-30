"""ShadowLyrics server — one app for desktop (localhost) and web (deployed with APP_PASSWORD)."""
from __future__ import annotations

import base64
import json
import os
import secrets
import shutil
import threading
import time
import traceback
import uuid

from engine.paths import HOME, RES  # noqa: E402  (must come first: sets FFmpeg paths and logging)

ROOT = HOME  # your files: .env, data


def _load_env():
    p = os.path.join(ROOT, ".env")
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()

from fastapi import FastAPI, File, HTTPException, Request, UploadFile  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from engine import keys as K  # noqa: E402
from engine import lyrics as L  # noqa: E402
from engine import music as M  # noqa: E402
from engine.pipeline import RIGHTS, run_job  # noqa: E402
from engine.render import probe_duration  # noqa: E402

DATA = os.getenv("DATA_DIR", os.path.join(ROOT, "data"))
UPLOADS, JOBS = os.path.join(DATA, "uploads"), os.path.join(DATA, "jobs")
os.makedirs(UPLOADS, exist_ok=True)
os.makedirs(JOBS, exist_ok=True)
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}
MEDIA_EXT = {".mp4", ".mov", ".webm", ".mkv", ".jpg", ".jpeg", ".png", ".webp"}
MAX_MB = int(os.getenv("MAX_UPLOAD_MB", "300"))
PASSWORD = os.getenv("APP_PASSWORD", "")

app = FastAPI(title="ShadowLyrics")
jobs: dict[str, dict] = {}
render_lock = threading.Semaphore(int(os.getenv("MAX_PARALLEL_RENDERS", "1")))


@app.middleware("http")
async def auth(request: Request, call_next):
    """When deployed on the web, protect it (it spends your API credits)."""
    if PASSWORD:
        hdr = request.headers.get("authorization", "")
        ok = False
        if hdr.startswith("Basic "):
            try:
                _, pw = base64.b64decode(hdr[6:]).decode().split(":", 1)
                ok = secrets.compare_digest(pw, PASSWORD)
            except Exception:
                ok = False
        if not ok:
            return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="ShadowLyrics"'})
    K.use(_header_keys(request))
    return await call_next(request)


def _header_keys(request: Request) -> dict:
    """Keys a visitor keeps in their own browser (KEY_MODE=browser), sent per request, never stored."""
    raw = request.headers.get("x-shadowlyrics-keys", "")
    if not raw:
        return {}
    try:
        return json.loads(base64.b64decode(raw).decode("utf-8"))
    except Exception:
        return {}


def _save_upload(f: UploadFile, allowed: set) -> tuple[str, str]:
    ext = os.path.splitext(f.filename or "")[1].lower()
    if ext not in allowed:
        raise HTTPException(400, f"Unsupported file type {ext or '(none)'}")
    uid = uuid.uuid4().hex[:12]
    path = os.path.join(UPLOADS, uid + ext)
    size = 0
    with open(path, "wb") as out:
        while chunk := f.file.read(1 << 20):
            size += len(chunk)
            if size > MAX_MB * 1024 * 1024:
                out.close()
                os.remove(path)
                raise HTTPException(413, f"File larger than {MAX_MB} MB")
            out.write(chunk)
    return uid, path


def _upload_path(uid: str) -> str:
    if not uid or not uid.isalnum():
        raise HTTPException(400, "Bad file id")
    for name in os.listdir(UPLOADS):
        if name.startswith(uid + "."):
            return os.path.join(UPLOADS, name)
    raise HTTPException(404, "Upload not found — please upload again")


# ---------------------------------------------------------------- API
@app.get("/api/config")
def config():
    return {
        "stock": bool(K.get("PEXELS_API_KEY") or K.get("PIXABAY_API_KEY")),
        "ai_images": bool(K.get("OPENAI_API_KEY")),
        "whisper": L.whisper_available(),
        "rights": RIGHTS,
        "languages": L.LANGS,
        "translate": bool(K.get("OPENAI_API_KEY")),
        "key_mode": K.mode(),
    }


# ---------------------------------------------------------------- your own API keys
ENV_PATH = os.path.join(ROOT, ".env")
KEY_TESTS = {
    "PEXELS_API_KEY": ("https://api.pexels.com/videos/search?query=sky&per_page=1", lambda k: {"Authorization": k}, None),
    "PIXABAY_API_KEY": ("https://pixabay.com/api/videos/?q=sky&per_page=3", None, "key"),
    "OPENAI_API_KEY": ("https://api.openai.com/v1/models", lambda k: {"Authorization": f"Bearer {k}"}, None),
    "JAMENDO_CLIENT_ID": ("https://api.jamendo.com/v3.0/tracks/?format=json&limit=1", None, "client_id"),
}


def _write_env(updates: dict):
    """Save keys to .env on THIS computer only (it is in .gitignore, so it never reaches GitHub)."""
    if not os.path.exists(ENV_PATH):
        example = os.path.join(RES, ".env.example")
        shutil.copy(example, ENV_PATH) if os.path.exists(example) else open(ENV_PATH, "w").close()
    lines = open(ENV_PATH, encoding="utf-8").read().splitlines()
    for name, value in updates.items():
        new = f"{name}={value}"
        for i, line in enumerate(lines):
            if line.split("=", 1)[0].strip() == name:
                lines[i] = new
                break
        else:
            lines.append(new)
        if value:
            os.environ[name] = value
        else:
            os.environ.pop(name, None)
    with open(ENV_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


@app.get("/api/settings")
def get_settings():
    out = {"mode": K.mode(), "can_edit": K.mode() == "local" and os.getenv("ALLOW_SETTINGS_EDIT", "1") != "0",
           "keys": {}}
    for n in K.NAMES:
        v = os.getenv(n, "") if K.mode() == "local" else ""
        out["keys"][n] = {"set": bool(v), "hint": ("…" + v[-4:]) if len(v) > 8 else ""}
    return out


@app.post("/api/settings")
def save_settings(body: dict):
    if K.mode() != "local" or os.getenv("ALLOW_SETTINGS_EDIT", "1") == "0":
        raise HTTPException(403, "Keys can't be saved on this server — they stay in your browser instead.")
    updates = {n: str(body[n]).strip() for n in K.NAMES if n in body and str(body[n]).strip()}
    for n in body.get("clear", []):
        if n in K.NAMES:
            updates[n] = ""
    _write_env(updates)
    return get_settings()


@app.post("/api/settings/test")
def test_key(body: dict):
    import requests as rq
    name = body.get("name")
    if name not in KEY_TESTS:
        raise HTTPException(400, "Unknown key")
    key = (body.get("value") or "").strip() or K.get(name)
    if not key:
        return {"ok": False, "message": "No key entered yet."}
    url, hdr, param = KEY_TESTS[name]
    try:
        r = rq.get(url + (f"&{param}={key}" if param else ""), headers=hdr(key) if hdr else None, timeout=20)
    except Exception as e:
        return {"ok": False, "message": f"Couldn't reach the service: {e}"}
    if r.ok and name == "JAMENDO_CLIENT_ID":
        h = (r.json().get("headers") or {})
        if h.get("status") != "success":
            return {"ok": False, "message": "Key was rejected — check you copied the Client ID."}
    if r.ok:
        return {"ok": True, "message": "Key works ✓"}
    if r.status_code in (401, 403):
        return {"ok": False, "message": "Key was rejected — check you copied all of it."}
    if r.status_code == 429:
        return {"ok": True, "message": "Key works, but you've hit the service's rate limit for now."}
    return {"ok": False, "message": f"Service answered {r.status_code}: {r.text[:120]}"}


@app.post("/api/audio")
def upload_audio(file: UploadFile = File(...)):
    uid, path = _save_upload(file, AUDIO_EXT)
    try:
        dur = probe_duration(path)
    except Exception:
        os.remove(path)
        raise HTTPException(400, "Couldn't read that audio file")
    return {"id": uid, "duration": dur, "name": file.filename}


def _register_audio(path: str, name: str) -> dict:
    try:
        dur = probe_duration(path)
    except Exception:
        os.remove(path)
        raise HTTPException(400, "That file isn't audio ShadowLyrics can read (try MP3, WAV, M4A or FLAC).")
    return {"id": os.path.basename(path).split(".")[0], "duration": dur, "name": name}


@app.post("/api/audio/url")
def audio_from_link(body: dict):
    """Fetch audio from a direct link the user owns (Google Drive, Dropbox, OneDrive, their website)."""
    raw = (body.get("url") or "").strip()
    try:
        url = M.normalise_link(raw)
        path = M.download_audio(url, os.path.join(UPLOADS, uuid.uuid4().hex[:12]), MAX_MB)
    except Exception as e:
        raise HTTPException(400, str(e))
    return _register_audio(path, M.link_name(raw))


@app.get("/api/music/search")
def music_search(q: str = "", vocal: int = 1):
    try:
        return {"results": M.search_jamendo(q, bool(vocal))}
    except Exception as e:
        raise HTTPException(400, str(e))


@app.post("/api/music/fetch")
def music_fetch(body: dict):
    """Download a Jamendo track (looked up again by id) and return it with its licence details."""
    try:
        track, urls = M.get_jamendo_track(str(body.get("id", "")))
        if not urls:
            raise RuntimeError("This track can't be downloaded.")
        path, last = None, None
        for url in urls:  # download link first, then the preview stream
            try:
                path = M.download_audio(url, os.path.join(UPLOADS, uuid.uuid4().hex[:12]), MAX_MB, check=False)
                break
            except Exception as e:
                last = e
        if not path:
            raise RuntimeError(f"Couldn't download this track from Jamendo ({last}). Try another song.")
    except Exception as e:
        raise HTTPException(400, str(e))
    audio = _register_audio(path, f"{track['artist']} - {track['title']}")
    lic = track["licence"]
    audio["track"] = track
    audio["rights"] = "cc" if lic["can_publish"] else "personal"
    audio["rights_note"] = f"{lic['name']} {lic['url']} | Track: {track['page']}"
    return audio


@app.post("/api/media")
def upload_media(files: list[UploadFile] = File(...)):
    return {"ids": [_save_upload(f, MEDIA_EXT)[0] for f in files]}


@app.get("/api/lyrics/search")
def lyrics_search(q: str = "", artist: str = "", title: str = ""):
    try:
        return {"results": L.search_lrclib(q, artist, title)}
    except Exception as e:
        raise HTTPException(502, f"Lyrics search failed: {e}")


@app.post("/api/transcribe")
def transcribe(body: dict):
    path = _upload_path(body.get("audio_id", ""))
    try:
        lines = L.transcribe(path, body.get("engine", "auto"), language=body.get("language"))
        lines = L.finalize(lines, probe_duration(path))
    except Exception as e:
        raise HTTPException(500, str(e))
    return {"lrc": L.to_lrc(lines), "lines": len(lines)}


@app.post("/api/translate")
def translate(body: dict):
    try:
        return {"text": L.translate_text(body.get("text", ""), body.get("target", "en"), body.get("source", "auto"))}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/api/render")
def render(body: dict, request: Request):
    audio = _upload_path(body.get("audio_id", ""))
    if body.get("rights") not in RIGHTS:
        raise HTTPException(400, "Please choose the music rights basis for this video.")
    settings = dict(body)
    settings["media_paths"] = [_upload_path(i) for i in body.get("media_ids", [])]
    jid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    jdir = os.path.join(JOBS, jid)
    os.makedirs(jdir)
    job = {"id": jid, "status": "queued", "progress": 0, "stage": "Waiting in queue", "log": [], "video": None,
           "record": None, "error": None}
    jobs[jid] = job

    def log(msg):
        job["log"].append(f"{time.strftime('%H:%M:%S')}  {msg}")
        job["log"] = job["log"][-200:]

    def progress(p, stage):
        job["progress"], job["stage"] = p, stage

    visitor_keys = _header_keys(request)

    def worker():
        K.use(visitor_keys)  # this render uses the requesting person's own keys
        with render_lock:
            job["status"] = "running"
            try:
                video, record = run_job(jdir, audio, settings, log, progress)
                job.update(status="done", video=os.path.basename(video), record=record)
                if os.getenv("KEEP_WORK_FILES", "0") != "1":
                    shutil.rmtree(os.path.join(jdir, "work"), ignore_errors=True)
            except Exception as e:
                log(traceback.format_exc(limit=3))
                job.update(status="error", error=str(e), stage="Failed")
            json.dump({k: v for k, v in job.items()}, open(os.path.join(jdir, "job.json"), "w"), indent=1)

    threading.Thread(target=worker, daemon=True).start()
    return {"id": jid}


def _job(jid):
    if jid in jobs:
        return jobs[jid]
    p = os.path.join(JOBS, os.path.basename(jid), "job.json")
    if os.path.exists(p):
        return json.load(open(p))
    raise HTTPException(404, "Job not found")


@app.get("/api/jobs/{jid}")
def job_status(jid: str):
    return _job(jid)


@app.get("/api/jobs")
def job_list():
    out = []
    for jid in sorted(os.listdir(JOBS), reverse=True)[:30]:
        try:
            j = _job(jid)
            out.append({k: j.get(k) for k in ("id", "status", "video", "progress")})
        except Exception:
            pass
    return {"jobs": out}


@app.get("/api/jobs/{jid}/{kind}")
def job_file(jid: str, kind: str):
    j = _job(jid)
    jdir = os.path.join(JOBS, os.path.basename(jid))
    files = {"video": j.get("video"), "thumb": "thumb.jpg", "lrc": "lyrics.lrc", "rights": "rights.json"}
    name = files.get(kind)
    if not name or not os.path.exists(os.path.join(jdir, name)):
        raise HTTPException(404, "Not ready")
    return FileResponse(os.path.join(jdir, name), filename=name)


app.mount("/", StaticFiles(directory=os.path.join(RES, "static"), html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8765")))
