"""Getting song audio legally: free Creative Commons music from Jamendo, or a link to a file you own.

ShadowLyrics never rips audio from YouTube, Spotify or similar services.
"""
from __future__ import annotations

import ipaddress
import os
import re
import socket
from urllib.parse import parse_qs, urlparse

import requests

from . import keys as K

JAMENDO_API = "https://api.jamendo.com/v3.0/tracks/"
UA = {"User-Agent": "ShadowLyrics/1.0 (Shadow Creative Studio)"}


# ---------------------------------------------------------------- Creative Commons licences
def describe_licence(url: str) -> dict:
    """Read a Creative Commons licence URL and say what it allows for a lyric video."""
    u = (url or "").lower()
    m = re.search(r"/licenses/([a-z\-]+)/([\d.]+)", u)
    code = m.group(1) if m else ""
    version = m.group(2) if m else ""
    parts = code.split("-") if code else []
    commercial = "nc" not in parts
    derivatives = "nd" not in parts
    name = f"CC {code.upper()} {version}".strip() if code else "Creative Commons"
    if not derivatives:
        verdict = ("No Derivatives: putting this music into a video counts as adapting it, which this licence "
                   "doesn't allow. Personal use only.")
        publish = False
    elif not commercial:
        verdict = "Non-commercial: you can publish it with credit, but don't monetize the video or use it in ads."
        publish = True
    else:
        verdict = "Free to publish (including commercially), as long as you credit the artist."
        publish = True
    return {"name": name, "url": url, "commercial": commercial, "derivatives": derivatives,
            "can_publish": publish, "verdict": verdict}


# ---------------------------------------------------------------- Jamendo
def _jamendo_key() -> str:
    key = K.get("JAMENDO_CLIENT_ID")
    if not key:
        raise RuntimeError("Add your own free Jamendo key under ⚙ My API keys to search free music.")
    return key


def _track(d: dict) -> dict:
    lic = describe_licence(d.get("license_ccurl", ""))
    info = d.get("musicinfo") or {}
    title, artist = d.get("name", ""), d.get("artist_name", "")
    return {
        "id": str(d.get("id")), "title": title, "artist": artist, "album": d.get("album_name", ""),
        "duration": d.get("duration"), "preview": d.get("audio", ""), "page": d.get("shareurl", ""),
        "image": d.get("image") or d.get("album_image", ""),
        "vocal": info.get("vocalinstrumental") == "vocal", "lang": info.get("lang", ""),
        "downloadable": bool(d.get("audiodownload_allowed", True)),
        "licence": lic,
        "credit": f'Music: "{title}" by {artist} (Jamendo, {lic["name"]})',
    }


def search_jamendo(query: str, vocal_only: bool = True, limit: int = 20) -> list[dict]:
    params = {"client_id": _jamendo_key(), "format": "json", "limit": limit, "search": query,
              "include": "licenses musicinfo", "audioformat": "mp32", "audiodlformat": "mp32"}
    if vocal_only:
        params["vocalinstrumental"] = "vocal"
    r = requests.get(JAMENDO_API, params=params, headers=UA, timeout=20)
    r.raise_for_status()
    data = r.json()
    status = (data.get("headers") or {}).get("status")
    if status and status != "success":
        raise RuntimeError((data.get("headers") or {}).get("error_message") or "Jamendo search failed")
    return [_track(d) for d in data.get("results", [])]


def get_jamendo_track(track_id: str) -> tuple[dict, str]:
    """Look the track up again by id (never trust a download URL from the browser)."""
    if not str(track_id).isdigit():
        raise RuntimeError("Bad track id")
    r = requests.get(JAMENDO_API, params={"client_id": _jamendo_key(), "format": "json", "id": track_id,
                                          "include": "licenses musicinfo", "audioformat": "mp32",
                                          "audiodlformat": "mp32"}, headers=UA, timeout=20)
    r.raise_for_status()
    res = r.json().get("results", [])
    if not res:
        raise RuntimeError("That track isn't available any more.")
    d = res[0]
    urls = []
    if d.get("audiodownload_allowed", True) and d.get("audiodownload"):
        urls.append(d["audiodownload"])
    if d.get("audio"):
        urls.append(d["audio"])  # the stream used for previews — a reliable fallback
    return _track(d), urls


# ---------------------------------------------------------------- links you own
def normalise_link(url: str) -> str:
    """Turn common share links into direct-download links."""
    u = url.strip()
    p = urlparse(u)
    host = p.netloc.lower()
    if "drive.google.com" in host:
        m = re.search(r"/file/d/([\w-]+)", p.path)
        fid = m.group(1) if m else (parse_qs(p.query).get("id") or [""])[0]
        if fid:
            return f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t"
    if "dropbox.com" in host:
        u = re.sub(r"([?&])dl=0", r"\1dl=1", u)
        if "dl=1" not in u and "raw=1" not in u:
            u += ("&" if "?" in u else "?") + "dl=1"
        return u
    if "onedrive.live.com" in host or "1drv.ms" in host:
        return u + ("&" if "?" in u else "?") + "download=1"
    return u


BLOCKED_HOSTS = ("youtube.com", "youtu.be", "spotify.com", "music.apple.com", "soundcloud.com",
                 "tiktok.com", "instagram.com", "facebook.com", "deezer.com", "tidal.com")


def check_link(url: str):
    """Only public http(s) file links — no streaming services, no local/private network addresses."""
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise RuntimeError("Paste a full link starting with https://")
    host = p.hostname.lower()
    if any(host == b or host.endswith("." + b) for b in BLOCKED_HOSTS):
        raise RuntimeError("ShadowLyrics can't take audio from streaming sites like YouTube or Spotify. "
                           "Use a direct link to an audio file you own, or Find free music.")
    try:
        infos = socket.getaddrinfo(host, p.port or (443 if p.scheme == "https" else 80))
    except socket.gaierror:
        raise RuntimeError("That web address couldn't be found.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise RuntimeError("That link points to a private network address, which isn't allowed.")


AUDIO_TYPES = {"audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/wav": ".wav", "audio/x-wav": ".wav",
               "audio/wave": ".wav", "audio/flac": ".flac", "audio/x-flac": ".flac", "audio/mp4": ".m4a",
               "audio/x-m4a": ".m4a", "audio/aac": ".aac", "audio/ogg": ".ogg"}


def download_audio(url: str, dest_base: str, max_mb: int, check=True) -> str:
    """Download to dest_base + extension; returns the saved path."""
    if check:
        check_link(url)
    with requests.get(url, stream=True, timeout=60, headers=UA, allow_redirects=True) as r:
        if check and r.url != url:
            check_link(r.url)  # re-check where redirects ended up
        if r.status_code in (401, 403):
            raise RuntimeError("Access denied — make sure the file is shared as 'Anyone with the link'.")
        r.raise_for_status()
        ctype = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
        it = r.iter_content(1 << 16)
        first = next(it, b"")
        if not looks_like_audio(first):  # judge by the bytes, not the (often wrong) label
            raise RuntimeError("That link opens a web page, not an audio file. Use the file's direct or "
                               "'Anyone with the link' share link.")
        ext = AUDIO_TYPES.get(ctype) or os.path.splitext(urlparse(r.url).path)[1].lower()
        if ext not in (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"):
            cd = r.headers.get("content-disposition", "")
            m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', cd)
            ext = os.path.splitext(m.group(1))[1].lower() if m else ".mp3"
        path = dest_base + ext
        size = 0
        with open(path, "wb") as f:
            import itertools
            for chunk in itertools.chain([first], it):
                size += len(chunk)
                if size > max_mb * 1024 * 1024:
                    f.close()
                    os.remove(path)
                    raise RuntimeError(f"That file is larger than {max_mb} MB.")
                f.write(chunk)
    return path


def looks_like_audio(head: bytes) -> bool:
    h = head[:64]
    if not h:
        return False
    if h.lstrip()[:1] in (b"<", b"{"):          # HTML / JSON error pages
        return False
    return (h.startswith(b"ID3") or h[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2", b"\xff\xfa")
            or h[:2] == b"\xff\xf1" or h[:2] == b"\xff\xf9"                # MP3 / AAC
            or h.startswith(b"RIFF") or h.startswith(b"fLaC") or h.startswith(b"OggS")
            or h[4:8] == b"ftyp")                                               # WAV / FLAC / OGG / M4A


def link_name(url: str) -> str:
    name = os.path.basename(urlparse(url).path) or "audio"
    return re.sub(r"[^\w .()\-]", "", name)[:80] or "audio"
