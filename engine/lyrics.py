"""Lyrics: parse LRC, time plain text, fetch from LRCLIB, transcribe with Whisper,
and align pasted lyrics to the audio using Whisper word timings."""
from __future__ import annotations

import difflib
import os
import re
from dataclasses import dataclass, field, asdict

import requests

from . import keys as K

UA = {"User-Agent": "ShadowLyrics/1.0 (Shadow Creative Studio)"}
TS = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")
WORD_TS = re.compile(r"<\d+:\d+(?:\.\d+)?>")


@dataclass
class Line:
    start: float
    end: float
    text: str
    words: list = field(default_factory=list)  # [[start, end, word], ...]
    alt: str = ""   # second-language text shown with this line
    vis: str = ""   # text used to pick visuals (English if available)

    def to_dict(self):
        return asdict(self)


# ---------------------------------------------------------------- parsing
def is_lrc(text: str) -> bool:
    return bool(TS.search(text or ""))


def parse_lrc(text: str) -> list[Line]:
    stamped = []
    for raw in text.splitlines():
        stamps = TS.findall(raw)
        if not stamps:
            continue
        lyric = WORD_TS.sub("", TS.sub("", raw)).strip()
        for m, s in stamps:
            stamped.append((int(m) * 60 + float(s), lyric))
    stamped.sort(key=lambda x: x[0])
    lines = []
    for i, (t, txt) in enumerate(stamped):
        nxt = stamped[i + 1][0] if i + 1 < len(stamped) else t + 5
        if txt:  # empty stamped lines mark pauses; they only bound the previous line
            lines.append(Line(t, nxt, txt))
    return lines


def plain_lines(text: str) -> list[str]:
    """Non-empty lyric lines, without section headers like [Chorus]."""
    return [l.strip() for l in (text or "").splitlines()
            if l.strip() and not re.fullmatch(r"\[[^\]]*\]", l.strip())]


def plain_to_timed(text: str, duration: float) -> list[Line]:
    """Spread plain lyrics across the song, weighted by line length, with stanza gaps."""
    items = []  # (text or None for stanza break)
    for raw in (text or "").splitlines():
        s = raw.strip()
        if re.fullmatch(r"\[[^\]]*\]", s):  # [Chorus] style headers
            s = ""
        if s:
            items.append(s)
        elif items and items[-1] is not None:
            items.append(None)
    if not items:
        return []
    start = min(8.0, duration * 0.08)
    end = max(start + 5, duration - 4.0)
    weights = [(len(x) + 10) if x else 25 for x in items]
    total = sum(weights)
    t, lines = start, []
    for x, w in zip(items, weights):
        d = (end - start) * w / total
        if x:
            lines.append(Line(t, t + d, x))
        t += d
    return lines


def to_lrc(lines: list[Line]) -> str:
    out = []
    for i, l in enumerate(lines):
        out.append(f"[{_mmss(l.start)}]{l.text}")
        nxt = lines[i + 1].start if i + 1 < len(lines) else None
        if nxt is None or nxt - l.end > 1.0:
            out.append(f"[{_mmss(l.end)}]")
    return "\n".join(out)


def _mmss(t: float) -> str:
    m, s = divmod(max(0.0, t), 60)
    return f"{int(m):02d}:{s:05.2f}"


# ---------------------------------------------------------------- LRCLIB (free, no key)
def search_lrclib(query: str = "", artist: str = "", title: str = "") -> list[dict]:
    params = {"q": query} if query else {"track_name": title, "artist_name": artist}
    r = requests.get("https://lrclib.net/api/search", params=params, headers=UA, timeout=20)
    r.raise_for_status()
    out = []
    for d in r.json()[:15]:
        out.append({
            "id": d.get("id"), "title": d.get("trackName"), "artist": d.get("artistName"),
            "album": d.get("albumName"), "duration": d.get("duration"),
            "synced": bool(d.get("syncedLyrics")), "instrumental": d.get("instrumental"),
            "lyrics": d.get("syncedLyrics") or d.get("plainLyrics") or "",
        })
    out.sort(key=lambda x: not x["synced"])
    return out


# ---------------------------------------------------------------- Whisper
def whisper_available() -> dict:
    local = False
    try:
        import faster_whisper  # noqa: F401
        local = True
    except Exception:
        pass
    return {"local": local, "openai": bool(K.get("OPENAI_API_KEY"))}


def transcribe(audio_path: str, engine: str = "auto", model_size: str | None = None, log=print,
               language: str | None = None) -> list[Line]:
    """language: ISO code hint (en, ur, hi, bn, ar) — helps Whisper pick the right script."""
    avail = whisper_available()
    language = language if language in LANGS and language != "roman" else None
    if engine == "auto":
        engine = "local" if avail["local"] else "openai" if avail["openai"] else None
    if engine == "local":
        return _transcribe_local(audio_path, model_size or os.getenv("WHISPER_MODEL", "small"), log, language)
    if engine == "openai":
        return _transcribe_openai(audio_path, log, language)
    raise RuntimeError("No transcription engine. Install faster-whisper or set OPENAI_API_KEY.")


_MODELS = {}


def _whisper_model(size):
    """Load once and reuse (loading takes several seconds; the first ever load downloads ~500 MB)."""
    from faster_whisper import WhisperModel
    if size not in _MODELS:
        _MODELS[size] = WhisperModel(size, device="auto", compute_type="default")
    return _MODELS[size]


def _decode_for_whisper(audio_path):
    """Decode with FFmpeg to 16 kHz mono float32 — avoids PyAV version problems inside faster-whisper."""
    import subprocess
    import numpy as np
    ffmpeg = os.getenv("FFMPEG_PATH", "ffmpeg")
    p = subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-i", audio_path, "-f", "f32le", "-ac", "1",
                        "-ar", "16000", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0 or not p.stdout:
        raise RuntimeError("Couldn't read the audio for transcription: " + p.stderr.decode(errors="ignore")[-300:])
    return np.frombuffer(p.stdout, dtype=np.float32).copy()


def _transcribe_local(audio_path, size, log, language=None):
    from faster_whisper import WhisperModel
    log(f"Transcribing locally with Whisper '{size}' (first run downloads the model)…")
    model = _whisper_model(size)
    log("Reading the audio…")
    audio = _decode_for_whisper(audio_path)
    log("Listening to the vocals…")
    segs, _info = model.transcribe(audio, word_timestamps=True, vad_filter=True, language=language)
    lines = []
    for s in segs:
        words = [[w.start, w.end, w.word.strip()] for w in (s.words or []) if w.word.strip()]
        lines.extend(_split_segment(Line(s.start, s.end, s.text.strip(), words)))
    return lines


def _transcribe_openai(audio_path, log, language=None):
    key = K.get("OPENAI_API_KEY")
    if os.path.getsize(audio_path) > 25 * 1024 * 1024:
        raise RuntimeError("OpenAI transcription limit is 25 MB — use an MP3 or local Whisper.")
    log("Transcribing with OpenAI Whisper…")
    with open(audio_path, "rb") as f:
        r = requests.post(
            "https://api.openai.com/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {key}"},
            files={"file": (os.path.basename(audio_path), f)},
            data=[("model", "whisper-1"), ("response_format", "verbose_json"),
                  ("timestamp_granularities[]", "word"), ("timestamp_granularities[]", "segment")]
                 + ([("language", language)] if language else []),
            timeout=900,
        )
    r.raise_for_status()
    d = r.json()
    words = [[w["start"], w["end"], w["word"].strip()] for w in d.get("words", [])]
    lines = []
    for s in d.get("segments", []):
        ws = [w for w in words if w[0] >= s["start"] - 0.05 and w[1] <= s["end"] + 0.05]
        lines.extend(_split_segment(Line(s["start"], s["end"], s["text"].strip(), ws)))
    return lines


def _split_segment(line: Line, max_words: int = 8) -> list[Line]:
    """Whisper segments can be long sentences; break them into lyric-sized lines."""
    if len(line.words) <= max_words:
        return [line] if line.text else []
    out, chunk = [], []
    for w in line.words:
        chunk.append(w)
        if len(chunk) >= max_words or w[2].endswith((",", ".", "?", "!")) and len(chunk) >= 3:
            out.append(Line(chunk[0][0], chunk[-1][1], " ".join(x[2] for x in chunk), chunk))
            chunk = []
    if chunk:
        out.append(Line(chunk[0][0], chunk[-1][1], " ".join(x[2] for x in chunk), chunk))
    return out


# ---------------------------------------------------------------- alignment
def _norm(w: str) -> str:
    return re.sub(r"[^a-z0-9؀-ۿऀ-ॿ']", "", w.lower())


def align_to_audio(lyric_lines: list[str], heard: list[Line], duration: float) -> list[Line]:
    """Give pasted (correct) lyrics the timing Whisper heard in the audio."""
    hw = [w for l in heard for w in l.words] or [
        [l.start + (l.end - l.start) * i / max(1, len(l.text.split())),
         l.start + (l.end - l.start) * (i + 1) / max(1, len(l.text.split())), t]
        for l in heard for i, t in enumerate(l.text.split())]
    lw, owner = [], []
    for li, text in enumerate(lyric_lines):
        for w in text.split():
            lw.append(_norm(w))
            owner.append(li)
    sm = difflib.SequenceMatcher(None, lw, [_norm(w[2]) for w in hw], autojunk=False)
    match = {}
    for a, b, n in sm.get_matching_blocks():
        for k in range(n):
            match[a + k] = b + k
    lines: list[Line | None] = []
    for li, text in enumerate(lyric_lines):
        idx = [i for i, o in enumerate(owner) if o == li]
        hits = [match[i] for i in idx if i in match]
        if len(hits) >= max(1, len(idx) // 3):
            s, e = hw[min(hits)][0], hw[max(hits)][1]
            words = []
            for i in idx:
                if i in match:
                    h = hw[match[i]]
                    words.append([h[0], h[1], text.split()[idx.index(i)]])
            lines.append(Line(s, e, text, words if len(words) == len(idx) else []))
        else:
            lines.append(None)
    # interpolate lines Whisper didn't catch
    known = [(i, l) for i, l in enumerate(lines) if l]
    if not known:
        return plain_to_timed("\n".join(lyric_lines), duration)
    for i, l in enumerate(lines):
        if l:
            continue
        prev = next(((j, x) for j, x in reversed(known) if j < i), None)
        nxt = next(((j, x) for j, x in known if j > i), None)
        if prev and nxt:
            step = (nxt[1].start - prev[1].end) / (nxt[0] - prev[0] - 1)
            st = prev[1].end + step * (i - prev[0] - 1)
        elif nxt:
            step = 3.0
            st = max(0.0, nxt[1].start - step * (nxt[0] - i))
        else:
            step = 3.0
            st = min(duration - 1, prev[1].end + step * (i - prev[0] - 1))
        lines[i] = Line(st, st + max(0.5, step), lyric_lines[i])
    return lines  # type: ignore


# ---------------------------------------------------------------- tidy
def finalize(lines: list[Line], duration: float) -> list[Line]:
    lines = sorted([l for l in lines if l.text.strip() and l.start < duration], key=lambda l: l.start)
    for i, l in enumerate(lines):
        nxt = lines[i + 1].start if i + 1 < len(lines) else duration
        natural = 2.2 + 0.42 * len(l.text.split())
        l.end = min(nxt, duration, max(l.end, l.start + 0.8), l.start + max(natural, 4.0) + 3)
        if l.end - l.start < 0.6:
            l.end = min(nxt, l.start + 0.6) if nxt > l.start + 0.3 else l.start + 0.3
        if not l.words or len(l.words) != len(l.text.split()):
            l.words = _even_words(l)
    return lines


def _even_words(l: Line) -> list:
    toks = l.text.split()
    span = (l.end - l.start) * 0.85
    total = sum(len(t) + 2 for t in toks) or 1
    t, out = l.start, []
    for tok in toks:
        d = span * (len(tok) + 2) / total
        out.append([t, t + d, tok])
        t += d
    return out


# ---------------------------------------------------------------- languages
LANGS = {
    "en": "English", "ur": "Urdu", "hi": "Hindi", "bn": "Bengali", "ar": "Arabic",
    "roman": "Roman (transliteration)",
}
# letters used in Urdu but not in Arabic (Arabic uses ك ي ه instead of ک ی ہ)
URDU_ONLY = set("ٹڈڑںےۓھۀکیہگپچژ")


def detect_script(text: str) -> str:
    """Guess the script of a line: en (Latin), ur, ar, hi, bn."""
    counts = {"ar": 0, "hi": 0, "bn": 0, "en": 0}
    urdu = False
    for ch in text or "":
        o = ord(ch)
        if 0x0600 <= o <= 0x06FF or 0x0750 <= o <= 0x077F or 0xFB50 <= o <= 0xFEFF:
            counts["ar"] += 1
            urdu = urdu or ch in URDU_ONLY
        elif 0x0900 <= o <= 0x097F:
            counts["hi"] += 1
        elif 0x0980 <= o <= 0x09FF:
            counts["bn"] += 1
        elif ch.isalpha():
            counts["en"] += 1
    best = max(counts, key=counts.get)
    if counts[best] == 0:
        return "en"
    if best == "ar":
        return "ur" if urdu else "ar"
    return best


def match_second(lines: list[Line], text2: str) -> int:
    """Attach second-language text to each line (by timestamp if LRC, else line by line)."""
    if not text2 or not text2.strip():
        return 0
    if is_lrc(text2):
        other = parse_lrc(text2)
        n = 0
        for l in lines:
            best = min(other, key=lambda o: abs(o.start - l.start), default=None)
            if best and abs(best.start - l.start) < 1.5:
                l.alt = best.text
                n += 1
        return n
    other = plain_lines(text2)
    for l, t in zip(lines, other):
        l.alt = t
    return min(len(lines), len(other))


def translate_text(text: str, target: str, source: str = "auto") -> str:
    """Translate (or transliterate) lyrics with OpenAI, keeping LRC timestamps and line count."""
    key = K.get("OPENAI_API_KEY")
    if not key:
        raise RuntimeError("Automatic translation needs OPENAI_API_KEY — or paste the second language yourself.")
    raw = [l for l in text.splitlines()]
    stamps, bodies = [], []
    for r in raw:
        st = "".join(f"[{m}:{s}]" for m, s in TS.findall(r))
        stamps.append(st)
        bodies.append(WORD_TS.sub("", TS.sub("", r)).strip())
    idx = [i for i, b in enumerate(bodies) if b and not re.fullmatch(r"\[[^\]]*\]", b)]
    if not idx:
        return text
    goal = {
        "ur_script": "Rewrite each line in Urdu (Nastaliq) script using the SAME words — transliterate from Hindi/"
                     "Devanagari or Roman letters into Urdu spelling. Do NOT translate or change the words.",
        "roman": "Transliterate each line into Latin letters exactly as it sounds (e.g. Roman Urdu / Hinglish). "
                 "Do NOT translate the meaning.",
    }.get(target, f"Translate each line into natural, singable {LANGS.get(target, target)}"
                  + (" written in Urdu Nastaliq script" if target == "ur" else "")
                  + (" written in Devanagari script" if target == "hi" else "")
                  + ". Keep the feeling and imagery; keep each line short.")
    src = f"The source language is {LANGS[source]}. " if source in LANGS else ""
    prompt = (f"{src}{goal} Return JSON {{\"lines\": [...]}} with exactly {len(idx)} strings, one per input line, "
              f"in the same order.\n\n" + "\n".join(f"{n + 1}. {bodies[i]}" for n, i in enumerate(idx)))
    r = requests.post("https://api.openai.com/v1/chat/completions",
                      headers={"Authorization": f"Bearer {key}"},
                      json={"model": os.getenv("OPENAI_TEXT_MODEL", "gpt-4o-mini"),
                            "response_format": {"type": "json_object"},
                            "messages": [{"role": "system", "content": "You are a lyric translator for subtitle videos."},
                                         {"role": "user", "content": prompt}]},
                      timeout=180)
    r.raise_for_status()
    import json as _json
    out = _json.loads(r.json()["choices"][0]["message"]["content"]).get("lines", [])
    out = [re.sub(r"^\d+\.\s*", "", str(x)).strip() for x in out]
    if len(out) != len(idx):
        raise RuntimeError("Translation came back with a different number of lines — please try again.")
    res = list(bodies)
    for i, t in zip(idx, out):
        res[i] = t
    return "\n".join(f"{stamps[i]}{res[i]}" if (stamps[i] or res[i]) else "" for i in range(len(raw)))
