"""Media pipeline. No HTTP code here, so you can test each stage separately."""
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import urlsplit, parse_qs

SAMPLE = Path(__file__).parent.resolve() / "sample"
MAX_BYTES = 100 * 1024 * 1024
PRESETS = {"mp4": {"360", "720"}, "mp3": {"128", "192"}}
# Only local media containers, no network playlists or external protocols.
INPUT_RULES = ["-protocol_whitelist", "file", "-format_whitelist", "mov,matroska,webm,mp3"]


class Problem(Exception):
    """A message that can be shown to a student using the web page."""


def status():
    return {"ffmpeg": bool(shutil.which("ffmpeg") and shutil.which("ffprobe")),
            "downloader": importlib.util.find_spec("yt_dlp") is not None,
            "deno": bool(shutil.which("deno"))}


def youtube_url(text):
    """Rebuild a watch URL using only a validated video ID. Discard tracking and playlists."""
    try:
        link = urlsplit(text.strip())
    except ValueError:
        raise Problem("Invalid URL.")
    vid = ""
    if link.scheme == "https" and link.netloc.lower() in {"youtu.be", "www.youtu.be"}:
        vid = link.path.removeprefix("/")
    elif link.scheme == "https" and link.netloc.lower() in {
            "www.youtube.com", "youtube.com", "m.youtube.com", "music.youtube.com"}:
        if link.path == "/watch":
            vid = parse_qs(link.query).get("v", [""])[0]
        elif link.path.startswith(("/shorts/", "/embed/")):
            vid = link.path.split("/", 2)[2].removesuffix("/")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{11}", vid):
        raise Problem("Use an HTTPS YouTube watch, Shorts or youtu.be link for one video.")
    return "https://www.youtube.com/watch?v=" + vid


def run(args, folder, timeout, message):
    # A list of arguments keeps user input out of the system shell.
    try:
        result = subprocess.run(args, cwd=folder, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=timeout, check=True)
        return result.stdout
    except subprocess.TimeoutExpired:
        raise Problem("Time limit reached. Try a shorter clip.")
    except subprocess.CalledProcessError as error:
        print(error.stderr.decode("utf-8", "replace")[-1200:], file=sys.stderr)
        raise Problem(message)
    except FileNotFoundError:
        raise Problem("Missing dependency. Check the setup instructions in README.md.")


def fetch_youtube(text, folder, fmt, quality):
    """Get one authorized public clip. yt-dlp handles format discovery and transfer."""
    url = youtube_url(text)
    if not status()["downloader"]:
        raise Problem("Install yt-dlp using requirements.txt.")
    if not status()["deno"]:
        raise Problem("Install Deno for YouTube support, then restart the app.")
    # Prefer audio-only input for MP3. Choose a nearby resolution for video.
    selection = ["-f", "ba/b"] if fmt == "mp3" else ["-f", "bv*+ba/b", "-S", "res:" + quality]
    args = [sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-playlist",
            "--no-cache-dir", "--no-progress", "--no-colors", "--quiet",
            "--socket-timeout", "12", "--retries", "1", "--fragment-retries", "1",
            "--match-filters", "duration > 0 & duration <= 600 & !is_live & availability = public",
            "--max-filesize", str(MAX_BYTES), "--merge-output-format", "mkv",
            "-o", "source.%(ext)s", *selection, "--", url]
    run(args, folder, 150, "Could not retrieve this clip. Check access and the server terminal.")
    files = [p for p in folder.glob("source.*") if p.suffix in {".mp4", ".mkv", ".webm", ".m4a", ".mp3", ".mov"}]
    if len(files) != 1 or files[0].stat().st_size > MAX_BYTES:
        raise Problem("Use a public, non-live clip up to 10 minutes and 100 MiB.")
    return files[0]


def probe(path):
    data = run(["ffprobe", "-v", "error", *INPUT_RULES,
                "-show_entries", "format=duration:stream=codec_type,codec_name,height,pix_fmt",
                "-of", "json", str(path)], path.parent, 15, "Unsupported or damaged media file.")
    info = json.loads(data)
    seconds = float(info.get("format", {}).get("duration", 0))
    if not 0 < seconds <= 600:
        raise Problem("Use a clip of at most 10 minutes with a known duration.")
    return info["streams"]


def convert(folder, fmt, quality, source=None):
    """The sample starts as two tracks. Uploads and fetched videos start as one file."""
    if quality not in PRESETS.get(fmt, ()):
        raise Problem("Unknown format or quality.")
    if not status()["ffmpeg"]:
        raise Problem("Install FFmpeg and ffprobe, then reopen the terminal and restart the app.")
    inputs = [source] if source else [SAMPLE / "video.mp4", SAMPLE / "audio.m4a"]
    command = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
    tracks = []
    for path in inputs:
        tracks.extend(probe(path))
        command += [*INPUT_RULES, "-i", str(path)]
    video = next((s for s in tracks if s["codec_type"] == "video"), None)
    audio = next((s for s in tracks if s["codec_type"] == "audio"), None)
    audio_map = "0:a:0" if source else "1:a:0"

    if fmt == "mp3":
        if not audio:
            raise Problem("There is no audio track to export.")
        command += ["-map", audio_map, "-vn", "-c:a", "libmp3lame", "-b:a", quality + "k", "-ac", "2"]
        action = "Encoded audio as MP3"
    else:
        if not video:
            raise Problem("Choose a video file for MP4 output.")
        command += ["-map", "0:V:0"]
        # Stream copy keeps the original quality. Re-encode only when necessary.
        copy_video = (video["codec_name"] == "h264" and video.get("pix_fmt") == "yuv420p"
                      and video.get("height", 0) <= int(quality))
        if copy_video:
            command += ["-c:v", "copy"]
        else:
            scale = f"scale=-2:trunc(min(ih\\,{quality})/2)*2"
            command += ["-vf", scale, "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-threads", "3", "-preset", "veryfast", "-crf", "22"]
        action = "Copied H.264 video" if copy_video else "Encoded H.264 video"
        if audio:
            command += ["-map", audio_map]
            if audio["codec_name"] == "aac":
                command += ["-c:a", "copy"]
                action += " + copied AAC audio"
            else:
                command += ["-c:a", "aac", "-b:a", "160k", "-ac", "2"]
                action += " + encoded AAC audio"
        command += ["-movflags", "+faststart"]
    output = folder / ("clip." + fmt)
    command += ["-map_metadata", "-1", "-map_chapters", "-1", "-t", "600", str(output)]
    run(command, folder, 240, "FFmpeg could not process this clip. Check the server terminal for details.")
    if output.stat().st_size > MAX_BYTES:
        raise Problem("Output exceeds 100 MiB. Choose a smaller clip or lower quality.")
    return output, action
