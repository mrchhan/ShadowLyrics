# Installing ShadowLyrics

**ShadowLyrics does not include any API keys.** Everyone who downloads it uses their **own** keys, entered in the app under **⚙ My API keys**. Keys are saved only on your own computer and are never uploaded anywhere. Keys are optional: without them the app still makes full lyric videos.

| Feature | Needs a key? |
|---|---|
| Online lyrics search (LRCLIB) | No |
| Your own clips and photos as backgrounds | No |
| Animated scenes that move with the music, and beat effects | No |
| All text styles, languages (Urdu, English, Hindi, Bengali, Arabic), two-language mode | No |
| Transcribing vocals on your own PC (local Whisper) | No |
| Stock video clips | Your own **Pexels** and/or **Pixabay** key (free) |
| Find free music (Creative Commons songs) | Your own **Jamendo** key (free) |
| AI images, automatic translation, cloud transcription | Your own **OpenAI** key (paid, billed to you) |

---

## Easiest way: the Windows installer (recommended)

1. Go to the latest release: <https://github.com/mrchhan/ShadowLyrics/releases/latest>
2. Download **ShadowLyrics-Setup-x.y.z.exe** and run it.
3. If Windows shows “Windows protected your PC”, click **More info** → **Run anyway** (the app isn't code-signed yet).
4. Follow the steps. ShadowLyrics gets a desktop shortcut and a Start-menu entry with the Shadow icon.

Everything is included, so you don't need Python or FFmpeg. Your keys and videos are kept in `%LOCALAPPDATA%\ShadowLyrics` (paste that into File Explorer's address bar to open the folder). To uninstall, use **Windows Settings → Apps**.

The rest of this guide is for running ShadowLyrics **from the source code** instead (developers, Mac or Linux).

---

## 1. What you need

- Windows 10 or 11 (Mac and Linux: see section 9)
- About 3 GB of free disk space (the app, Python packages, and the Whisper model if you use it)
- An internet connection for the first setup

## 2. Download ShadowLyrics

**Option A: ZIP**
1. Open the ShadowLyrics page on GitHub.
2. Click the green **Code** button, then **Download ZIP**.
3. Right-click the ZIP, choose **Extract All…**, and put it somewhere simple, e.g. `C:\ShadowLyrics`.

**Option B: GitHub Desktop**
1. Click **Code**, then **Open with GitHub Desktop**.
2. Choose a folder and click **Clone**.

## 3. Install Python

1. Go to <https://www.python.org/downloads/> and download **Python 3.10 or newer** (3.12 or 3.13 is the safest choice, because a very new Python may not support every optional extra yet).
2. Run the installer. **Tick “Add python.exe to PATH”** at the bottom of the first screen, then click **Install Now**.
3. Check it worked: press **Windows key**, type `cmd`, open **Command Prompt** and run:
   ```
   python --version
   ```
   You should see something like `Python 3.12.x`.

## 4. Install FFmpeg (the video engine)

1. In **Command Prompt**, run:
   ```
   winget install Gyan.FFmpeg
   ```
   Accept the prompts.
2. **Close Command Prompt and open a new one**, then check:
   ```
   ffmpeg -version
   ```
   You should see version information.

> No `winget`? Download the “release full” build from <https://www.gyan.dev/ffmpeg/builds/> and unzip it to `C:\ffmpeg`. Then either add `C:\ffmpeg\bin` to your PATH, or set these two lines in the app's `.env` file (section 6.6):
> `FFMPEG_PATH=C:\ffmpeg\bin\ffmpeg.exe` and `FFPROBE_PATH=C:\ffmpeg\bin\ffprobe.exe`

## 5. Start the app

1. Open the ShadowLyrics folder and double-click **`Start-ShadowLyrics.bat`**.
2. **The first run takes a few minutes.** It creates a private Python environment (`.venv`) and installs everything it needs. Later starts take a few seconds.
3. A **ShadowLyrics** shortcut with the Shadow icon is added to your desktop. Use it to start the app next time.
4. The app opens in its own window. If the window module isn't available, it opens in your web browser at `http://127.0.0.1:8765` instead.

> If Windows shows “Windows protected your PC”, click **More info**, then **Run anyway**. The `.bat` file only sets up Python and starts the app; you can open it in Notepad to read it.

## 6. Add your own API keys (optional)

Click **⚙ My API keys** at the top of the app, or **Add my keys →** on the yellow banner.

### 6.1 Pexels: free stock videos (recommended)
1. Go to <https://www.pexels.com/api/> and click **Get Started**.
2. Create a free Pexels account, or log in.
3. Fill in the short form (e.g. *“Personal lyric video creation”*) and accept the terms.
4. Your key appears on the page under **Your API Key**. Copy it.
5. In ShadowLyrics, paste it into **Pexels**, click **Test**, then **SAVE MY KEYS**.

### 6.2 Pixabay: more free stock videos (optional)
1. Create a free account at <https://pixabay.com/> and log in.
2. Open <https://pixabay.com/api/docs/>. While you're logged in, your key appears in the **Parameters** section next to `key`.
3. Copy it, paste it into **Pixabay**, click **Test**, then **SAVE MY KEYS**.

### 6.3 OpenAI: AI images and translation (optional, paid)
1. Sign up at <https://platform.openai.com/>.
2. Go to **Settings → Billing** and add credit. API use is billed to *your* account.
3. **Recommended:** under **Settings → Limits**, set a monthly budget so you can't overspend.
4. Go to <https://platform.openai.com/api-keys>, click **Create new secret key**, and copy it. It is shown only once.
5. Paste it into **OpenAI**, click **Test**, then **SAVE MY KEYS**.

### 6.4 Jamendo: free songs for “Find free music” (optional)
1. Go to <https://devportal.jamendo.com/> and sign up (free).
2. Create an application (any name, e.g. *ShadowLyrics*). You'll get a **Client ID**.
3. Paste the Client ID into **Jamendo**, click **Test**, then **SAVE MY KEYS**.

Each song shows its licence:
- **FREE TO PUBLISH:** you can post it anywhere, as long as you keep the credit.
- **NON-COMMERCIAL:** you can post it with credit, but don't monetize the video or use it in ads.
- **PERSONAL USE ONLY** (“No Derivatives”): the licence doesn't allow putting the music into a video you publish.

ShadowLyrics fills in the credit line and music rights for you.

### 6.5 Where your keys are kept
- They're saved in a file called **`.env`** inside your ShadowLyrics folder, **on your computer only**.
- `.env` is listed in `.gitignore`, so it is **never uploaded to GitHub**, even if you publish your own copy.
- To change a key, paste a new one and click Save. To delete one, click **Remove**.
- If you ever think a key has leaked, delete it on the provider's website (Pexels, Pixabay or OpenAI) and create a new one.

### 6.6 Editing `.env` by hand (advanced)
Open `.env` in Notepad. Lines look like `PEXELS_API_KEY=your-key`. Save the file and restart the app.

## 7. Free transcription on your own PC (optional)

“Transcribe from audio” uses **Whisper**. It's installed automatically and runs on your computer for free, with no key needed.
- The first transcription downloads the speech model (about 500 MB for the default `small` model).
- For better accuracy on Urdu and Hindi, set `WHISPER_MODEL=medium` in `.env`. It's slower but more accurate.
- If you'd rather use OpenAI's cloud transcription, add your OpenAI key instead.

## 8. Make your first video

1. **Song:** add the audio in one of three ways:
   - **My file:** an MP3/WAV/M4A/FLAC on your computer.
   - **Find free music:** search free Creative Commons songs (needs your Jamendo key). Licence, credit and rights are filled in for you.
   - **From a link:** paste a Google Drive, Dropbox or OneDrive link shared as “Anyone with the link”, or a direct link to an audio file on your website. Streaming sites like YouTube and Spotify aren't supported.
2. **Lyrics:** search online, transcribe, or paste them. Pick the song language and, if you like, a second language to show underneath.
3. **Look:** choose **Animated scenes** (no keys needed) or stock/AI visuals, keep **Beat effects** on, and choose the visuals, style, format (YouTube 16:9 or Reels/Shorts 9:16), text animation and size.
4. **Music rights:** choose what gives you the right to publish the song (required).
5. Click **CREATE VIDEO**. When it's done, preview it and click **Download MP4**.

Videos are saved in the `data\jobs` folder inside ShadowLyrics. Every video carries the permanent **ShadowLyrics · Shadow Creative Studio** mark (see [LICENSE](LICENSE)).

## 9. Mac or Linux

```bash
# macOS (with Homebrew: https://brew.sh)
brew install python ffmpeg
# Ubuntu/Debian
sudo apt install python3 python3-venv ffmpeg

cd ShadowLyrics
chmod +x start.sh
./start.sh
```
Then add your keys in **⚙ My API keys**, just as on Windows.

## 10. Hosting it as a website for other people

On a shared website, every visitor must use their **own** keys. Set **`KEY_MODE=browser`**:
- Each visitor enters their keys in **⚙ My API keys**.
- The keys are kept **only in that visitor's browser** and sent with their own requests.
- The server never saves them, and keys in the server's `.env` are ignored.

```bash
docker build -t shadowlyrics .
docker run -d -p 8765:8765 \
  -e KEY_MODE=browser \
  -e APP_PASSWORD=choose-a-password \
  -v shadowlyrics-data:/data shadowlyrics
```
- `APP_PASSWORD` is optional in browser mode, but recommended: rendering uses a lot of CPU.
- Use any host that runs Docker: Railway, Render, a VPS, and so on. **Vercel and GitHub Pages can't run this app**, because it needs FFmpeg and long renders.
- Put the site behind HTTPS (most hosts do this automatically) so keys travel encrypted.

## 11. Updating

Download the new version and copy it over your old folder. **Keep your `.env` file**: it holds your keys. Then run `Start-ShadowLyrics.bat` as usual.

## 12. Troubleshooting

| Problem | Fix |
|---|---|
| `python` is not recognized | Reinstall Python and tick **Add to PATH**, then open a new Command Prompt |
| “FFmpeg not found” | Run `winget install Gyan.FFmpeg`, then **open a new** Command Prompt / restart the app |
| Key test says “rejected” | Copy the whole key again with no spaces, or create a new key |
| OpenAI says quota/billing error | Add credit under **Billing** on platform.openai.com |
| Scenes show only animated backgrounds | No stock/AI key was added, or no clips matched; add keys or a mood/theme |
| Urdu, Arabic or Hindi shows as boxes | Make sure the `fonts` folder is next to `app.py` (don't move files out of the folder) |
| “branding files have been modified” | A file in `engine` was changed. Re-download ShadowLyrics, keeping your `.env` |
| “App window extra skipped” or “Local transcription skipped” during setup | Your Python may be too new for that extra. The app still works (in your browser / without local Whisper). For both extras, install Python 3.12 from python.org, delete the `.venv` folder and run the .bat again: it picks 3.12 automatically |
| “That link opens a web page” | Share the file as “Anyone with the link”; for websites, link straight to the .mp3 file |
| Rendering is slow | Choose **Speed → Faster render**; close other heavy apps |
| Transcription is slow | Normal on CPU. Use `WHISPER_MODEL=base` for speed, or an OpenAI key |
