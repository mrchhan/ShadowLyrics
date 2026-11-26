@echo off
setlocal
title ShadowLyrics
cd /d "%~dp0"

where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo FFmpeg not found. Install it with:  winget install Gyan.FFmpeg
  echo Then close this window and run ShadowLyrics again.
  goto :fail
)

rem ---- Is setup complete? (checks the installed parts, not just the folder)
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import fastapi, uvicorn, multipart, requests, PIL" >nul 2>nul
  if not errorlevel 1 goto :run
  echo Previous setup was incomplete - repairing it...
  rmdir /s /q .venv
)

echo First run: setting up ShadowLyrics. This takes a few minutes...
set "PYCMD="
py -3.13 -c "import sys" >nul 2>nul && set "PYCMD=py -3.13" && goto :havepy
py -3.12 -c "import sys" >nul 2>nul && set "PYCMD=py -3.12" && goto :havepy
py -3.11 -c "import sys" >nul 2>nul && set "PYCMD=py -3.11" && goto :havepy
py -3.10 -c "import sys" >nul 2>nul && set "PYCMD=py -3.10" && goto :havepy
set "PYCMD=python"
:havepy
echo Using Python: %PYCMD%
%PYCMD% -m venv .venv
if errorlevel 1 (
  echo Could not create the Python environment. Python 3.10+ is needed: https://www.python.org/downloads/
  goto :fail
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Setup failed while installing the core parts - see the messages above.
  rmdir /s /q .venv
  goto :fail
)
echo.
echo Installing optional extras (the app still works if these are skipped)...
".venv\Scripts\python.exe" -m pip install "pywebview>=5.0"
if errorlevel 1 echo   - App window extra skipped: ShadowLyrics will open in your web browser instead.
".venv\Scripts\python.exe" -m pip install "faster-whisper>=1.0"
if errorlevel 1 echo   - Local transcription skipped: paste lyrics, search online, or add an OpenAI key.

:run
if not exist .env copy .env.example .env >nul
if not exist "%USERPROFILE%\Desktop\ShadowLyrics.lnk" (
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\ShadowLyrics.lnk'); $s.TargetPath='%~dp0Start-ShadowLyrics.bat'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0assets\icon.ico'; $s.Description='ShadowLyrics - Shadow Creative Studio'; $s.Save()" >nul 2>nul
)
echo.
echo Starting ShadowLyrics... (keep this window open while you use the app)
".venv\Scripts\python.exe" desktop.py
if errorlevel 1 (
  echo.
  echo ShadowLyrics stopped with an error - see the messages above.
  goto :fail
)
exit /b 0

:fail
echo.
pause
exit /b 1
