"""Run with python -m unittest -v. These tests never contact YouTube."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import media


class LinkTests(unittest.TestCase):
    def test_video_id(self):
        expected = "https://www.youtube.com/watch?v=SAMPLE01abc"
        for text in [expected + "&list=example", "https://youtu.be/SAMPLE01abc?t=2",
                     "https://m.youtube.com/shorts/SAMPLE01abc?si=example",
                     "https://www.youtube.com/embed/SAMPLE01abc"]:
            with self.subTest(text=text):
                self.assertEqual(media.youtube_url(text), expected)

    def test_invalid_input(self):
        for text in ["file:///tmp/clip", "https://youtu.be/abc",
                     "https://youtube.com.example.org/watch?v=SAMPLE01abc",
                     "https://youtube.com@other.example/watch?v=SAMPLE01abc",
                     "https://www.youtube.com/playlist?list=SAMPLE01abc"]:
            with self.subTest(text=text), self.assertRaises(media.Problem):
                media.youtube_url(text)


@unittest.skipUnless(media.status()["ffmpeg"], "FFmpeg and ffprobe required")
class MediaTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)

    def test_merge_two_tracks(self):
        output, action = media.convert(self.folder, "mp4", "720")
        streams = media.probe(output)
        self.assertEqual([s["codec_name"] for s in streams], ["h264", "aac"])
        self.assertIn("Copied", action)
        self.assertEqual(streams[0]["height"], 720)

    def test_resize_local_clip(self):
        local = media.SAMPLE / "video.mp4"
        output, _ = media.convert(self.folder, "mp4", "360", local)
        self.assertEqual(media.probe(output)[0]["height"], 360)

    def test_mp3_only(self):
        output, _ = media.convert(self.folder, "mp3", "192")
        self.assertEqual([s["codec_name"] for s in media.probe(output)], ["mp3"])

    def test_silent_video(self):
        with self.assertRaisesRegex(media.Problem, "no audio"):
            media.convert(self.folder, "mp3", "128", media.SAMPLE / "video.mp4")

    def test_reject_bad_preset(self):
        with self.assertRaises(media.Problem):
            media.convert(self.folder, "mp4", "999")


if __name__ == "__main__":
    unittest.main()
