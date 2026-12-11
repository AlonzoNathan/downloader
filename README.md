# YT Downloader

A small local web app for downloading videos to your computer. Paste a link, pick the format and quality, and click **Download**. The file goes straight to your Downloads folder.

It runs on your own PC. A tiny Python server uses [yt-dlp](https://github.com/yt-dlp/yt-dlp) to do the downloading, and the page talks to it at `http://127.0.0.1:8130`.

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

Then open http://127.0.0.1:8130. Keep the window open while you use it.

## "Sign in to confirm you're not a bot"

YouTube sometimes asks for this, especially after many downloads in a row. Start the server with the sign-in from a browser where you're logged in to YouTube (Firefox works best):

```powershell
$env:COOKIES_BROWSER="firefox"; python server.py
```

## Notes

- Only reachable from your own computer (it listens on `127.0.0.1`), and other websites can't trigger downloads.
- Show in folder and Delete file use Windows Explorer and the Recycle Bin, so those two buttons are Windows-only.
- Only download videos you have the right to save. YouTube's Terms of Service don't allow downloading most videos.
