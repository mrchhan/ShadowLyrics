"""Visuals: split the song into scenes and find a background for each one.

Sources (all optional except the generated fallback):
  stock   – Pexels / Pixabay videos (free for commercial use, API keys needed)
  ai      – OpenAI image generation, animated with slow camera moves
  mine    – your own uploaded clips / photos
  text    – generated cinematic gradient + bokeh backgrounds (no key, always works)
"""
from __future__ import annotations

import base64
import math
import os
import random
import re
from dataclasses import dataclass, field

import requests

from . import keys as K
from PIL import Image, ImageDraw, ImageFilter

STOP = set("""a about above after again against all am an and any are as at be because been before being
below between both but by can could did do does doing down during each few for from further had has have
having he her here hers herself him himself his how i i'm im if in into is it it's its itself just let
me more most my myself no nor not now of off on once only or other our ours out over own same she so some
such than that the their them then there these they this those through to too under until up very was we
were what when where which while who whom why will with would you your yours yourself yeah oh ooh ah la na
hey baby gonna wanna gotta cause 'cause dont don't can't cant won't wont ain't i'll ill i've ive you're
youre we're it'll that's thats there's theres got get go like know say said one way still ever never
always every thing things make made take want need feel feeling come came back tell yeah uh mmm""".split())

VISUAL = set("""sky rain fire ocean sea night city heart road sun moon stars star light dark dance love
storm thunder river mountain forest desert snow winter summer gold rose flower flowers cloud clouds wave
waves beach car highway street lights neon smoke dream dreams wind sunset sunrise shadow shadows ice
mirror window train bridge island garden tears eyes hands fly flying wings bird birds lightning space
galaxy horizon field fields candle flame glass diamond crown sand dust tree trees""".split())


@dataclass
class Scene:
    start: float
    end: float
    text: str
    kind: str = "text"   # video | image
    src: str = ""
    credit: str = ""
    query: str = ""

    @property
    def dur(self):
        return self.end - self.start


def build_scenes(lines, duration: float, target: float = 7.0, min_len: float = 2.5, beats=None) -> list[Scene]:
    """Cut on lyric line starts roughly every `target` seconds (snapped to the nearest beat); split long instrumentals."""
    from .beats import nearest
    cuts = [0.0]
    for l in lines:
        if l.start - cuts[-1] >= target and duration - l.start >= min_len:
            c = nearest(beats, l.start) if beats else l.start
            if c - cuts[-1] >= min_len:
                cuts.append(c)
    final = []
    edges = cuts + [duration]
    for a, b in zip(edges, edges[1:]):
        n = max(1, round((b - a) / target)) if (b - a) > target * 1.8 else 1
        pts = [a + (b - a) * k / n for k in range(n + 1)]
        if beats:
            pts = [pts[0]] + [nearest(beats, x, 0.6, 0.6) for x in pts[1:-1]] + [pts[-1]]
        for x0, x1 in zip(pts, pts[1:]):
            final.append((x0, x1))
    scenes = []
    for a, b in final:
        txt = " ".join((getattr(l, "vis", "") or l.text) for l in lines if a - 0.01 <= l.start < b)
        scenes.append(Scene(a, b, txt))
    return scenes


def keywords(text: str, n: int = 2) -> list[str]:
    words = [re.sub(r"[^a-z']", "", w.lower()) for w in text.split()]
    words = [w.strip("'") for w in words if w and w.strip("'") not in STOP and len(w) > 2]
    if not words:
        return []
    score = {}
    for i, w in enumerate(words):
        score[w] = score.get(w, 0) + 1 + (3 if w in VISUAL else 0) + min(len(w), 8) * 0.1
    return [w for w, _ in sorted(score.items(), key=lambda x: -x[1])[:n]]


# ---------------------------------------------------------------- stock
def pexels_video(query, orientation, dest, used: set, log=print):
    key = K.get("PEXELS_API_KEY")
    if not key:
        return None
    r = requests.get("https://api.pexels.com/videos/search",
                     params={"query": query, "orientation": orientation, "per_page": 15, "size": "medium"},
                     headers={"Authorization": key}, timeout=25)
    if not r.ok:
        log(f"Pexels: {r.status_code}")
        return None
    vids = [v for v in r.json().get("videos", []) if f"pexels:{v['id']}" not in used and v.get("duration", 0) >= 4]
    if not vids:
        return None
    v = random.choice(vids[:6])
    files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("width")]
    want = 1920 if orientation == "landscape" else 1080
    files.sort(key=lambda f: (abs(max(f["width"], f["height"]) - want * (16 / 9 if orientation == "portrait" else 1)), f["width"]))
    if not files:
        return None
    _download(files[0]["link"], dest)
    used.add(f"pexels:{v['id']}")
    return dest, f"Video by {v.get('user', {}).get('name', 'Pexels')} on Pexels"


def pixabay_video(query, orientation, dest, used: set, log=print):
    key = K.get("PIXABAY_API_KEY")
    if not key:
        return None
    r = requests.get("https://pixabay.com/api/videos/",
                     params={"key": key, "q": query, "per_page": 20, "safesearch": "true"}, timeout=25)
    if not r.ok:
        log(f"Pixabay: {r.status_code}")
        return None
    hits = [h for h in r.json().get("hits", []) if f"pixabay:{h['id']}" not in used]
    if orientation == "portrait":
        hits = sorted(hits, key=lambda h: h["videos"]["medium"]["width"] > h["videos"]["medium"]["height"])
    if not hits:
        return None
    h = random.choice(hits[:6])
    vid = h["videos"].get("large") or h["videos"]["medium"]
    if not vid.get("url"):
        vid = h["videos"]["medium"]
    _download(vid["url"], dest)
    used.add(f"pixabay:{h['id']}")
    return dest, f"Video by {h.get('user', 'Pixabay')} on Pixabay"


def _download(url, dest):
    with requests.get(url, stream=True, timeout=120, headers={"User-Agent": "ShadowLyrics/1.0"}) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(1 << 16):
                f.write(chunk)


# ---------------------------------------------------------------- AI images
def ai_image(prompt, portrait: bool, dest, log=print):
    key = K.get("OPENAI_API_KEY")
    if not key:
        return None
    model = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-1")
    body = {"model": model, "prompt": prompt, "size": "1024x1536" if portrait else "1536x1024", "n": 1}
    if model.startswith("gpt-image"):
        body["quality"] = os.getenv("OPENAI_IMAGE_QUALITY", "medium")
    r = requests.post("https://api.openai.com/v1/images/generations",
                      headers={"Authorization": f"Bearer {key}"}, json=body, timeout=240)
    if not r.ok:
        log(f"AI image: {r.status_code} {r.text[:160]}")
        return None
    d = r.json()["data"][0]
    if d.get("b64_json"):
        with open(dest, "wb") as f:
            f.write(base64.b64decode(d["b64_json"]))
    else:
        _download(d["url"], dest)
    return dest, "AI-generated image"


def ai_prompt(scene_text, kws, mood, style):
    look = {
        "cinematic": "cinematic film still, anamorphic lens, dramatic lighting, shallow depth of field, 35mm film",
        "dreamy": "dreamy soft-focus film still, pastel haze, glowing light, ethereal atmosphere",
        "noir": "black and white film noir still, hard shadows, high contrast",
        "neon": "neon-lit night scene, cyberpunk colour palette, reflections, cinematic",
        "clean": "beautiful photograph, natural light",
    }.get(style, "cinematic film still")
    subject = ", ".join(kws) if kws else mood or "atmospheric landscape"
    line = scene_text[:160]
    return (f"{look}. Scene inspired by the mood of the line \"{line}\". Subject: {subject}. "
            f"Overall mood: {mood or 'emotional'}. No text, no letters, no words, no logos, no watermarks.")


# ---------------------------------------------------------------- generated backgrounds
PALETTES = {
    "shadow": [((6, 8, 24), (31, 107, 255)), ((18, 6, 16), (255, 34, 56)), ((10, 8, 28), (122, 92, 255))],
    "cinematic": [((8, 20, 30), (180, 90, 40)), ((10, 12, 28), (40, 110, 140)), ((25, 10, 20), (190, 120, 70))],
    "dreamy": [((60, 40, 90), (240, 180, 200)), ((40, 70, 110), (250, 210, 170)), ((90, 60, 120), (170, 220, 240))],
    "noir": [((5, 5, 5), (120, 120, 120)), ((15, 15, 15), (200, 200, 200))],
    "neon": [((10, 0, 30), (255, 0, 140)), ((0, 10, 30), (0, 220, 255)), ((20, 0, 40), (140, 60, 255))],
    "clean": [((20, 30, 45), (90, 120, 160)), ((30, 30, 30), (110, 100, 90))],
}


def generated_background(dest, w, h, seed, style="cinematic"):
    rnd = random.Random(seed)
    a, b = rnd.choice(PALETTES.get(style, PALETTES["cinematic"]))
    sw, sh = max(1, w // 4), max(1, h // 4)
    img = Image.new("RGB", (sw, sh))
    px = img.load()
    ang = rnd.uniform(0, math.pi)
    ca, sa = math.cos(ang), math.sin(ang)
    for y in range(sh):
        for x in range(sw):
            t = ((x / sw - 0.5) * ca + (y / sh - 0.5) * sa) + 0.5
            t = min(1, max(0, t)) ** 1.6
            px[x, y] = tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
    img = img.resize((w, h), Image.BICUBIC)
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    d = ImageDraw.Draw(glow)
    for _ in range(rnd.randint(18, 34)):
        r = rnd.randint(int(min(w, h) * 0.02), int(min(w, h) * 0.09))
        x, y = rnd.randint(0, w), rnd.randint(0, h)
        c = tuple(min(255, int(v * rnd.uniform(0.7, 1.3))) for v in b)
        d.ellipse([x - r, y - r, x + r, y + r], fill=c)
    glow = glow.filter(ImageFilter.GaussianBlur(min(w, h) * 0.02))
    img = Image.blend(img, Image.composite(glow, img, glow.convert("L")), 0.55)
    img.save(dest, quality=92)
    return dest, ""


# ---------------------------------------------------------------- orchestrate
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp")


def assign_visuals(scenes, workdir, mode, mood, style, portrait, w, h, user_media=None, log=print, progress=None,
                   animation="auto"):
    """mode: mix | stock | ai | mine | text (animated scenes)"""
    from .animate import pick_effect
    prev_fx = None
    user_media = list(user_media or [])
    used: set = set()
    orientation = "portrait" if portrait else "landscape"
    have_stock = bool(K.get("PEXELS_API_KEY") or K.get("PIXABAY_API_KEY"))
    have_ai = bool(K.get("OPENAI_API_KEY"))
    if mode in ("stock", "mix") and not have_stock:
        log("No Pexels/Pixabay key set — stock clips skipped.")
    if mode in ("ai", "mix") and not have_ai:
        log("No OpenAI key set — AI images skipped.")
    cache: dict[str, tuple] = {}
    for i, sc in enumerate(scenes):
        kws = keywords(sc.text) or keywords(mood or "") or []
        q = " ".join(kws + ([mood] if mood and len(kws) < 2 else [])).strip() or (mood or "cinematic landscape")
        sc.query = q
        order = {
            "stock": ["stock"], "ai": ["ai"], "mine": ["mine"], "text": [],
            "mix": (["mine"] if user_media else []) + (["stock", "ai"] if i % 2 == 0 else ["ai", "stock"]),
        }.get(mode, [])
        res = None
        for src in order:
            try:
                if src == "mine" and user_media:
                    p = user_media[i % len(user_media)]
                    res = (p, "")
                elif src == "stock" and have_stock:
                    dest = os.path.join(workdir, f"stock_{i:03d}.mp4")
                    res = (pexels_video(q, orientation, dest, used, log)
                           or pixabay_video(q, orientation, dest, used, log))
                    if not res and kws:  # broaden
                        res = pexels_video(kws[0], orientation, dest, used, log) or pixabay_video(kws[0], orientation, dest, used, log)
                elif src == "ai" and have_ai:
                    key = q.lower()
                    if key in cache and len(scenes) > 12 and i % 3:
                        res = cache[key]
                    else:
                        dest = os.path.join(workdir, f"ai_{i:03d}.png")
                        res = ai_image(ai_prompt(sc.text, kws, mood, style), portrait, dest, log)
                        if res:
                            cache[key] = res
            except Exception as e:  # never let one scene kill the render
                log(f"Scene {i + 1}: {src} failed ({e})")
                res = None
            if res:
                break
        if not res:  # animated scene that moves with the music (no key needed)
            prev_fx = pick_effect(sc.text + " " + (mood or ""), i, prev_fx, animation)
            sc.src, sc.credit, sc.kind = prev_fx, "", "anim"
            log(f"Scene {i + 1}/{len(scenes)}: animated {prev_fx}")
        else:
            sc.src, sc.credit = res
            sc.kind = "image" if sc.src.lower().endswith(IMG_EXT) else "video"
            log(f"Scene {i + 1}/{len(scenes)}: {sc.kind} for “{q}”")
        if progress:
            progress(i + 1, len(scenes))
    return scenes
