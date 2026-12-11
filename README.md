# YT Downloader

A small local web app for downloading videos to your computer. Paste a link, pick the format and quality, and click **Download**. The file goes straight to your Downloads folder.

**App:** https://alonzonathan.github.io/downloader/

Browsers can't save YouTube videos on their own, so the downloading is done by a small helper (`server.py`, using [yt-dlp](https://github.com/yt-dlp/yt-dlp)) running on your PC. Start the helper, then use the app on the website or at `http://127.0.0.1:8130`. Both are the same page.

## Features

- **Video or audio only:** MP4, MKV and WebM for video, or MP3, M4A, Opus, WAV and FLAC for audio
- **Real quality list:** after you paste a link, it looks up what that video actually has (e.g. 1440p, 1080p, 720p…)
- **Live progress:** thumbnail, Fetch → Video → Audio → Merge → Done steps, speed, size and time left
- **Stop** a running download (its partial files are deleted)
- **Show in folder**, **Delete file** (to the Recycle Bin) and **Remove** from the list
- MP4 prefers H.264 when available, so it plays in any player or editor

## Easiest: Downloader.exe (Windows)

1. Download [Downloader.exe](https://github.com/AlonzoNathan/downloader/releases/latest/download/Downloader.exe) from Releases. It has the helper, yt-dlp, ffmpeg and Deno built in, so there's nothing else to install.
2. Double-click it. It opens the app in your browser; keep its window open while you download.
   - The exe isn't code-signed, so Windows may show "Windows protected your PC". Click **More info → Run anyway**.
   - It takes a few seconds to start, because it unpacks itself first.

## Run from source

Needs [Python 3.10+](https://www.python.org/downloads/).

```powershell
python -m pip install -r requirements.txt
```

This installs yt-dlp, a bundled ffmpeg (to join video and audio and convert audio), and Deno (which yt-dlp needs to read YouTube's formats).

Then double-click `start.bat`, or:

```powershell
python server.py
```

Then open the app at https://alonzonathan.github.io/downloader/ or http://127.0.0.1:8130. Keep the helper window open while you use it. The first time you use the website version, your browser may ask to allow access to your local network. Click **Allow** so the page can reach the helper.

## Your own cloud copy (use it from any device)

Run the downloader on a free [Render](https://render.com) server, and you can use it from Chrome on any computer or phone. The file downloads straight to whatever device you're on.

1. Sign up at render.com with your GitHub account.
2. Click **New → Blueprint**, pick this repo, and type a **PASSWORD** when asked. Anyone with the link needs this password.
3. When it's built, open the `https://downloader-….onrender.com` address Render shows you and enter your password.

Expect a few things:

- **YouTube blocks most cloud servers** with "Sign in to confirm you're not a bot". To get past it, give the server your YouTube cookies:
  1. In Chrome, install a cookies.txt exporter extension (for example "Get cookies.txt LOCALLY").
  2. Open youtube.com while signed in, and export the cookies for youtube.com.
  3. In Render, open your service, then **Environment → Secret Files**. Add a file named `cookies.txt` with what you exported, and save.

  The server then acts as your YouTube account, so use a spare Google account rather than your main one. Export a fresh file when they expire.
- **The free server sleeps** after 15 minutes without use. The first visit then takes about a minute to wake it.
- **Files are kept on the server for an hour**, then deleted.

## Project layout

- `server.py`: the helper that does the downloads
- `docs/index.html`: the app, served both by GitHub Pages and by the helper
- `Dockerfile`, `render.yaml`: the cloud copy
- `build.bat`: builds `dist\Downloader.exe` (needs `python -m pip install pyinstaller` too)

## "Sign in to confirm you're not a bot"

YouTube sometimes asks for this, especially after many downloads in a row. In the app, set **Sign in with** to the browser you're signed in to YouTube with, then click **Retry** on the failed download.

- **Firefox** works best.
- **Chrome and Edge** lock and encrypt their sign-in data on Windows. If the app says it couldn't read it, close that browser completely (check the system tray too) and Retry, or use Firefox.

You can also set a default when running from source: `$env:COOKIES_BROWSER="firefox"; python server.py`

## Notes

- The helper is only reachable from your own computer (it listens on `127.0.0.1`). Only its own page and the GitHub Pages app may control it; other websites are refused. If you fork this, change `ALLOWED_ORIGINS` in `server.py` to your own `https://<you>.github.io`.
- Show in folder and Delete file use Windows Explorer and the Recycle Bin, so those two buttons are Windows-only.
- Only download videos you have the right to save. YouTube's Terms of Service don't allow downloading most videos.
