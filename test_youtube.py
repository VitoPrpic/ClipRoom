"""PyTubeFix integration checks with in-memory metadata and no external network."""
from contextlib import chdir
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from pytubefix import Stream, YouTube, exceptions

import media
import youtube_fetch as worker


URL = "https://youtu.be/SAMPLE01abc"


class YouTubeTests(unittest.TestCase):
    def setUp(self):
        self.info = {
            "videoDetails": {"videoId": "SAMPLE01abc", "lengthSeconds": "60", "isPrivate": False},
            "playabilityStatus": {"status": "OK"},
            "microformat": {"playerMicroformatRenderer": {"isUnlisted": False}},
        }
        self.clip = Mock(video_id="SAMPLE01abc", vid_info=self.info)
        self.enterContext(patch.object(worker, "YouTube", return_value=self.clip))
        self.video = self.track(136, "video", "avc1.4d401f", 720)
        self.audio = self.track(140, "audio", "mp4a.40.2")
        self.combined = self.track(18, "video", "avc1.42001E, mp4a.40.2", 360)
        self.clip.streams = [self.combined, self.video, self.audio]

    def track(self, itag, kind, codecs, height=None):
        data = {"url": "https://example.invalid/track", "itag": itag,
                "mimeType": f'{kind}/mp4; codecs="{codecs}"', "height": height,
                "is_otf": False, "bitrate": 128000, "contentLength": "4",
                "approxDurationMs": "60000", "lastModified": "0"}
        return Stream(data, YouTube(URL).stream_monostate, None, None)

    def test_quality_and_track_selection(self):
        streams = self.clip.streams
        self.assertEqual(worker.select_tracks(streams, "mp4", "720"), [self.video, self.audio])
        self.assertEqual(worker.select_tracks(streams, "mp4", "360"), [self.combined])
        self.assertEqual(worker.select_tracks(streams, "mp3", "192"), [self.audio])
        self.assertEqual(worker.select_tracks([self.combined], "mp3", "128"), [self.combined])
        with self.assertRaises(media.Problem):
            worker.select_tracks([self.video], "mp4", "720")

    def test_non_public_live_and_invalid_durations(self):
        for key, value in [("isPrivate", True), ("isLive", True), ("isUpcoming", True),
                           ("lengthSeconds", "601"), ("lengthSeconds", "0"), ("lengthSeconds", None)]:
            with self.subTest(key=key, value=value), patch.dict(self.info["videoDetails"], {key: value}):
                with self.assertRaises(media.Problem):
                    worker.check_clip(self.clip)
        self.info["microformat"]["playerMicroformatRenderer"]["isUnlisted"] = True
        with self.assertRaises(media.Problem):
            worker.check_clip(self.clip)

    def test_missing_visibility_needs_matching_public_page(self):
        self.clip.watch_html = "var ytInitialPlayerResponse = " + json.dumps(self.info) + ";"
        self.info.pop("microformat")
        worker.check_clip(self.clip)
        self.clip.watch_html = self.clip.watch_html.replace("SAMPLE01abc", "SAMPLE02abc")
        with self.assertRaises(media.Problem):
            worker.check_clip(self.clip)

    def test_verification_stops_before_transfer(self):
        self.clip.check_availability.side_effect = exceptions.BotDetection(self.clip.video_id)
        with patch.object(Stream, "download") as download:
            self.assertEqual(worker.fetch(URL, "mp4", "720"), {"error": worker.VERIFICATION})
            download.assert_not_called()

    def test_combined_size_checked_before_transfer(self):
        with patch.object(worker, "MAX_BYTES", 7), patch.object(Stream, "download") as download:
            self.assertEqual(worker.fetch(URL, "mp4", "720"), {"error": worker.TOO_LARGE})
            download.assert_not_called()

    def test_real_stream_writes_and_progress_limit(self):
        def create_clip(url, on_progress_callback, **options):
            for stream in self.clip.streams:
                stream._monostate.on_progress = on_progress_callback
            return self.clip

        worker.YouTube.side_effect = create_clip
        with TemporaryDirectory() as folder, chdir(folder), patch("pytubefix.request.stream") as chunks:
            chunks.side_effect = [[b"data"], [b"test"], [b"data"], [b"extra"], [b"x"]]
            self.assertEqual(worker.download(URL, "mp4", "720"), 2)
            self.assertEqual(Path("source0.bin").read_bytes(), b"data")
            self.assertEqual(Path("source1.bin").read_bytes(), b"test")
            with patch.object(worker, "MAX_BYTES", 8):
                self.assertEqual(worker.fetch(URL, "mp4", "720"), {"error": worker.TOO_LARGE})
            with self.assertRaisesRegex(media.Problem, "incomplete"):
                worker.download(URL, "mp3", "128")

    def test_worker_deadline_and_errors(self):
        with patch.object(media, "run", return_value=b'{"tracks": 2}') as run:
            files = media.fetch_youtube(URL + "?t=1", Path("."), "mp4", "720")
            self.assertEqual(files, (Path("source0.bin"), Path("source1.bin")))
            args, _, timeout, _ = run.call_args.args
            self.assertEqual(args[2], media.youtube_url(URL))
            self.assertEqual(timeout, 150)
            run.return_value = json.dumps({"error": worker.VERIFICATION})
            with self.assertRaisesRegex(media.Problem, "verification"):
                media.fetch_youtube(URL, Path("."), "mp4", "720")
