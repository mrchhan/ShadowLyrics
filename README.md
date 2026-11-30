<p align="center"><img src="assets/icon.png" alt="ShadowLyrics icon" width="140"></p>

# ShadowLyrics: cinematic lyric videos

*A Shadow Creative Studio tool.*

You give it a song. It works out the lyrics and their timing, finds visuals that match each part of the song, and renders a cinematic MP4 for YouTube (16:9), Reels/TikTok/Shorts (9:16) or square posts (1:1).

The same app runs on your **desktop** and on the **web**: a desktop window when you run it on your PC, or a password-protected website on a server so you can use it from your phone, anywhere.

## What it does

| Step | Options |
|---|---|
| **Song audio** | Your own file, **free Creative Commons songs from Jamendo** (licence and credit filled in automatically), or a **link** to a file you own (Google Drive, Dropbox, OneDrive, your website). No ripping from YouTube/Spotify. |
| **Lyrics** | Find synced lyrics online (LRCLIB, free), transcribe the vocals with Whisper (local and free, or the OpenAI API), or paste/type them. Plain pasted lyrics are timed automatically to the vocals. Everything goes into an editor first, so you can fix mistakes. |
| **Visuals** | Stock footage (Pexels / Pixabay, free for commercial use), AI images (OpenAI) with slow camera moves, your own clips and photos, or generated animated backgrounds. *Mix* alternates between them. Each scene's search uses keywords from its lyrics plus your mood/theme. |
| **Animated scenes** | No keys needed: light particles, light rays, warp stars, neon waves, a music visualizer, and rain with lightning. They react to the song's loudness and beat, and are picked to match each part of the lyrics (or choose one). |
| **Beat effects** | Scene changes land on the beat, with soft light flashes and subtle camera shake on strong beats. |
| **Cinematic look** | Style grades (Shadow blue & red, Cinematic teal & orange, Dreamy, Noir, Neon, Clean), film grain, vignette, 2.39:1 letterbox bars, crossfades, slow-motion stock clips, and push-in / pull-out / pan camera moves on stills. |
| **Languages** | Urdu, English, Hindi, Bengali and Arabic, with correct joined letters and right-to-left text. Urdu uses Nastaliq. **Two languages at once**: the second appears under each line (paste it, or translate/transliterate automatically with an OpenAI key, including Roman Urdu / Hinglish). Fonts are picked per line, so mixed-language songs work too. |
| **Text** | Large by default (Medium / Large / Extra large), thick outline and a soft shadow so it reads on any footage. Animations: focus-pull, karaoke word highlight, rise, typewriter or fade. Fonts: Anton, Montserrat or Lora (bundled). Colours, position and uppercase are all adjustable. Adds a title card on the intro and a credit line at the end. |
| **Branding** | Every video carries a permanent **ShadowLyrics · Shadow Creative Studio** mark: in the cinema bar on widescreen videos, and at the top on vertical and square ones. The MP4's metadata also names ShadowLyrics. It can't be turned off: the renderer refuses to run if the branding file is altered, and the [LICENSE](LICENSE) forbids removing it. |
| **Rights** | You choose the rights basis for every video. It's saved as `rights.json` with your licence note, the footage credits and a ready-to-paste upload description. |

> **Download (Windows):** get **ShadowLyrics-Setup.exe** from the [latest release](https://github.com/mrchhan/ShadowLyrics/releases/latest). It includes everything, so you don't need Python or FFmpeg.
> **Installation:** see **[INSTALL.md](INSTALL.md)** for full step-by-step setup.
> **API keys:** ShadowLyrics ships with **no keys**. Every user adds their **own** keys in the app (**⚙ My API keys**). They're saved only on that user's computer, or only in their browser on a hosted site.

## Run it on Windows (desktop)

1. Install **Python 3.10+** from python.org (tick *Add to PATH*).
2. Install **FFmpeg**: open a terminal and run `winget install Gyan.FFmpeg`.
3. Double-click **`Start-ShadowLyrics.bat`**. The first run installs everything, then the app opens in its own window.
4. Open `.env` (created on the first run) and add any keys you have. Everything is optional:
   - `PEXELS_API_KEY` / `PIXABAY_API_KEY`: free stock footage keys
   - `OPENAI_API_KEY`: AI images, plus cloud transcription if you don't want local Whisper

Without any keys it still works: it uses LRCLIB, local Whisper and the animated backgrounds.

## Run it on the web (use it from anywhere)

```bash
cp .env.example .env        # set APP_PASSWORD (required online) and your keys
docker build -t shadowlyrics .
docker run -d -p 8765:8765 --env-file .env -v shadowlyrics-data:/data shadowlyrics
```

This runs on any VPS (Hetzner, DigitalOcean, AWS Lightsail and so on). Put it behind HTTPS, for example with Caddy or Cloudflare Tunnel.

**Always set `APP_PASSWORD` when it's online.** The site spends your API credits.

Rendering is CPU-heavy, so 2+ vCPUs is recommended. A 3–4 minute song takes several minutes. If you choose *Faster render*, the camera moves are rendered at lower resolution to save time.

## Keeping videos up on YouTube and social media

YouTube Content ID and the Meta/TikTok systems recognise songs by their **audio fingerprint**, not the visuals. A video stays up for good only when you have the right to the music:

- **Your own songs.** Register them with a distributor (e.g. DistroKid) so *you* collect any claims.
- **Royalty-free / licensed libraries:** YouTube Audio Library, Pixabay Music, Epidemic Sound, Artlist. Clear your channel in their dashboard.
- **AI music** from Suno or Udio on a paid plan that grants commercial rights.
- **Public-domain** recordings, or **written permission** from the label/artist.

Lyrics are also copyrighted separately from the recording. For other people's songs, the lyrics need a licence too (or permission).

ShadowLyrics doesn't include tricks to hide songs from detection (pitch-shifting, speed changes and similar). Those don't make a video legal. They lead to strikes and can get a channel terminated.

## Project layout

```
app.py              web server + API (also used by the desktop app)
desktop.py          desktop launcher (native window via pywebview)
engine/lyrics.py    LRC parsing, LRCLIB search, Whisper, lyric↔vocal alignment
engine/visuals.py   scenes, keywords, Pexels/Pixabay, AI images, generated backgrounds
engine/render.py    FFmpeg: camera moves, crossfades, grading, animated lyrics (ASS)
engine/pipeline.py  runs a job end to end, writes rights.json
static/index.html   the interface (works on phone and desktop)
fonts/              bundled open-licence fonts (OFL): Anton, Montserrat, Lora + Noto Nastaliq Urdu,
                    Noto Naskh/Sans Arabic, Noto Sans Devanagari, Noto Sans Bengali
```

## Licence

Free to use, including for commercial videos. The Shadow Creative Studio mark must stay. See [LICENSE](LICENSE).
