"""One anonymous PyTubeFix job, run in a private temporary directory."""
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError

from pytubefix import YouTube, exceptions, extract

from media import MAX_BYTES, Problem, youtube_url

PUBLIC_ONLY = "Use a public, non-live YouTube video up to 10 minutes long."
TOO_LARGE = "The selected tracks exceed 100 MiB. Choose a smaller clip or lower quality."
VERIFICATION = "YouTube requires sign-in or verification for this request. No clip was downloaded."


def check_clip(clip):
    clip.check_availability()
    info = clip.vid_info
    details = info.get("videoDetails", {})
    seconds = str(details.get("lengthSeconds", ""))
    if (info.get("playabilityStatus", {}).get("status") != "OK"
            or details.get("videoId") != clip.video_id
            or any(details.get(key) for key in ("isPrivate", "isLive", "isLiveContent", "isUpcoming"))
            or not seconds.isdecimal() or not 0 < int(seconds) <= 600):
        raise Problem(PUBLIC_ONLY)

    # Some player responses omit visibility. Confirm it for the same video on the watch page.
    visibility = info.get("microformat", {}).get("playerMicroformatRenderer", {})
    if "isUnlisted" not in visibility:
        page = extract.initial_player_response(clip.watch_html)
        if page.get("videoDetails", {}).get("videoId") != clip.video_id:
            raise Problem(PUBLIC_ONLY)
        visibility = page.get("microformat", {}).get("playerMicroformatRenderer", {})
    if visibility.get("isUnlisted") is not False:
        raise Problem(PUBLIC_ONLY)


def select_tracks(streams, fmt, quality):
    streams = [s for s in streams if not s.is_live and s.subtype in {"mp4", "webm"}]
    audio = [s for s in streams if s.type == "audio"]
    combined = [s for s in streams if s.is_progressive]
    if fmt == "mp3":
        if audio:
            return [max(audio, key=lambda s: (s.is_default_audio_track, s.bitrate or 0))]
        if combined:
            return [min(combined, key=lambda s: s.bitrate or float("inf"))]
        raise Problem("No audio track is available for this clip.")

    videos = [s for s in streams if s.includes_video_track and s.height
              and (s.includes_audio_track or audio)]
    if not videos:
        raise Problem("No compatible video and audio tracks are available.")
    # Prefer the highest resolution within the requested cap. FFmpeg can downscale if needed.
    limit = int(quality)
    video = max(videos, key=lambda s: (s.height <= limit, -abs(s.height - limit),
                                        s.is_progressive, (s.video_codec or "").startswith("avc1")))
    if video.includes_audio_track:
        return [video]
    sound = max(audio, key=lambda s: (s.is_default_audio_track, s.subtype == "mp4", s.bitrate or 0))
    return [video, sound]


def download(url, fmt, quality):
    transferred = 0

    def progress(stream, chunk, remaining):
        nonlocal transferred
        transferred += len(chunk)
        if transferred > MAX_BYTES:
            raise Problem(TOO_LARGE)

    clip = YouTube(youtube_url(url), on_progress_callback=progress, allow_oauth_cache=False)
    check_clip(clip)
    tracks = select_tracks(clip.streams, fmt, quality)
    if sum(track.filesize for track in tracks) > MAX_BYTES:
        raise Problem(TOO_LARGE)

    total = 0
    for index, track in enumerate(tracks):
        path = Path(f"source{index}.bin")
        track.download(output_path=".", filename=path.name, skip_existing=False,
                       timeout=12, max_retries=1)
        size = path.stat().st_size if path.is_file() else 0
        total += size
        if total > MAX_BYTES:
            raise Problem(TOO_LARGE)
        if not size or (not track.is_sabr and track.filesize and size != track.filesize):
            raise Problem("The YouTube transfer was incomplete.")
    return len(tracks)


def fetch(url, fmt, quality):
    try:
        return {"tracks": download(url, fmt, quality)}
    except Problem as error:
        return {"error": str(error)}
    except (exceptions.BotDetection, exceptions.LoginRequired):
        return {"error": VERIFICATION}
    except exceptions.VideoUnavailable:
        return {"error": PUBLIC_ONLY}
    except HTTPError as error:
        return {"error": f"YouTube refused the request (HTTP {error.code})."}
    except (TimeoutError, URLError):
        return {"error": "Could not connect to YouTube. Try again later."}
    except Exception as error:
        # Never log signed stream URLs or return upstream error text to the browser.
        print("PyTubeFix error:", type(error).__name__, file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    # Reserve stdout for the small JSON response to media.fetch_youtube.
    with redirect_stdout(sys.stderr):
        result = fetch(*sys.argv[1:])
    print(json.dumps(result))
