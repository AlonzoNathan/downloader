# YT Downloader

A small local web app for downloading videos to your computer. Paste a link, pick the format and quality, and click **Download**. The file goes straight to your Downloads folder.

**Website:** https://alonzonathan.github.io/downloader/ · **App:** https://alonzonathan.github.io/downloader/app/

Browsers can't save YouTube videos on their own, so the downloading is done by a small helper (`server.py`, using [yt-dlp](https://github.com/yt-dlp/yt-dlp)) running on your PC. Start the helper, then use the app on the website or at `http://127.0.0.1:8130`. Both are the same page.

## Features

- **Video or audio only:** MP4, MKV and WebM for video, or MP3, M4A, Opus, WAV and FLAC for audio
- **Real quality list:** after you paste a link, it looks up what that video actually has (e.g. 1440p, 1080p, 720p…)
- **Live progress:** thumbnail, Fetch → Video → Audio → Merge → Done steps, speed, size and time left
- **Stop** a running download (its partial files are deleted)
- **Show in folder**, **Delete file** (to the Recycle Bin) and **Remove** from the list
- MP4 prefers H.264 when available, so it plays in any player or editor

## Setup (Windows)

Needs [Python 3.10+](https://www.python.org/downloads/).

```powershell
python -m pip install -r requirements.txt
```

This installs yt-dlp, a bundled ffmpeg (to join video and audio and convert audio), and Deno (which yt-dlp needs to read YouTube's formats).

## Run

Double-click `start.bat`, or:

```powershell
python server.py
```

Then open the app at https://alonzonathan.github.io/downloader/app/ or http://127.0.0.1:8130. Keep the helper window open while you use it. The first time you use the website version, your browser may ask to allow access to your local network. Click **Allow** so the page can reach the helper.

## Project layout

- `server.py`: the helper that does the downloads
- `docs/index.html`: the landing page (GitHub Pages)
- `docs/app/index.html`: the app, served both by GitHub Pages and by the helper

## "Sign in to confirm you're not a bot"

YouTube sometimes asks for this, especially after many downloads in a row. Start the server with the sign-in from a browser where you're logged in to YouTube (Firefox works best):

```powershell
$env:COOKIES_BROWSER="firefox"; python server.py
```

## Notes

- The helper is only reachable from your own computer (it listens on `127.0.0.1`). Only its own page and the GitHub Pages app may control it; other websites are refused. If you fork this, change `ALLOWED_ORIGINS` in `server.py` to your own `https://<you>.github.io`.
- Show in folder and Delete file use Windows Explorer and the Recycle Bin, so those two buttons are Windows-only.
- Only download videos you have the right to save. YouTube's Terms of Service don't allow downloading most videos.
