"""Runs one render job end to end."""
from __future__ import annotations

import json
import os
import time

from . import lyrics as L
from . import render as R
from . import visuals as V

RIGHTS = {
    "own": "My own original song",
    "licensed": "Royalty-free / licensed track (I hold the licence)",
    "cc": "Creative Commons music (e.g. Jamendo), credited to the artist",
    "ai_music": "AI-generated music with a commercial licence",
    "public_domain": "Public domain recording and lyrics",
    "permission": "Written permission from the rights holder",
    "personal": "Personal use only — not for publishing",
}


def run_job(job_dir: str, audio: str, s: dict, log, progress):
    t0 = time.time()
    work = os.path.join(job_dir, "work")
    os.makedirs(work, exist_ok=True)

    progress(2, "Reading audio")
    duration = R.probe_duration(audio)
    log(f"Song length {duration:.1f}s")

    # ---- lyrics
    progress(5, "Preparing lyrics")
    text = (s.get("lyrics") or "").strip()
    mode = s.get("lyrics_mode", "text")
    lang1, lang2 = s.get("lang1", "auto"), s.get("lang2", "none")
    hint = lang1 if lang1 in L.LANGS else None
    if mode == "transcribe" or (not text and mode != "none"):
        lines = L.transcribe(audio, s.get("whisper_engine", "auto"), log=log, language=hint)
    elif L.is_lrc(text):
        lines = L.parse_lrc(text)
        log(f"Synced lyrics: {len(lines)} lines")
    elif text and s.get("align", True) and any(L.whisper_available().values()):
        log("Matching your lyrics to the vocals with Whisper…")
        heard = L.transcribe(audio, s.get("whisper_engine", "auto"), log=log, language=hint)
        lines = L.align_to_audio(L.plain_lines(text), heard, duration)
    elif text:
        log("Plain lyrics without a transcriber — spreading them evenly. Tip: paste synced LRC for exact timing.")
        lines = L.plain_to_timed(text, duration)
    else:
        lines = []
    lines = L.finalize(lines, duration)
    with open(os.path.join(job_dir, "lyrics.lrc"), "w", encoding="utf-8") as f:
        f.write(L.to_lrc(lines))

    # ---- second language, shown together with the first
    if lang2 in L.LANGS and lines:
        text2 = (s.get("lyrics2") or "").strip()
        if not text2:
            log(f"Translating lyrics to {L.LANGS[lang2]}…")
            progress(7, "Translating lyrics")
            try:
                text2 = L.translate_text(L.to_lrc(lines), lang2, lang1)
            except Exception as e:
                log(f"Second language skipped: {e}")
        n = L.match_second(lines, text2)
        if text2:
            log(f"Second language ({L.LANGS[lang2]}): matched {n}/{len(lines)} lines")
            alt_lines = [L.Line(l.start, l.end, l.alt) for l in lines if l.alt]
            with open(os.path.join(job_dir, "lyrics-second.lrc"), "w", encoding="utf-8") as f:
                f.write(L.to_lrc(alt_lines))
    # visuals are searched in English: use whichever language track is English
    for l in lines:
        if L.detect_script(l.text) == "en" and lang1 != "roman":
            l.vis = l.text
        elif l.alt and L.detect_script(l.alt) == "en" and lang2 != "roman":
            l.vis = l.alt
    if lines and not any(l.vis for l in lines):
        log("No English lyrics to pick visuals from — using your mood/theme for every scene.")

    # ---- visuals
    fmt = s.get("format", "16:9")
    w, h = R.size_for(fmt)
    portrait = h > w
    style = s.get("style", "shadow")
    progress(10, "Planning scenes")
    beat_fx = s.get("beat_fx", True)
    A = None
    try:
        from . import beats as B
        progress(9, "Listening to the beat")
        A = B.analyze(audio)
        log(f"Beat: {len(A['beats'])} beats, {len(A['strong'])} strong")
    except Exception as e:
        log(f"Beat analysis skipped ({e})")
    scenes = V.build_scenes(lines, duration, float(s.get("scene_seconds", 7)),
                            beats=(A["beats"] if (A and beat_fx) else None))
    log(f"{len(scenes)} scenes")
    V.assign_visuals(scenes, work, s.get("visual_mode", "mix"), s.get("mood", ""), style, portrait, w, h,
                     user_media=s.get("media_paths"), log=log, animation=s.get("animation_fx", "auto"),
                     progress=lambda i, n: progress(10 + int(30 * i / n), f"Finding visuals {i}/{n}"))

    # ---- clips (shorter crossfades when cutting on the beat)
    xf = 0.35 if (beat_fx and A) else R.XF
    clips = []
    for i, sc in enumerate(scenes):
        out = os.path.join(work, f"clip_{i:03d}.mp4")
        try:
            R.make_clip(sc, i, sc.dur + xf, w, h, out, s.get("quality", "standard"), A, style)
        except Exception as e:
            log(f"Scene {i + 1}: couldn't use that media ({e}); using an animated scene instead")
            sc.src, sc.kind = "particles", "anim"
            R.make_clip(sc, i, sc.dur + xf, w, h, out, s.get("quality", "standard"), A, style)
        clips.append(out)
        progress(40 + int(35 * (i + 1) / len(scenes)), f"Filming scene {i + 1}/{len(scenes)}")

    progress(77, "Crossfading scenes")
    base = R.stitch(clips, [sc.dur for sc in scenes], os.path.join(work, "base.mp4"),
                    R.TRANSITIONS.get(style, ["fade"]), xf=xf)

    # ---- lyrics + grade + audio
    letterbox = 0
    if s.get("letterbox", True) and not portrait and fmt == "16:9":
        letterbox = int((h - w / 2.39) / 2)
    credit = (s.get("credit") or "").strip()
    stock_credits = sorted({sc.credit for sc in scenes if sc.credit and "AI" not in sc.credit})
    ass = R.build_ass(lines, w, h, s, s.get("title", ""), s.get("artist", ""), credit, duration, letterbox)
    ass_path = os.path.join(work, "lyrics.ass")
    strong = A["strong"] if (A and beat_fx) else []
    if strong:
        ass = ass.rstrip("\n") + "\n" + "\n".join(R.beat_flash_events(strong, w, h, style)) + "\n"
    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(ass)
    progress(85, "Grading, adding lyrics and music")
    name = _safe(f"{s.get('artist', '')} - {s.get('title', '')}".strip(" -")) or "lyric-video"
    final = os.path.join(job_dir, f"{name} ({fmt.replace(':', 'x')}).mp4")
    R.finish(base, audio, ass_path, final, style, letterbox, w, h, strong=strong)
    R.thumbnail(final, os.path.join(job_dir, "thumb.jpg"), min(duration / 2, (lines[0].start + 1) if lines else 2))

    # ---- rights record + description text for uploads
    rights = s.get("rights", "")
    desc = []
    if s.get("title"):
        desc.append(f"{s.get('title')}" + (f" — {s.get('artist')}" if s.get("artist") else ""))
    if credit:
        desc.append(credit)
    if stock_credits:
        desc.append("Footage: " + "; ".join(stock_credits))
    if any(sc.credit == "AI-generated image" for sc in scenes):
        desc.append("Some visuals are AI-generated.")
    record = {"rights_basis": RIGHTS.get(rights, rights), "rights_note": s.get("rights_note", ""),
              "credit": credit, "footage_credits": stock_credits, "created": time.strftime("%Y-%m-%d %H:%M"),
              "suggested_description": "\n".join(desc)}
    with open(os.path.join(job_dir, "rights.json"), "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2, ensure_ascii=False)
    log(f"Done in {time.time() - t0:.0f}s")
    progress(100, "Done")
    return final, record


def _safe(s):
    return "".join(c for c in s if c.isalnum() or c in " -_()").strip()[:80]
