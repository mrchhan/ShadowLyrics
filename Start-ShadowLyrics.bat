@echo off
title ShadowLyrics
cd /d "%~dp0"
where ffmpeg >nul 2>nul || (
  echo FFmpeg not found. Install it with:  winget install Gyan.FFmpeg
  echo Then close this window and run again.
  pause & exit /b
)
if not exist .venv (
  echo First run: setting up ShadowLyrics...
  python -m venv .venv || (echo Python 3.10+ is needed: https://www.python.org/downloads/ & pause & exit /b)
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\pip install -r requirements.txt
)
if not exist .env copy .env.example .env >nul
if not exist "%USERPROFILE%\Desktop\ShadowLyrics.lnk" (
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\ShadowLyrics.lnk'); $s.TargetPath='%~dp0Start-ShadowLyrics.bat'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0assets\icon.ico'; $s.WindowStyle=7; $s.Description='ShadowLyrics - Shadow Creative Studio'; $s.Save()" >nul 2>nul
  echo Added a ShadowLyrics shortcut to your desktop.
)
echo Tip: add your own API keys in the app under "My API keys" (optional).
.venv\Scripts\python desktop.py
