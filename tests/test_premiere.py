"""Premiere compatibility: probe parsing and a real AV1/VP9 -> H.264 conversion."""
import os
import subprocess
import tempfile
import unittest

import _bootstrap  # noqa: F401
from kdownloader import premiere, system
from kdownloader.engine import DownloadItem, DownloadManager, Status, clean_title

AV1 = """  Duration: 00:00:20.48, start: 0.000000, bitrate: 190 kb/s
  Stream #0:0[0x1](und): Video: av1 (libdav1d) (Main) (av01 / 0x31307661), yuv420p(tv, bt709), 1280x720 [SAR 1:1], 55 kb/s, 30 fps, 30 tbr
  Stream #0:1[0x2](eng): Audio: aac (LC) (mp4a / 0x6134706D), 44100 Hz, stereo, fltp, 127 kb/s
"""
FFMPEG = system.find_ffmpeg()


class ProbeTests(unittest.TestCase):
    def test_facebook_view_counts_are_removed_from_titles(self):
        self.assertEqual(clean_title("34K views · 109 reactions | its peak"), "its peak")
        self.assertEqual(clean_title("10 tips | for editors"), "10 tips | for editors")

    def test_av1_is_rejected_and_h264_accepted(self):
        info = premiere.parse_probe(AV1)
        self.assertEqual((info.vcodec, info.acodec, info.width, info.height, info.fps),
                         ("av1", "aac", 1280, 720, 30.0))
        self.assertFalse(premiere.is_compatible(info, "a.mp4"))
        self.assertTrue(premiere.is_compatible(info._replace(vcodec="h264"), "a.mp4"))
        self.assertFalse(premiere.is_compatible(info._replace(vcodec="h264"), "a.mkv"))
        self.assertFalse(premiere.is_compatible(info._replace(vcodec="h264", acodec="opus"), "a.mp4"))
        self.assertIsNone(premiere.parse_probe("nothing here"))


@unittest.skipUnless(FFMPEG, "FFmpeg not available")
class ConvertTests(unittest.TestCase):
    def test_picked_file_gets_a_premiere_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "clip [abc].webm")
            made = subprocess.run([FFMPEG, "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=d=1:s=320x240:r=25",
                                   "-f", "lavfi", "-i", "sine=d=1", "-c:v", "libvpx-vp9", "-c:a", "libopus", src])
            if made.returncode:
                self.skipTest("this FFmpeg build can't make VP9 test clips")
            done = []
            manager = DownloadManager(lambda k, p: done.append(p) if k == "finished" else None,
                                      ffmpeg_path=FFMPEG, min_free_bytes=1)
            manager.enqueue([DownloadItem(video_id="", title="clip", url=src, preset_id="best_video",
                                          dest_dir=tmp, source="convert")])
            self.assertTrue(manager.wait_idle(60))
            self.assertEqual(done[0].status, Status.COMPLETED, done[0].error)
            self.assertTrue(os.path.exists(src), "the original must be kept")
            info = premiere.probe(FFMPEG, done[0].filepath)
            self.assertEqual((info.vcodec, info.acodec), ("h264", "aac"))
            self.assertTrue(premiere.is_compatible(info, done[0].filepath))


if __name__ == "__main__":
    unittest.main()
