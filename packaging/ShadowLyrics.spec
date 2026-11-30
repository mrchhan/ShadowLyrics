# PyInstaller recipe for the Windows app (built automatically by GitHub Actions — see .github/workflows)
import os
from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
datas = [
    (os.path.join(ROOT, "static"), "static"),
    (os.path.join(ROOT, "fonts"), "fonts"),
    (os.path.join(ROOT, "assets"), "assets"),
    (os.path.join(ROOT, ".env.example"), "."),
    (os.path.join(ROOT, "LICENSE"), "."),
    (os.path.join(ROOT, "engine", "brand.py"), "engine"),   # checked at render time (Shadow mark protection)
]
if os.path.isdir(os.path.join(ROOT, "packaging", "ffmpeg")):
    datas.append((os.path.join(ROOT, "packaging", "ffmpeg"), "ffmpeg"))

binaries, hidden = [], collect_submodules("uvicorn") + ["multipart", "python_multipart", "platformdirs"]
for pkg in ("faster_whisper", "ctranslate2", "onnxruntime", "tokenizers", "webview", "clr_loader", "pythonnet"):
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hidden += h
    except Exception:
        pass

a = Analysis([os.path.join(ROOT, "desktop.py")], pathex=[ROOT], binaries=binaries, datas=datas,
             hiddenimports=hidden, excludes=["tkinter", "matplotlib", "torch"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="ShadowLyrics", console=False,
          icon=os.path.join(ROOT, "assets", "icon.ico"))
coll = COLLECT(exe, a.binaries, a.datas, name="ShadowLyrics")
