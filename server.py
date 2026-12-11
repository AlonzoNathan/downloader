"""Local YouTube downloader: open http://127.0.0.1:8130 (or the GitHub Pages app), paste a link,
file lands in ~/Downloads.
Run:  python server.py   (or Downloader.exe, built with build.bat)
If YouTube says "Sign in to confirm you're not a bot": pick your browser under "Sign in with" in the app
(or set a default: $env:COOKIES_BROWSER="firefox"; python server.py).
"""
import gc, glob, hmac, json, os, shutil, subprocess, sys, tempfile, threading, time, uuid, webbrowser
from urllib.parse import quote
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path

import yt_dlp

FROZEN = getattr(sys, "frozen", False)  # running as Downloader.exe
HERE = Path(sys._MEIPASS) if FROZEN else Path(__file__).parent
if FROZEN:  # the exe carries its own deno.exe; yt-dlp looks for it on PATH
    os.environ["PATH"] = str(HERE) + os.pathsep + os.environ["PATH"]
APP_URL = "https://alonzonathan.github.io/downloader/"
PAGE = HERE / "docs" / "index.html"  # same page GitHub Pages serves
# websites allowed to drive this helper: itself, and the GitHub Pages copy of the app
ALLOWED_ORIGINS = {"http://127.0.0.1:8130", "http://localhost:8130", "https://alonzonathan.github.io"}
# Cloud mode: hosting services (Render etc.) set PORT. The server keeps files briefly and the page
# saves them to whichever device you're on. A password keeps it yours.
CLOUD = bool(os.environ.get("PORT"))
PASSWORD = os.environ.get("PASSWORD", "")
if CLOUD and not PASSWORD:
    raise SystemExit("Set a PASSWORD environment variable, so strangers can't use your server")
DOWNLOADS = Path(tempfile.gettempdir()) / "downloads" if CLOUD else Path.home() / "Downloads"
DOWNLOADS.mkdir(parents=True, exist_ok=True)
COOKIES = None  # YouTube blocks most cloud servers; a cookies.txt from your browser gets past that
if CLOUD and (src := Path(os.environ.get("COOKIES_FILE", "/etc/secrets/cookies.txt"))).is_file():
    COOKIES = DOWNLOADS.parent / "yt-cookies.txt"
    shutil.copy(src, COOKIES)  # yt-dlp writes cookies back, and secret files are read-only
try:  # pip install imageio-ffmpeg bundles an ffmpeg binary
    import imageio_ffmpeg
    FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
except ImportError:
    FFMPEG = shutil.which("ffmpeg")
if not FFMPEG:
    raise SystemExit("ffmpeg is needed: python -m pip install imageio-ffmpeg")

# what the page may ask for; anything else is rejected
# value: yt-dlp sort preference for that container (mp4 prefers H.264 so it plays everywhere, when the quality has it)
VIDEO_EXTS = {"mp4": ["vcodec:h264", "ext:mp4:m4a"], "mkv": [], "webm": ["ext:webm:webm"]}
AUDIO_EXTS = {"mp3", "m4a", "opus", "wav", "flac"}
AUDIO_KBPS = {"best", "320", "192", "128"}
BROWSERS = {"firefox", "chrome", "edge", "brave", "opera", "vivaldi", "chromium"}  # "Sign in with" choices

jobs = {}  # ponytail: in-memory, lost on restart; fine for a personal tool
partials = {}  # job id -> temp files yt-dlp is writing, deleted if the job is stopped


def base_opts(browser=None):
    opts = {
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,  # the page shows progress; keep the terminal quiet
        # trust Windows' certificate store, not certifi's list: antivirus HTTPS scanning (Avast etc.)
        # adds its own root there, and without it every request fails certificate checks
        "compat_opts": {"no-certifi"},
        "no_color": True,
        "ffmpeg_location": FFMPEG,
        # YouTube needs a JS runtime to unlock formats; yt-dlp only tries deno by default
        "js_runtimes": {"node": {}, "deno": {}},
    }
    # YouTube sometimes demands sign-in: use the session of a browser you're signed in to YouTube with
    if COOKIES:
        opts["cookiefile"] = str(COOKIES)
    elif not CLOUD and (browser := browser or os.environ.get("COOKIES_BROWSER")):
        opts["cookiesfrombrowser"] = (browser,)
    return opts


def friendly(e, browser):
    """yt-dlp's error, reworded for the two problems people actually hit."""
    msg = str(e).splitlines()[-1]
    while msg.startswith("ERROR: "):  # yt-dlp sometimes doubles it
        msg = msg[7:]
    if "Sign in to confirm" in msg and CLOUD:
        return ("YouTube is blocking this server. Add your YouTube cookies.txt to the server as a secret file "
                "(see the README), or use Downloader.exe on your PC." if not COOKIES else
                "YouTube is still blocking this server. Your cookies.txt may have expired: export a fresh one.")
    if "Sign in to confirm" in msg:
        return ("YouTube wants you to sign in. Under \"Sign in with\", pick the browser you use YouTube in, "
                "then click Retry." if not browser else
                f"YouTube still wants a sign-in. Make sure you're signed in to YouTube in {browser.title()}, then Retry.")
    if browser and any(w in msg.lower() for w in ("cookie", "decrypt", "database", "keyring")):
        name = browser.title()
        if browser == "firefox":
            return f"Couldn't read Firefox's sign-in. Open Firefox once, sign in to YouTube, then Retry. ({msg[:160]})"
        # Chromium browsers lock the file while any window is open and encrypt it against other apps
        return (f"Couldn't read {name}'s sign-in. {name} locks it while any {name} window is open (this page too, "
                f"if it's open in {name}), and often encrypts it so other apps can't read it. Most reliable fix: "
                f"sign in to YouTube in Firefox, set \"Sign in with\" to Firefox, then Retry.")
    return msg


def lookup(url, browser=None):
    """Title, thumbnail and the video heights this link really has."""
    with yt_dlp.YoutubeDL(base_opts(browser)) as ydl:
        info = ydl.extract_info(url, download=False, process=False)
    heights = sorted({f["height"] for f in info.get("formats") or [] if f.get("height") and f.get("vcodec") != "none"}, reverse=True)
    return {"title": info.get("title"), "thumbnail": info.get("thumbnail"), "uploader": info.get("uploader"),
            "duration": info.get("duration"), "heights": heights}


def choice_opts(kind, ext, quality):
    """yt-dlp options for the picked type/format/quality, plus a short label for the card."""
    if kind == "audio":
        pp = {"key": "FFmpegExtractAudio", "preferredcodec": ext}
        lossless = ext in ("wav", "flac")
        if not lossless and quality != "best":
            pp["preferredquality"] = quality
        label = ext.upper() + ("" if lossless or quality == "best" else f" {quality}k")
        return {"format": "ba/b", "postprocessors": [pp]}, label
    height = int(quality) if quality != "best" else None
    sort = [f"res:{height}" if height else "res", *VIDEO_EXTS[ext]]
    # webm can't hold every codec; fall back to mkv rather than fail
    merge = "webm/mkv" if ext == "webm" else ext
    label = f"{quality}p {ext.upper()}" if height else f"Best {ext.upper()}"
    return {"format": "bv*+ba/b", "format_sort": sort, "merge_output_format": merge}, label


def sweep():
    # ponytail: files live 1h on the server (the page saves them as soon as they finish); disk is the ceiling
    for f in DOWNLOADS.iterdir():
        if time.time() - f.stat().st_mtime > 3600:
            f.unlink(missing_ok=True)


def remove_partials(job_id):
    gc.collect()  # yt-dlp leaves the .part file open on cancel; collecting the dead downloader closes it
    for tmp in partials.pop(job_id, set()):
        for f in [tmp, tmp + ".ytdl", *glob.glob(glob.escape(tmp) + "-Frag*")]:
            try:
                os.remove(f)
            except OSError:
                pass


# Explorer opened by a background program lands behind other windows and, if the folder is
# already open, doesn't select anything. This reuses or opens the folder window, selects the
# file, and brings the window to the front.
REVEAL_PS = r'''
$f = $env:DL_FILE; $dir = Split-Path $f; $name = Split-Path $f -Leaf
Add-Type @"
using System; using System.Runtime.InteropServices;
public static class Win {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
  [DllImport("user32.dll")] public static extern void keybd_event(byte k, byte s, int f, int e);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, IntPtr p);
  [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint a, uint b, bool on);
  [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr h);
  [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
}
"@
$sh = New-Object -ComObject Shell.Application
function Find-Win { $sh.Windows() | Where-Object { $_.Document.Folder -and $_.Document.Folder.Self.Path -eq $dir } | Select-Object -First 1 }
$w = Find-Win
if (-not $w) {
  Start-Process explorer.exe -ArgumentList "`"$dir`""
  for ($i = 0; $i -lt 50 -and -not $w; $i++) { Start-Sleep -Milliseconds 100; $w = Find-Win }
}
if (-not $w) { exit 1 }
for ($i = 0; $i -lt 30; $i++) {  # the folder view needs a moment before it can select
  $item = $w.Document.Folder.ParseName($name)
  if ($item) { try { $w.Document.SelectItem($item, 1 + 4 + 8 + 16); break } catch {} }
  Start-Sleep -Milliseconds 100
}
$h = [IntPtr]$w.HWND
if ([Win]::IsIconic($h)) { [Win]::ShowWindow($h, 9) | Out-Null }
# Windows only lets the active app raise windows: borrow the active window's input focus
# (AttachThreadInput), plus a tap of Alt, which together let this script bring Explorer forward
$me = [Win]::GetCurrentThreadId(); $fg = [Win]::GetWindowThreadProcessId([Win]::GetForegroundWindow(), [IntPtr]::Zero)
[Win]::keybd_event(0x12, 0, 0, 0); [Win]::keybd_event(0x12, 0, 2, 0)
[Win]::AttachThreadInput($me, $fg, $true) | Out-Null
[Win]::BringWindowToTop($h) | Out-Null
[Win]::SetForegroundWindow($h) | Out-Null
[Win]::AttachThreadInput($me, $fg, $false) | Out-Null
'''


def reveal(path):
    # path goes through an env var, never into the command text
    subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", REVEAL_PS],
                     env={**os.environ, "DL_FILE": path}, creationflags=subprocess.CREATE_NO_WINDOW)


def to_recycle_bin(path):
    # path goes through an env var, never into the command text
    script = ("Add-Type -AssemblyName Microsoft.VisualBasic; [Microsoft.VisualBasic.FileIO.FileSystem]::"
              "DeleteFile($env:DL_FILE, 'OnlyErrorDialogs', 'SendToRecycleBin')")
    subprocess.run(["powershell", "-NoProfile", "-Command", script],
                   env={**os.environ, "DL_FILE": path}, check=True, capture_output=True)


def run(job_id, url, extra, browser=None):
    job = jobs[job_id]

    def hook(d):
        if job.get("cancel"):
            raise yt_dlp.utils.DownloadCancelled("Stopped")
        if d["status"] != "downloading":
            return
        partials.setdefault(job_id, set()).update(x for x in (d.get("tmpfilename"), d.get("filename")) if x)
        f = d.get("info_dict", {})
        total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
        done = d.get("downloaded_bytes", 0)
        # separate video+audio downloads arrive one after another; label which one is running
        stage = "download" if job["parts"] == 1 else ("video" if f.get("vcodec", "none") != "none" else "audio")
        job.update(stage=stage, progress=round(100 * done / total, 1) if total else 0,
                   downloaded=done, total=total, speed=d.get("speed") or 0, eta=d.get("eta"))

    def post_hook(d):
        if d["status"] == "started" and d["postprocessor"] in ("Merger", "ExtractAudio"):
            stage = "merging" if d["postprocessor"] == "Merger" else "converting"
            job.update(stage=stage, progress=100, speed=0, eta=None)

    opts = {**base_opts(browser), **extra, "outtmpl": str(DOWNLOADS / "%(title)s.%(ext)s"),
            "progress_hooks": [hook], "postprocessor_hooks": [post_hook]}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            # look up first so the card shows title/thumbnail before bytes start flowing
            info = ydl.extract_info(url, download=False)
            job.update(title=info.get("title", url), thumbnail=info.get("thumbnail"),
                       uploader=info.get("uploader"), duration=info.get("duration"),
                       height=info.get("height"), parts=len(info.get("requested_formats") or [1]),
                       stage="starting")
            if job.get("cancel"):
                raise yt_dlp.utils.DownloadCancelled("Stopped")
            info = ydl.process_ie_result(info, download=True)
        dl = (info.get("requested_downloads") or [{}])[0]
        file = dl.get("filepath") or info.get("filepath")  # after audio conversion this is the .mp3 etc.
        size = os.path.getsize(file) if file and os.path.exists(file) else job.get("total", 0)
        partials.pop(job_id, None)
        job.update(status="done", stage="done", progress=100, file=file, total=size, speed=0, eta=None)
    except Exception as e:
        # yt-dlp sometimes wraps the cancel in its own error, so trust the flag
        if job.get("cancel") or isinstance(e, yt_dlp.utils.DownloadCancelled):
            job.update(status="stopped", stage="stopped", speed=0, eta=None)
        else:
            job.update(status="error", stage="error", error=friendly(e, browser))
    # clean up outside the except block, once the error (and the open file it holds) is released
    if job["status"] in ("stopped", "error"):
        remove_partials(job_id)


class Handler(BaseHTTPRequestHandler):
    def origin_ok(self):
        # no Origin header = not a browser page (e.g. curl); otherwise it must be one we trust
        origin = self.headers.get("Origin")
        # in the cloud the page comes from the server itself (and the password guards the rest)
        same = CLOUD and origin and origin.split("://", 1)[-1] == self.headers.get("Host")
        return origin is None or origin in ALLOWED_ORIGINS or bool(same)

    def authed(self):
        return not CLOUD or hmac.compare_digest(self.headers.get("X-Password", "").encode(), PASSWORD.encode())

    def cors(self):
        origin = self.headers.get("Origin")
        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")

    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.cors()
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")  # always serve the latest page
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        # browser permission check before the github.io page may POST JSON or reach this PC
        if not self.origin_ok():
            return self.send(403, {"error": "origin not allowed"})
        self.send_response(204)
        self.cors()
        self.send_header("Access-Control-Allow-Methods", "GET, POST")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Password")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Access-Control-Max-Age", "600")
        self.end_headers()

    def do_GET(self):
        if self.path == "/":
            return self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        if self.path == "/config":
            return self.send(200, {"cloud": CLOUD})
        if self.path == "/jobs":
            return self.send(200, jobs) if self.authed() else self.send(401, {"error": "Wrong password"})
        if self.path.startswith("/file/"):  # the job's random token is the key, so a plain link works
            token = self.path[6:]
            job = next((j for j in jobs.values() if token and j.get("token") == token), {})
            file = job.get("file")
            if not file or not os.path.exists(file):
                return self.send(404, {"error": "The file is gone from the server"})
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(os.path.getsize(file)))
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(os.path.basename(file)))
            self.end_headers()
            with open(file, "rb") as f:
                shutil.copyfileobj(f, self.wfile)
            return
        self.send(404, {"error": "not found"})

    def do_POST(self):
        # other sites can't send this content type cross-origin without a CORS preflight we never allow
        if self.headers.get("Content-Type") != "application/json":
            return self.send(415, {"error": "JSON only"})
        if not self.origin_ok():
            return self.send(403, {"error": "origin not allowed"})
        if not self.authed():
            return self.send(401, {"error": "Wrong password"})
        n = int(self.headers.get("Content-Length", 0))
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
            assert isinstance(body, dict)
        except (ValueError, AssertionError):
            return self.send(400, {"error": "Bad request"})

        if self.path in ("/info", "/download"):
            url = str(body.get("url", "")).strip()
            if not url.startswith(("http://", "https://")):
                return self.send(400, {"error": "Paste a full http(s) link"})
            browser = str(body.get("cookies") or "")
            if browser and browser not in BROWSERS:
                return self.send(400, {"error": "Unknown browser"})
            if self.path == "/info":
                try:
                    return self.send(200, lookup(url, browser))
                except Exception as e:
                    return self.send(400, {"error": friendly(e, browser)})
            kind, ext, quality = body.get("kind", "video"), body.get("ext", "mp4"), str(body.get("quality", "best"))
            ok = (kind == "video" and ext in VIDEO_EXTS and (quality == "best" or quality.isdigit())) or \
                 (kind == "audio" and ext in AUDIO_EXTS and quality in AUDIO_KBPS)
            if not ok:
                return self.send(400, {"error": "Unknown format or quality"})
            extra, label = choice_opts(kind, ext, quality)
            if CLOUD:
                sweep()
            job_id = uuid.uuid4().hex[:8]
            jobs[job_id] = {"url": url, "status": "downloading", "stage": "fetching", "progress": 0,
                            "parts": 1, "kind": kind, "label": label,
                            "req": {"url": url, "kind": kind, "ext": ext, "quality": quality}}  # for Retry
            if CLOUD:
                jobs[job_id]["token"] = uuid.uuid4().hex
            threading.Thread(target=run, args=(job_id, url, extra, browser), daemon=True).start()
            return self.send(200, {"id": job_id})

        # actions work on files we downloaded ourselves, never a path the page supplies
        job_id = body.get("id")
        job = jobs.get(job_id)
        if self.path not in ("/reveal", "/stop", "/remove", "/delete"):
            return self.send(404, {"error": "not found"})
        if not job:
            return self.send(404, {"error": "Unknown download"})
        if self.path == "/stop":
            job["cancel"] = True
            return self.send(200, {"ok": True})
        if self.path == "/remove":
            if job["status"] == "downloading":
                return self.send(409, {"error": "Stop it first"})
            del jobs[job_id]
            return self.send(200, {"ok": True})
        file = job.get("file")
        if not file or not os.path.exists(file):
            return self.send(404, {"error": "The file was moved or deleted"})
        if self.path == "/reveal":
            if CLOUD:
                return self.send(400, {"error": "Not available on the server"})
            reveal(file)
        else:
            os.remove(file) if CLOUD else to_recycle_bin(file)
            del jobs[job_id]
        self.send(200, {"ok": True})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    try:
        # bound to this PC only, unless it's the cloud copy
        httpd = ThreadingHTTPServer(("0.0.0.0", int(os.environ["PORT"])) if CLOUD else ("127.0.0.1", 8130), Handler)
    except OSError:  # port taken: it's most likely already running
        print("The downloader is already running.")
        if FROZEN:
            webbrowser.open(APP_URL)
        raise SystemExit
    if CLOUD:
        print(f"Downloader (cloud) on port {os.environ['PORT']}; cookies: {'yes' if COOKIES else 'none'}", flush=True)
        httpd.serve_forever()
    print(f"Downloader is running. Saving to {DOWNLOADS}")
    print(f"Use it at {APP_URL} or http://127.0.0.1:8130")
    print("Keep this window open while you download. Close it to stop.")
    if FROZEN:
        webbrowser.open(APP_URL)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
