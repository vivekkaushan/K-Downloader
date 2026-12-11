import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _bootstrap  # noqa: F401
import numpy as np
from kdownloader import formats, separate
from kdownloader.engine import DownloadItem, DownloadManager, Status


class PresetTests(unittest.TestCase):
    def test_split_presets_are_audio_and_need_ffmpeg(self):
        for preset_id, fmt in (("split_wav", "wav"), ("split_mp3", "mp3")):
            preset = formats.get_preset(preset_id)
            self.assertEqual((preset.kind, preset.split, preset.needs_ffmpeg), (formats.AUDIO, fmt, True))
        ids = [p.id for p in formats.presets_for(formats.AUDIO, False)]
        self.assertNotIn("split_wav", ids)
        self.assertIn("split_mp3", [p.id for p in formats.presets_for(formats.AUDIO, True)])

    def test_split_downloads_ask_for_the_plain_audio_stream(self):
        opts = formats.build_options(formats.get_preset("split_wav"), "ffmpeg")
        self.assertEqual(opts["format"], "ba/b")
        self.assertNotIn("postprocessors", opts)

    def test_file_names(self):
        vocals, music = separate.stem_files("/x", "Song [abc]", "wav")
        self.assertEqual((vocals.name, music.name), ("Song [abc] (vocals).wav", "Song [abc] (music).wav"))
        self.assertEqual(separate.stem_files("/x", "S", "mp3")[0].suffix, ".mp3")


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class ModelDownloadTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        patcher = mock.patch.dict(os.environ, {"KDOWNLOADER_HOME": self.home.name})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_wrong_checksum_is_refused_and_removed(self):
        data = b"not the real model"
        with mock.patch.object(separate, "MODEL_BYTES", len(data)), \
                mock.patch.object(separate.urllib.request, "urlopen", return_value=FakeResponse(data)):
            with self.assertRaises(separate.SeparateError):
                separate.ensure_model(lambda f, m: None)
        self.assertEqual(list(Path(self.home.name).rglob("htdemucs*")), [])

    def test_good_download_is_kept_and_reused(self):
        import hashlib
        data = b"pretend model"
        with mock.patch.object(separate, "MODEL_BYTES", len(data)), \
                mock.patch.object(separate, "MODEL_SHA256", hashlib.sha256(data).hexdigest()), \
                mock.patch.object(separate.urllib.request, "urlopen", return_value=FakeResponse(data)) as opened:
            path = separate.ensure_model(lambda f, m: None)
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(separate.ensure_model(lambda f, m: None), path)
            self.assertEqual(opened.call_count, 1)

    def test_cancel_stops_the_download(self):
        with mock.patch.object(separate.urllib.request, "urlopen", return_value=FakeResponse(b"x" * 10)):
            with self.assertRaises(separate.SeparateCancelled):
                separate.ensure_model(lambda f, m: None, cancelled=lambda: True)


class FakeSession:
    """Stands in for the model: vocals = half the input, each other stem = a tenth."""

    def __init__(self, *args, **kwargs):
        pass

    def run(self, names, feeds):
        mix = feeds["mix"][0]
        stems = np.stack([mix * 0.1, mix * 0.1, mix * 0.1, mix * 0.5])
        return [stems[np.newaxis]]


class SplitAudioTests(unittest.TestCase):
    def test_overlapping_windows_blend_to_the_right_level(self):
        rng = np.random.default_rng(1)
        mix = rng.uniform(-0.5, 0.5, (2, int(separate.SEGMENT * 2.6))).astype(np.float32)
        seen = []
        with mock.patch("onnxruntime.InferenceSession", FakeSession):
            vocals, music = separate.split_audio(mix, Path("unused.onnx"), lambda f, m: seen.append(f))
        self.assertEqual(vocals.shape, mix.shape)
        np.testing.assert_allclose(vocals, mix * 0.5, atol=1e-5)
        np.testing.assert_allclose(music, mix * 0.3, atol=1e-5)
        self.assertEqual(seen[-1], 1.0)

    def test_cancel_between_windows(self):
        mix = np.zeros((2, separate.SEGMENT * 2), dtype=np.float32)
        with mock.patch("onnxruntime.InferenceSession", FakeSession):
            with self.assertRaises(separate.SeparateCancelled):
                separate.split_audio(mix, Path("unused.onnx"), lambda f, m: None, cancelled=lambda: True)

    def test_needs_ffmpeg(self):
        with self.assertRaises(separate.SeparateError):
            separate.split_file(None, "a.mp3", ".", "a", "wav", lambda f, m: None)


class QueueTests(unittest.TestCase):
    def run_item(self, item, fake):
        events = []
        manager = DownloadManager(lambda kind, payload: events.append((kind, payload)), ffmpeg_path="ffmpeg",
                                  min_free_bytes=0)
        with mock.patch.object(separate, "split_file", fake):
            manager.enqueue([item])
            self.assertTrue(manager.wait_idle(10))
        return manager.snapshot()[0]

    def test_picked_file_is_split_next_to_it(self):
        with tempfile.TemporaryDirectory() as folder:
            song = os.path.join(folder, "my song.mp3")
            Path(song).write_bytes(b"x")
            calls = []

            def fake(ffmpeg, source, dest, base, fmt, progress, cancelled, model=None):
                calls.append((source, dest, base, fmt))
                path = os.path.join(dest, base + " (vocals).wav")
                Path(path).write_bytes(b"v")
                return path, os.path.join(dest, base + " (music).wav")

            item = DownloadItem(video_id="", title="my song.mp3", url=song, preset_id="split_wav", dest_dir=folder,
                                source="split")
            done = self.run_item(item, fake)
            self.assertEqual(done.status, Status.COMPLETED)
            self.assertEqual(calls, [(song, folder, "my song", "wav")])
            self.assertTrue(done.filepath.endswith("my song (vocals).wav"))

    def test_error_message_reaches_the_user(self):
        def fake(*args, **kwargs):
            raise separate.SeparateError("Couldn't download the splitter. Check your internet connection.")

        with tempfile.TemporaryDirectory() as folder:
            item = DownloadItem(video_id="", title="a.mp3", url=os.path.join(folder, "a.mp3"),
                                preset_id="split_mp3", dest_dir=folder, source="split")
            done = self.run_item(item, fake)
        self.assertEqual(done.status, Status.FAILED)
        self.assertIn("Couldn't download the splitter", done.error)

    def test_existing_stems_are_not_made_again(self):
        with tempfile.TemporaryDirectory() as folder:
            item = DownloadItem(video_id="abc", title="Song", url="https://youtu.be/abc", preset_id="split_wav",
                                dest_dir=folder)
            for path in separate.stem_files(folder, "Song [abc]", "wav"):
                path.write_bytes(b"x")
            done = self.run_item(item, mock.Mock(side_effect=AssertionError("should not run")))
        self.assertEqual(done.status, Status.SKIPPED)


if __name__ == "__main__":
    unittest.main()
