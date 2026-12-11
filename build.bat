@echo off
rem Builds dist\Downloader.exe: the helper plus yt-dlp, ffmpeg and Deno in one file.
rem Needs: python -m pip install -r requirements.txt pyinstaller
cd /d "%~dp0"
for /f "delims=" %%i in ('where deno') do set DENO=%%i
python -m PyInstaller --noconfirm --onefile --name Downloader ^
  --add-data "%~dp0docs\index.html;docs" ^
  --add-binary "%DENO%;." ^
  --collect-data imageio_ffmpeg ^
  --collect-all yt_dlp_ejs ^
  --workpath build --specpath build ^
  server.py
