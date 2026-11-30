"""Rendering with FFmpeg: scene clips -> crossfaded film -> grade + animated lyrics + audio."""
from __future__ import annotations

import json
import math
import os
import subprocess

FFMPEG = os.getenv("FFMPEG_PATH", "ffmpeg")
_BRAND_SHA256 = "0eb4232ca1ddca3ec0eaf30325d7908618de1fc095c6ccb6384a66dbbf194d9f"
FFPROBE = os.getenv("FFPROBE_PATH", "ffprobe")
FPS = 30
XF = 0.8  # crossfade seconds
from .paths import FROZEN, RES  # noqa: E402
FONTS_DIR = os.path.join(RES, "fonts")


def run(cmd, log=None):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode != 0:
        tail = "\n".join(p.stderr.strip().splitlines()[-12:])
        raise RuntimeError(f"FFmpeg failed:\n{tail}")
    return p.stdout


def probe_duration(path) -> float:
    out = run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "json", path])
    return float(json.loads(out)["format"]["duration"])


def size_for(fmt):
    return (1080, 1920) if fmt == "9:16" else (1080, 1080) if fmt == "1:1" else (1920, 1080)


# ---------------------------------------------------------------- scene clips
def make_clip(scene, idx, length, w, h, out, quality="standard", A=None, style="shadow"):
    enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-an"]
    if scene.kind == "anim":  # animated scene that follows the music
        from . import animate
        return animate.render_scene(scene.src, out, w, h, scene.start, length, A, style, seed=idx * 7919 + 11,
                                    quality=quality)
    if scene.kind == "video":
        vf = (f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
              f"setpts=1.12*PTS,fps={FPS},setsar=1")  # gentle slow-motion feel
        cmd = [FFMPEG, "-y", "-v", "error", "-stream_loop", "-1", "-i", scene.src, "-t", f"{length:.3f}",
               "-vf", vf] + enc + [out]
    else:
        frames = max(2, math.ceil(length * FPS))
        k = 1.5 if quality == "fast" else 2
        W, H = int(w * k) // 2 * 2, int(h * k) // 2 * 2
        move = idx % 4
        zin = f"1+0.14*on/{frames}"
        zout = f"1.14-0.14*on/{frames}"
        if move == 0:      # push in
            z, x, y = zin, "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
        elif move == 1:    # pull out
            z, x, y = zout, "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
        elif move == 2:    # pan left→right
            z, x, y = "1.12", f"(iw-iw/zoom)*on/{frames}", "ih/2-(ih/zoom/2)"
        else:              # drift up with push
            z, x, y = zin, "iw/2-(iw/zoom/2)", f"(ih-ih/zoom)*(1-on/{frames})"
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
              f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={FPS},setsar=1")
        cmd = [FFMPEG, "-y", "-v", "error", "-i", scene.src, "-vf", vf, "-frames:v", str(frames)] + enc + [out]
    run(cmd)
    return out


def stitch(clips, durations, out, transitions, xf=None):
    """Crossfade clips. Every clip is `xf` seconds longer than its scene."""
    XF = xf if xf is not None else globals()["XF"]
    if len(clips) == 1:
        run([FFMPEG, "-y", "-v", "error", "-i", clips[0], "-c", "copy", out])
        return out
    inputs = []
    for c in clips:
        inputs += ["-i", c]
    parts, prev, offset = [], "[0:v]", 0.0
    for i in range(1, len(clips)):
        offset += durations[i - 1]
        lab = f"[v{i}]"
        tr = transitions[(i - 1) % len(transitions)]
        parts.append(f"{prev}[{i}:v]xfade=transition={tr}:duration={XF}:offset={offset - XF / 2:.3f}{lab}")
        prev = lab
    # offset - XF/2 centres the blend on the cut; clips carry +XF so nothing runs short
    run([FFMPEG, "-y", "-v", "error"] + inputs + ["-filter_complex", ";".join(parts), "-map", prev,
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", out])
    return out


# ---------------------------------------------------------------- looks
GRADES = {
    "shadow": "eq=contrast=1.08:saturation=1.08:gamma=0.97,"
              "colorbalance=rs=-0.03:bs=0.08:rh=0.07:bh=0.02,vignette=angle=PI/5,noise=alls=4:allf=t+u",
    "cinematic": "eq=contrast=1.08:saturation=1.05:gamma=0.97,"
                 "colorbalance=rs=-0.06:bs=0.06:rh=0.07:gh=0.01:bh=-0.06,vignette=angle=PI/5,noise=alls=5:allf=t+u",
    "dreamy": "eq=contrast=0.94:saturation=1.15:brightness=0.03,colorbalance=rh=0.04:bh=0.03,"
              "gblur=sigma=1.2,vignette=angle=PI/6,noise=alls=3:allf=t+u",
    "noir": "hue=s=0,eq=contrast=1.3:gamma=0.92,vignette=angle=PI/4,noise=alls=9:allf=t+u",
    "neon": "eq=contrast=1.12:saturation=1.45,colorbalance=rs=0.05:bs=0.12:rh=0.06:bh=0.08,vignette=angle=PI/5",
    "clean": "eq=saturation=1.04",
}
TRANSITIONS = {
    "shadow": ["fade", "fadeblack", "dissolve", "fade"],
    "cinematic": ["fade", "fadeblack", "fade", "dissolve"],
    "dreamy": ["fade", "dissolve", "fadewhite", "fade"],
    "noir": ["fadeblack", "fade"],
    "neon": ["smoothleft", "fade", "circleopen", "smoothright"],
    "clean": ["fade"],
}


# ---------------------------------------------------------------- lyrics (ASS)
from .lyrics import detect_script  # noqa: E402

# Bundled Noto fonts for each script; scale evens out how big each script looks next to Latin text
SCRIPT_FONTS = {
    "ur": ("Noto Nastaliq Urdu", 1.6, True),
    "ar": ("Noto Naskh Arabic", 1.3, True),
    "hi": ("Noto Sans Devanagari", 1.08, False),
    "bn": ("Noto Sans Bengali", 1.08, False),
}
BASE_SIZE = {"16:9": 0.1, "9:16": 0.056, "1:1": 0.09}      # share of video height
SIZE_MULT = {"medium": 0.82, "large": 1.0, "xl": 1.2}


def _t(s):
    s = max(0.0, s)
    h, r = divmod(s, 3600)
    m, r = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{r:05.2f}"


def _col(hexstr, alpha=0):
    hexstr = (hexstr or "#FFFFFF").lstrip("#")
    r, g, b = hexstr[0:2], hexstr[2:4], hexstr[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def _c(hexstr):  # inline colour tag value
    return _col(hexstr)[4:].join(["&H", "&"])


def _esc(s):
    return s.replace("\\", "/").replace("{", "(").replace("}", ")")


def _font(text, latin_font, fs, hint=None):
    sc = detect_script(text)
    if sc in ("ur", "ar") and hint in ("ur", "ar"):  # the language the user picked wins
        sc = hint
    if sc in SCRIPT_FONTS:
        name, scale, rtl = SCRIPT_FONTS[sc]
        return name, int(fs * scale), rtl, sc
    return latin_font, int(fs * (1.08 if latin_font == "Anton" else 1.0)), False, "en"


def build_ass(lines, w, h, opts, title="", artist="", credit="", duration=0.0, letterbox=0):
    latin = opts.get("font", "Montserrat")
    upper = opts.get("uppercase", True)
    anim = opts.get("animation", "focus")
    base, hi = opts.get("text_color", "#FFFFFF"), opts.get("highlight_color", "#FFC857")
    alt_col = opts.get("second_color", "#FFD98A")
    fmt = "9:16" if h > w else "1:1" if h == w else "16:9"
    fs = int(h * BASE_SIZE[fmt] * SIZE_MULT.get(opts.get("text_size", "large"), 1.0))
    ratio = 0.9 if opts.get("bilingual_layout") == "equal" else 0.72
    backdrop = opts.get("backdrop", True)
    pos_mode = opts.get("position", "center")
    cx = w // 2
    cy = h // 2 if pos_mode == "center" else h - letterbox - int(h * 0.08)
    an = 5 if pos_mode == "center" else 2
    ml = int(w * 0.07)
    outline, shadow = max(3, fs // 16), max(2, fs // 20)
    primary, secondary = (_col(hi), _col(base)) if anim == "karaoke" else (_col(base), _col(base))
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lyric,{latin},{fs},{primary},{secondary},&H20000000,&H80000000,-1,0,0,0,100,100,0,0,1,{outline},{shadow},{an},{ml},{ml},{int(h * 0.08) + letterbox},1
Style: Title,{latin},{int(fs * 1.35)},{_col(base)},{_col(base)},&H20000000,&H80000000,-1,0,0,0,100,100,0,0,1,{outline},{shadow},5,{ml},{ml},0,1
Style: Sub,Montserrat,{int(fs * 0.5)},{_col(hi)},{_col(hi)},&H20000000,&H80000000,-1,0,0,0,100,100,0,0,1,2,2,5,{ml},{ml},0,1
Style: Credit,Montserrat,{int(fs * 0.36)},&H20FFFFFF,&H20FFFFFF,&H80000000,&H80000000,0,0,0,0,100,100,0,0,1,2,1,2,{ml},{ml},{letterbox + int(h * 0.03)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    halo = (f"\\1a&HFF&\\3c&H000000&\\3a&H78&\\4a&HFF&\\bord{int(fs * 0.55)}\\blur{int(fs * 0.5)}")

    def cap(t, sc):
        return t.upper() if upper and sc == "en" else t

    def sp(sc, n):  # letter spacing only for Latin — joined scripts must keep 0
        return f"\\fsp{n if sc == 'en' else 0}"

    ev = []
    first = lines[0].start if lines else duration
    if title and first > 3.0:
        end = min(first - 0.4, 8.0)
        fn, size, _, sc = _font(title, latin, int(fs * 1.35))
        ev.append(f"Dialogue: 2,{_t(0.6)},{_t(end)},Title,,0,0,0,,"
                  f"{{\\pos({cx},{int(h * 0.46)})\\fn{fn}\\fs{size}{sp(sc, 6)}\\fad(900,700)\\blur6\\t(0,900,\\blur0)}}{_esc(cap(title, sc))}")
        if artist:
            fn2, size2, _, sc2 = _font(artist, "Montserrat", int(fs * 0.5))
            ev.append(f"Dialogue: 2,{_t(1.2)},{_t(end)},Sub,,0,0,0,,"
                      f"{{\\pos({cx},{int(h * 0.46 + fs * 1.35)})\\fn{fn2}\\fs{size2}{sp(sc2, 6)}\\fad(900,700)}}{_esc(cap(artist, sc2))}")

    # ---- 1) collect what each line needs, 2) measure it with libass itself, 3) write events
    RLM = "‏"  # right-to-left mark: keeps punctuation on the correct side
    gap = int(fs * 0.16)
    avail = w - 2 * ml
    ybot = h - letterbox - int(h * 0.08)
    c2 = _c(alt_col)
    info, items = [], []

    def add(tags, text, wrapped):
        items.append((tags, text, wrapped))
        return len(items) - 1

    for l in lines:
        fn1, s1, rtl, sc1 = _font(l.text, latin, fs, opts.get("lang1"))
        txt = cap(l.text, sc1)
        d = dict(l=l, fn1=fn1, s1=s1, rtl=rtl, sc1=sc1, txt=txt)
        d["m_full"] = add(f"\\fn{fn1}\\fs{s1}{sp(sc1, 3 if upper else 1)}", txt, True)
        # Right-to-left karaoke/typewriter: the text stays ONE unbroken run (no tags inside it),
        # and a clip mask sweeps right→left over it. Word positions come from measuring prefixes.
        d["sweep"] = rtl and anim in ("karaoke", "typewriter")
        if d["sweep"]:
            toks = txt.split()
            d["toks"] = toks
            d["m_pref"] = [add(f"\\fn{fn1}\\fs{s1}\\fsp0", " ".join(toks[:k]), False) for k in range(1, len(toks) + 1)]
        if l.alt:
            fn2, s2, _, sc2 = _font(l.alt, "Montserrat" if latin == "Anton" else latin, int(fs * ratio),
                                    opts.get("lang2"))
            d["alt"] = cap(l.alt, sc2) if ratio > 0.8 else l.alt
            d["alt_rtl"] = sc2 in ("ur", "ar")
            d["f2"] = f"\\fn{fn2}\\fs{s2}{sp(sc2, 1)}"
            d["m_alt"] = add(d["f2"], d["alt"], True)
        info.append(d)
    boxes = measure_text(items, w, h, ml) if items else []

    def vext(box, size, scale=1.0):  # ink top/bottom relative to an \an5 anchor
        if not box:
            return -size * 0.5, size * 0.5
        return (box[1] - h / 2) * scale, (box[3] - h / 2) * scale

    for d in info:
        l = d["l"]
        dur_ms = int((l.end - l.start) * 1000)
        fi, fo = min(350, dur_ms // 4), min(300, dur_ms // 4)
        scale, sweep = 1.0, d["sweep"]
        mb = boxes[d["m_full"]]
        pref = []
        if sweep:
            pref = [boxes[i] for i in d["m_pref"]]
            full = pref[-1] if pref else None
            if not full or not all(pref):
                sweep = False
            else:
                fw = full[2] - full[0]
                if fw > avail:  # shrink a long line a little so it stays on one line
                    if avail / fw >= 0.7:
                        scale = avail / fw * 0.98
                    else:
                        sweep = False
                if sweep:
                    mb = full
        s1 = int(d["s1"] * scale)
        f1 = f"\\fn{d['fn1']}\\fs{s1}{sp(d['sc1'], 3 if upper else 1)}"
        m0, m1 = vext(mb, s1, scale if sweep else 1.0)
        if d.get("alt"):
            a0, a1 = vext(boxes[d["m_alt"]], fs * ratio)
            if pos_mode == "center":
                top = cy - ((m1 - m0) + gap + (a1 - a0)) / 2
            else:
                top = ybot - (a1 - a0) - gap - (m1 - m0)
            ym = int(top - m0)
            ya = int(top + (m1 - m0) + gap - a0)
        else:
            ym = int(cy - (m0 + m1) / 2) if pos_mode == "center" else int(ybot - m1)
            ya = None

        def anim_tag(y, alt=False):
            if anim == "rise":
                return f"\\an5\\move({cx},{y + int(fs * 0.7)},{cx},{y},0,{min(500, dur_ms // 2)})\\fad({fi},{fo})"
            if anim == "fade" or (anim == "typewriter" and (alt or (d["rtl"] and not sweep))):
                return f"\\an5\\pos({cx},{y})\\fad({fi + 100},{fo + 100})"
            if anim in ("typewriter", "karaoke"):
                return f"\\an5\\pos({cx},{y})\\fad({0 if anim == 'typewriter' else fi},{fo})"
            return (f"\\an5\\pos({cx},{y})\\fad({fi + 50},{fo + 100})\\blur8\\fscx112\\fscy112"
                    f"\\t(0,{min(700, dur_ms // 2)},\\blur0.6\\fscx100\\fscy100)")

        txt = d["txt"]
        plain = (RLM + _esc(txt) + RLM) if d["rtl"] else _esc(txt)
        tag = anim_tag(ym)

        clip = None
        if sweep:  # right edge of the ink, then each word's left edge (prefix widths), scaled
            fw = (pref[-1][2] - pref[-1][0]) * scale
            R = cx + fw / 2
            pad = outline + shadow + 6
            if anim == "karaoke":
                times = [(int((s - l.start) * 1000), int((e - l.start) * 1000)) for s, e, _ in l.words]
            else:
                total = min(dur_ms * 0.6, 160 * len(d["toks"]))
                step = total / max(1, len(d["toks"]))
                times = [(int(i * step), int((i + 1) * step)) for i in range(len(d["toks"]))]
            if len(times) != len(pref):
                times = [(int(dur_ms * 0.85 * i / len(pref)), int(dur_ms * 0.85 * (i + 1) / len(pref)))
                         for i in range(len(pref))]

            def clip(extra=0):
                out = f"\\clip({int(R + pad + extra)},0,{w},{h})"
                for k, (t0, t1) in enumerate(times):
                    pw = (pref[k][2] - pref[k][0]) * scale
                    edge = R - pw - (pad + extra if k == len(times) - 1 else 2)
                    out += f"\\t({max(0, t0)},{max(t0 + 1, t1)},\\clip({int(edge)},0,{w},{h}))"
                return out

        if anim == "karaoke" and not d["rtl"]:
            main = f"{{{tag}{f1}}}" + _karaoke(l, d["sc1"] == "en" and upper, smooth=True)
        elif anim == "typewriter" and not d["rtl"]:
            main = f"{{{tag}{f1}}}" + _typewriter(txt, min(dur_ms * 0.6, 60 * len(txt)), per_char=(d["sc1"] == "en"))
        elif anim == "karaoke" and sweep:
            main = f"{{{tag}{f1}\\1c{_c(base)}}}{plain}"
        elif anim == "karaoke":  # wrapped RTL line: whole line warms to the highlight colour
            main = f"{{{tag}{f1}\\1c{_c(base)}\\t(0,{int(dur_ms * 0.85)},\\1c{_c(hi)})}}{plain}"
        elif anim == "typewriter" and sweep:
            main = f"{{{tag}{f1}\\1c{_c(base)}{clip()}}}{plain}"
        else:
            main = f"{{{tag}{f1}\\1c{_c(base)}}}{plain}"

        if backdrop:  # soft dark glow behind the words so they read on any footage
            btag = tag.replace("\\blur8", "").replace("\\blur0.6", "")
            bclip = clip(int(fs * 0.6)) if (sweep and anim == "typewriter") else ""
            ev.append(f"Dialogue: 0,{_t(l.start)},{_t(l.end)},Lyric,,0,0,0,,{{{btag}{halo}{f1}{bclip}}}{plain}")
        ev.append(f"Dialogue: 1,{_t(l.start)},{_t(l.end)},Lyric,,0,0,0,,{main}")
        if anim == "karaoke" and sweep:
            ev.append(f"Dialogue: 2,{_t(l.start)},{_t(l.end)},Lyric,,0,0,0,,{{{tag}{f1}\\1c{_c(hi)}{clip()}}}{plain}")
        if d.get("alt"):
            atag = anim_tag(ya, alt=True)
            atext = (RLM + _esc(d["alt"]) + RLM) if d["alt_rtl"] else _esc(d["alt"])
            if backdrop:
                btag = atag.replace("\\blur8", "").replace("\\blur0.6", "")
                ev.append(f"Dialogue: 0,{_t(l.start)},{_t(l.end)},Lyric,,0,0,0,,{{{btag}{halo}{d['f2']}}}{atext}")
            ev.append(f"Dialogue: 1,{_t(l.start)},{_t(l.end)},Lyric,,0,0,0,,{{{atag}{d['f2']}\\1c{c2}\\2c{c2}}}{atext}")
    if credit and duration:
        st = max((lines[-1].end if lines else 0) + 0.5, duration - 8)
        fn, size, _, _ = _font(credit, "Montserrat", int(fs * 0.36))
        ev.append(f"Dialogue: 2,{_t(st)},{_t(duration - 0.2)},Credit,,0,0,0,,{{\\fn{fn}\\fs{size}\\fad(800,800)}}{_esc(credit)}")
    return hdr + "\n".join(ev) + "\n"


def measure_text(items, w, h, ml):
    """Render each (tags, text, wrapped) once with libass and return its ink box (x0, y0, x1, y1)
    in video coordinates (x relative to a centred line). One FFmpeg call for the whole song."""
    import tempfile
    from PIL import Image
    W2 = 3 * w                      # wide canvas so unwrapped lines are never cut off
    side = (W2 - w) // 2 + ml       # wrapped items get the real video's text width
    hdr = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W2}\nPlayResY: {h}\nWrapStyle: 0\n"
           f"ScaledBorderAndShadow: yes\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, "
           f"SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, "
           f"Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
           f"Style: M,Montserrat,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1\n\n"
           f"[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    ev = []
    for k, (tags, text, wrapped) in enumerate(items):
        if wrapped:
            t = f"{{\\an5\\pos({W2 // 2},{h // 2}){tags}\\bord0\\shad0\\blur0\\1c&HFFFFFF&\\1a&H00&}}{_esc(text)}"
            mar = side
        else:
            t = f"{{\\an6\\pos({W2 - 20},{h // 2})\\q2{tags}\\bord0\\shad0\\blur0\\1c&HFFFFFF&\\1a&H00&}}{_esc(text)}"
            mar = 0
        ev.append(f"Dialogue: 0,{_t(k * 0.1)},{_t(k * 0.1 + 0.08)},M,,{mar},{mar},0,,{t}")
    with tempfile.TemporaryDirectory() as td:
        ass = os.path.join(td, "m.ass")
        open(ass, "w", encoding="utf-8").write(hdr + "\n".join(ev) + "\n")
        a = ass.replace("\\", "/").replace(":", "\\:")
        fonts = FONTS_DIR.replace("\\", "/").replace(":", "\\:")
        run([FFMPEG, "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c=black:s={W2}x{h}:r=10",
             "-frames:v", str(len(items)), "-vf", f"ass='{a}':fontsdir='{fonts}',scale=iw/2:ih/2,format=gray",
             os.path.join(td, "%05d.png")])
        boxes = []
        for k in range(len(items)):
            p = os.path.join(td, f"{k + 1:05d}.png")
            bb = Image.open(p).point(lambda v: 255 if v > 60 else 0).getbbox() if os.path.exists(p) else None
            if bb:
                x0, y0, x1, y1 = (v * 2 for v in bb)
                # shift x so a centred line is relative to the real video's centre
                off = W2 // 2 - w // 2 if items[k][2] else 0
                boxes.append((x0 - off, y0, x1 - off, y1))
            else:
                boxes.append(None)
    return boxes


def _karaoke(l, upper, smooth=True):
    k = "kf" if smooth else "k"  # right-to-left scripts highlight word by word
    out, t = [], l.start
    for s, e, w in l.words:
        if s > t + 0.02:
            out.append(f"{{\\k{int((s - t) * 100)}}}")
        out.append(f"{{\\{k}{max(1, int((e - s) * 100))}}}{_esc(w.upper() if upper else w)} ")
        t = e
    return "".join(out).rstrip()


def _typewriter(txt, total_ms, per_char=True):
    """Latin: letter by letter. Other scripts: word by word, so joined letters keep their shapes."""
    units = list(txt) if per_char else [w + " " for w in txt.split()]
    step = total_ms / max(1, len(units))
    return "".join(f"{{\\alpha&HFF&\\t({int(i * step)},{int(i * step) + 1},\\alpha&H00&)}}{_esc(u)}"
                   for i, u in enumerate(units)).rstrip()


# ---------------------------------------------------------------- final pass
def _brand_ok():
    """The Shadow Creative Studio mark is part of the licence: refuse to render if its file was changed."""
    import hashlib
    from . import brand
    src = os.path.join(RES, "engine", "brand.py") if FROZEN else brand.__file__
    with open(src, "rb") as f:
        digest = hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()
    if digest != _BRAND_SHA256:
        raise RuntimeError("ShadowLyrics branding files have been modified. Restore the original "
                           "engine/brand.py — the Shadow Creative Studio mark can't be removed or changed (see LICENSE).")
    return brand


def _add_brand(ass_path, w, h, letterbox):
    brand = _brand_ok()
    style, event = brand.events(w, h, letterbox)
    txt = open(ass_path, encoding="utf-8").read()
    txt = txt.replace("\n[Events]", f"{style}\n\n[Events]", 1).rstrip("\n") + "\n" + event + "\n"
    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(txt)
    check = open(ass_path, encoding="utf-8").read()
    if brand.BRAND not in check or f"Style: {brand.MARKER}," not in check:
        raise RuntimeError("Couldn't add the ShadowLyrics mark — render stopped.")
    return brand


FLASH_COLOURS = {"shadow": ["#4A7DFF", "#FF3D5A"], "cinematic": ["#FFD9A0"], "dreamy": ["#FFE6F2"],
                 "noir": ["#FFFFFF"], "neon": ["#FF3CC8", "#3CF0FF"], "clean": ["#FFFFFF"]}


def beat_flash_events(strong, w, h, style, start_after=1.0):
    """Soft full-frame glow on strong beats (gentle: ≤20% opacity, never more than ~1 per second)."""
    cols = FLASH_COLOURS.get(style, ["#FFFFFF"])
    out, last = [], -9.0
    for k, b in enumerate(strong):
        if b < start_after or b - last < 0.9:
            continue
        last = b
        c = _c(cols[k % len(cols)])
        out.append(f"Dialogue: 0,{_t(b)},{_t(b + 0.32)},Lyric,,0,0,0,,"
                   f"{{\\an7\\pos(0,0)\\p1\\bord0\\shad0\\blur30\\1c{c}\\1a&HCC&\\t(0,320,\\1a&HFF&)}}"
                   f"m 0 0 l {w} 0 {w} {h} 0 {h}{{\\p0}}")
    return out


def _shake_filter(strong, w, h):
    """Subtle camera shake on strong beats (the lyrics and Shadow mark stay steady)."""
    terms = [f"between(t,{b:.2f},{b + 0.22:.2f})*({b + 0.22:.2f}-t)/0.22" for b in strong[:400]]
    if not terms:
        return ""
    e = "+".join(terms)
    amp = max(4, int(w * 0.004))
    return (f"scale=iw*1.03:ih*1.03,crop={w}:{h}:x='(iw-ow)/2+{amp}*sin(t*61)*({e})'"
            f":y='(ih-oh)/2+{amp}*cos(t*47)*({e})',")


def finish(base_video, audio, ass_path, out, style, letterbox, w, h, strong=None):
    brand = _add_brand(ass_path, w, h, letterbox)
    grade = GRADES.get(style, GRADES["cinematic"])
    chain = (_shake_filter(strong, w, h) if strong else "") + grade
    if letterbox:
        chain += (f",drawbox=x=0:y=0:w=iw:h={letterbox}:color=black:t=fill,"
                  f"drawbox=x=0:y=ih-{letterbox}:w=iw:h={letterbox}:color=black:t=fill")
    ass = ass_path.replace("\\", "/").replace(":", "\\:")
    fonts = FONTS_DIR.replace("\\", "/").replace(":", "\\:")
    chain += f",ass='{ass}':fontsdir='{fonts}',format=yuv420p"
    run([FFMPEG, "-y", "-v", "error", "-i", base_video, "-i", audio, "-filter_complex", f"[0:v]{chain}[v]",
         "-map", "[v]", "-map", "1:a:0", "-c:v", "libx264", "-preset", os.getenv("X264_PRESET", "veryfast"),
         "-crf", "19", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
         "-metadata", f"comment={brand.METADATA}", "-metadata", "encoded_by=ShadowLyrics · Shadow Creative Studio · www.thecreativeshadow.com",
         out])
    return out


def thumbnail(video, out, at):
    run([FFMPEG, "-y", "-v", "error", "-ss", f"{at:.2f}", "-i", video, "-frames:v", "1", "-q:v", "3", out])
    return out
