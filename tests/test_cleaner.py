"""Metadata cleaner: tags, XMP and a C2PA-style box are gone, the media is untouched."""
import os
import struct
import subprocess
import tempfile
import unittest

import _bootstrap  # noqa: F401
from kdownloader import cleaner, system

FFMPEG = system.find_ffmpeg()


@unittest.skipUnless(FFMPEG, "FFmpeg not available")
class CleanVideoTests(unittest.TestCase):
    def test_video_markers_removed_and_stream_copied(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = os.path.join(tmp, "raw.mp4")
            subprocess.run([FFMPEG, "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25:duration=1",
                            "-f", "lavfi", "-i", "sine=duration=1", "-c:v", "libx264", "-c:a", "aac",
                            "-metadata", "comment=trainedAlgorithmicMedia", "-metadata", "title=Made with AI",
                            raw], check=True)
            tagged = os.path.join(tmp, "Tagged.mp4")
            payload = b"jumb c2pa contentauth <x:xmpmeta> trainedAlgorithmicMedia"
            with open(raw, "rb") as a, open(tagged, "wb") as b:
                b.write(a.read())
                b.write(struct.pack(">I", 8 + 16 + len(payload)) + b"uuid" + b"\x00" * 16 + payload)
            self.assertTrue(cleaner.find_markers(tagged))
            out = cleaner.clean(FFMPEG, tagged)
            self.assertTrue(out.endswith("Tagged (clean).mp4"))
            self.assertTrue(os.path.exists(tagged))            # original kept
            self.assertEqual(cleaner.find_markers(out), [])
            info = subprocess.run([FFMPEG, "-hide_banner", "-i", out], capture_output=True, text=True).stderr
            self.assertIn("h264", info)
            self.assertNotIn("Made with AI", info)
            self.assertEqual(os.path.basename(cleaner.clean(FFMPEG, tagged)), "Tagged (clean) 2.mp4")

    def test_queue_item_with_clean_source(self):
        from kdownloader.engine import DownloadItem, DownloadManager, Status
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "a.mp4")
            subprocess.run([FFMPEG, "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=25:duration=1",
                            "-c:v", "libx264", "-metadata", "comment=trainedAlgorithmicMedia", src], check=True)
            done = []
            manager = DownloadManager(lambda k, p: done.append(p) if k == "finished" else None,
                                      ffmpeg_path=FFMPEG, min_free_bytes=1)
            manager.enqueue([DownloadItem(video_id="", title="a", url=src, preset_id="best_video",
                                          dest_dir=tmp, source="clean")])
            self.assertTrue(manager.wait_idle(60))
            self.assertEqual(done[0].status, Status.COMPLETED, done[0].error)
            self.assertEqual(cleaner.find_markers(done[0].filepath), [])
            manager.shutdown()

    def test_unsupported_type(self):
        with self.assertRaises(cleaner.CleanError):
            cleaner.clean(FFMPEG, "notes.txt")


class CleanImageTests(unittest.TestCase):
    def test_jpeg_exif_removed(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "p.jpg")
            exif = Image.Exif()
            exif[0x0131] = "AI Generator"
            Image.new("RGB", (64, 64), "red").save(path, exif=exif, comment=b"trainedAlgorithmicMedia")
            self.assertIn("trainedAlgorithmicMedia", cleaner.find_markers(path))
            out = cleaner.clean(FFMPEG or "", path)
            self.assertEqual(cleaner.find_markers(out), [])
            with Image.open(out) as im:
                self.assertEqual(im.size, (64, 64))
                self.assertFalse(im.getexif())


if __name__ == "__main__":
    unittest.main()
