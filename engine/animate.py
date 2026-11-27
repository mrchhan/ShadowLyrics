"""Animated scenes that move with the music — no keys, no downloads.

Each effect draws frames at a reduced resolution (fast), which FFmpeg scales up smoothly.
Loudness makes things glow and grow; strong beats trigger bursts, flashes and speed-ups.
"""
from __future__ import annotations

import math
import os
import random
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

FPS = 30
EFFECTS = ("particles", "rays", "stars", "waves", "visualizer", "rain")

PALETTES = {  # background top, background bottom, accent colours
    "shadow": ((6, 8, 22), (22, 6, 18), [(31, 107, 255), (74, 125, 255), (255, 34, 56), (122, 92, 255), (255, 75, 110)]),
    "cinematic": ((6, 16, 24), (30, 14, 8), [(255, 170, 90), (60, 170, 200), (255, 120, 60), (120, 200, 220)]),
    "dreamy": ((30, 20, 50), (60, 30, 60), [(255, 190, 220), (190, 220, 255), (255, 220, 180), (210, 180, 255)]),
    "noir": ((4, 4, 4), (18, 18, 18), [(230, 230, 230), (160, 160, 160), (255, 255, 255)]),
    "neon": ((6, 0, 20), (0, 6, 24), [(255, 0, 150), (0, 230, 255), (140, 60, 255), (60, 255, 180)]),
    "clean": ((14, 20, 30), (26, 30, 40), [(220, 230, 255), (150, 190, 255), (255, 220, 190)]),
}

KEYWORDS = {
    "stars": "night star stars sky moon space galaxy dream dreams heaven universe midnight cosmos fly flying",
    "rays": "sun light lights fire gold golden morning shine shining god glory hope rise sunrise angel bright",
    "waves": "ocean sea wave waves river water wind flow tide rain-free blue deep drown float",
    "visualizer": "dance dancing beat party music drum drums move club bass loud rhythm",
    "rain": "rain raining tears cry crying storm thunder cloud clouds grey alone lonely sad",
    "particles": "love heart soul magic memory memories smile kiss beautiful forever",
}


def pick_effect(text: str, index: int, previous: str | None, choice: str = "auto") -> str:
    if choice in EFFECTS:
        return choice
    words = set((text or "").lower().replace(",", " ").replace(".", " ").split())
    scores = {e: len(words & set(k.split())) for e, k in KEYWORDS.items()}
    best = max(scores, key=scores.get)
    if scores[best] == 0 or best == previous:
        order = ["particles", "stars", "waves", "rays", "visualizer", "rain"]
        best = order[index % len(order)]
        if best == previous:
            best = order[(index + 1) % len(order)]
    return best


# ---------------------------------------------------------------- helpers
def _background(rw, rh, top, bottom, accent):
    y = np.linspace(0, 1, rh)[:, None, None]
    grad = np.array(top)[None, None, :] * (1 - y) + np.array(bottom)[None, None, :] * y
    grad = np.repeat(grad, rw, axis=1)
    # soft glow pools + vignette
    yy, xx = np.mgrid[0:rh, 0:rw]
    cx, cy = rw * 0.5, rh * 0.45
    d = np.sqrt(((xx - cx) / rw) ** 2 + ((yy - cy) / rh) ** 2)
    glow = np.exp(-(d ** 2) / 0.08)[..., None] * np.array(accent)[None, None, :] * 0.18
    vign = np.clip(1.15 - d * 1.1, 0.35, 1)[..., None]
    img = np.clip((grad + glow) * vign, 0, 255).astype(np.uint8)
    return Image.fromarray(img, "RGB").convert("RGBA")


_SPRITES: dict = {}


def _sprite(r, color):
    key = (r, color)
    if key not in _SPRITES:
        size = r * 4 + 1
        yy, xx = np.mgrid[0:size, 0:size]
        d = np.sqrt((xx - size // 2) ** 2 + (yy - size // 2) ** 2) / max(1, r)
        a = np.clip(np.exp(-(d ** 2) * 0.9) * 255, 0, 255).astype(np.uint8)
        core = np.clip(1 - d * 0.6, 0, 1)
        rgb = np.zeros((size, size, 3), np.uint8)
        for c in range(3):
            rgb[..., c] = np.clip(color[c] + (255 - color[c]) * core * 0.6, 0, 255)
        _SPRITES[key] = Image.fromarray(np.dstack([rgb, a]), "RGBA")
    return _SPRITES[key]


# ---------------------------------------------------------------- effects
class Effect:
    def __init__(self, rw, rh, pal, rnd):
        self.rw, self.rh, self.rnd = rw, rh, rnd
        self.top, self.bottom, self.acc = pal
        self.bg = _background(rw, rh, self.top, self.bottom, self.acc[0])

    def draw(self, t, loud, bands, pulse):
        raise NotImplementedError


class Particles(Effect):
    def __init__(self, *a):
        super().__init__(*a)
        n = int(70 * (self.rw * self.rh) / (960 * 540)) + 30
        self.p = [[self.rnd.uniform(0, self.rw), self.rnd.uniform(0, self.rh), self.rnd.uniform(0.4, 1.6),
                   self.rnd.uniform(6, 26), self.rnd.choice(self.acc), self.rnd.uniform(0, 6.28)] for _ in range(n)]

    def draw(self, t, loud, bands, pulse):
        img = self.bg.copy()
        for q in self.p:
            q[1] -= q[2] * (0.6 + 2.5 * pulse + loud)
            q[0] += math.sin(t * 0.7 + q[5]) * 0.4
            if q[1] < -40:
                q[1], q[0] = self.rh + 40, self.rnd.uniform(0, self.rw)
            r = max(2, int(q[3] * (0.75 + 0.6 * loud + 0.5 * pulse)) // 2 * 2)
            sp = _sprite(r, q[4])
            img.alpha_composite(sp, (int(q[0]) - sp.width // 2, int(q[1]) - sp.height // 2)) \
                if 0 <= int(q[0]) - sp.width // 2 < self.rw and 0 <= int(q[1]) - sp.height // 2 < self.rh else None
        return img


class Rays(Effect):
    def __init__(self, *a):
        super().__init__(*a)
        self.dust = [[self.rnd.uniform(0, self.rw), self.rnd.uniform(0, self.rh), self.rnd.uniform(0.2, 0.8)]
                     for _ in range(60)]

    def draw(self, t, loud, bands, pulse):
        img = self.bg.copy()
        layer = Image.new("RGBA", (self.rw, self.rh), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        sx, sy = self.rw * 0.5, -self.rh * 0.15
        L = self.rw * 1.6
        n = 9
        for k in range(n):
            ang = math.pi / 2 + (k - n / 2) * 0.16 + math.sin(t * 0.25 + k) * 0.05
            wdt = 0.035 + 0.02 * math.sin(t * 0.6 + k * 1.7)
            col = self.acc[k % len(self.acc)]
            a = int(26 + 55 * loud + 70 * pulse)
            p1 = (sx + L * math.cos(ang - wdt), sy + L * math.sin(ang - wdt))
            p2 = (sx + L * math.cos(ang + wdt), sy + L * math.sin(ang + wdt))
            d.polygon([(sx, sy), p1, p2], fill=(*col, min(255, a)))
        layer = layer.filter(ImageFilter.GaussianBlur(max(4, self.rw // 120)))
        img.alpha_composite(layer)
        for q in self.dust:
            q[1] += q[2] * 0.6
            q[0] += math.sin(t + q[1] * 0.02) * 0.3
            if q[1] > self.rh:
                q[1] = 0
            sp = _sprite(2, (255, 240, 220))
            img.alpha_composite(sp, (int(q[0]) % (self.rw - 10), int(q[1]) % (self.rh - 10)))
        return img


class Stars(Effect):
    def __init__(self, *a):
        super().__init__(*a)
        self.s = [[self.rnd.uniform(-1, 1), self.rnd.uniform(-1, 1), self.rnd.uniform(0.1, 1)] for _ in range(650)]

    def draw(self, t, loud, bands, pulse):
        img = self.bg.copy()
        d = ImageDraw.Draw(img)
        cx, cy, f = self.rw / 2, self.rh / 2, self.rw * 0.5
        speed = 0.004 + 0.01 * loud + 0.035 * pulse
        for q in self.s:
            z0 = q[2]
            q[2] -= speed
            if q[2] <= 0.02:
                q[0], q[1], q[2] = self.rnd.uniform(-1, 1), self.rnd.uniform(-1, 1), 1.0
                continue
            x0, y0 = cx + q[0] / z0 * f, cy + q[1] / z0 * f
            x1, y1 = cx + q[0] / q[2] * f, cy + q[1] / q[2] * f
            b = (1 - q[2]) ** 0.7
            col = self.acc[int(abs(q[0] * 10)) % len(self.acc)]
            c = tuple(min(255, int(80 + (v * 0.6 + 140) * b)) for v in col)
            d.line([(x0, y0), (x1, y1)], fill=(*c, 255), width=1 if q[2] > 0.5 else 2 if q[2] > 0.2 else 3)
            if q[2] < 0.25 and 0 < x1 < self.rw - 12 and 0 < y1 < self.rh - 12:
                sp = _sprite(3, col)
                img.alpha_composite(sp, (int(x1) - sp.width // 2, int(y1) - sp.height // 2)) \
                    if x1 > sp.width and y1 > sp.height else None
        return img


class Waves(Effect):
    def draw(self, t, loud, bands, pulse):
        img = self.bg.copy()
        layer = Image.new("RGBA", (self.rw, self.rh), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        xs = np.linspace(0, self.rw, 90)
        for k in range(5):
            col = self.acc[k % len(self.acc)]
            band = bands[min(len(bands) - 1, 2 + k * 4)] if len(bands) else loud
            amp = self.rh * (0.04 + 0.10 * band + 0.06 * pulse)
            base = self.rh * (0.55 + 0.07 * (k - 2))
            ys = base + amp * np.sin(xs / self.rw * (2.2 + k * 0.7) * math.pi + t * (0.8 + k * 0.25) + k)
            pts = list(zip(xs.tolist(), ys.tolist()))
            d.line(pts, fill=(*col, 70), width=max(6, self.rw // 110))
            d.line(pts, fill=(*[min(255, c + 80) for c in col], 230), width=2)
        layer = layer.filter(ImageFilter.GaussianBlur(1.2))
        img.alpha_composite(layer)
        return img


class Visualizer(Effect):
    def draw(self, t, loud, bands, pulse):
        img = self.bg.copy()
        layer = Image.new("RGBA", (self.rw, self.rh), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        nb = len(bands) if len(bands) else 1
        n = 48 if self.rw > self.rh else 22   # fewer, wider bars on vertical videos
        bw = self.rw / (n * 1.3)
        floor = self.rh * 0.86
        for i in range(n):
            j = abs(i - n // 2) * 2 * nb // n  # mirrored: bass in the middle
            v = bands[min(nb - 1, j)] if len(bands) else loud
            hgt = self.rh * (0.03 + 0.42 * v ** 1.4) * (1 + 0.25 * pulse)
            x = self.rw * 0.5 + (i - n / 2) * bw * 1.3
            col = self.acc[i * len(self.acc) // n]
            d.rounded_rectangle([x, floor - hgt, x + bw, floor], radius=int(bw / 2), fill=(*col, 210))
            d.rounded_rectangle([x, floor + 4, x + bw, floor + 4 + hgt * 0.35], radius=int(bw / 2), fill=(*col, 45))
        glow = layer.filter(ImageFilter.GaussianBlur(max(5, self.rw // 90)))
        img.alpha_composite(glow)
        img.alpha_composite(layer)
        return img


class Rain(Effect):
    def __init__(self, *a):
        super().__init__(*a)
        self.r = [[self.rnd.uniform(0, self.rw * 1.2), self.rnd.uniform(0, self.rh), self.rnd.uniform(0.6, 1.4)]
                  for _ in range(260)]

    def draw(self, t, loud, bands, pulse):
        img = self.bg.copy()
        if pulse > 0.85:  # lightning on the strongest beats
            flash = Image.new("RGBA", (self.rw, self.rh), (200, 210, 255, int(90 * pulse)))
            img.alpha_composite(flash)
        d = ImageDraw.Draw(img)
        ln = self.rh * 0.05
        for q in self.r:
            sp = q[2] * self.rh * 0.03 * (1 + loud)
            q[1] += sp
            q[0] -= sp * 0.25
            if q[1] > self.rh:
                q[1], q[0] = -ln, self.rnd.uniform(0, self.rw * 1.2)
            a = int(80 + 120 * q[2] / 1.4)
            d.line([(q[0], q[1]), (q[0] + ln * 0.25 * q[2], q[1] - ln * q[2])], fill=(190, 205, 235, a), width=1)
        return img


CLASSES = {"particles": Particles, "rays": Rays, "stars": Stars, "waves": Waves, "visualizer": Visualizer,
           "rain": Rain}


def render_scene(effect, out, w, h, start, length, A, style="shadow", seed=0, quality="standard"):
    """Render `length` seconds of an animated scene that follows the song from `start`."""
    div = 3 if quality == "fast" else 2
    rw, rh = (w // div) // 2 * 2, (h // div) // 2 * 2
    pal = PALETTES.get(style, PALETTES["shadow"])
    rnd = random.Random(seed)
    fx = CLASSES.get(effect, Particles)(rw, rh, pal, rnd)
    n = max(2, math.ceil(length * FPS))
    fps_a = A["fps"] if A else FPS
    ffmpeg = os.getenv("FFMPEG_PATH", "ffmpeg")
    proc = subprocess.Popen([ffmpeg, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{rw}x{rh}",
                             "-r", str(FPS), "-i", "-", "-vf", f"scale={w}:{h}:flags=bicubic,format=yuv420p,setsar=1",
                             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-an", out],
                            stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    # warm up so particles/stars are already spread out on the first frame
    for k in range(20):
        fx.draw(start, 0.3, np.zeros(1), 0.0)
    try:
        for i in range(n):
            t = start + i / FPS
            if A and len(A["loud"]):
                j = min(len(A["loud"]) - 1, int(t * fps_a))
                loud, bands, pulse = float(A["loud"][j]), A["bands"][j], float(A["pulse"][j])
            else:
                loud, bands, pulse = 0.4, np.zeros(1), 0.0
            frame = fx.draw(t, loud, bands, pulse).convert("RGB")
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
    except BrokenPipeError:
        pass
    err = proc.stderr.read().decode(errors="ignore")
    if proc.wait() != 0:
        raise RuntimeError("Animated scene failed: " + err[-200:])
    return out
