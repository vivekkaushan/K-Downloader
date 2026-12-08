import os
import tempfile
import unittest

import _bootstrap  # noqa: F401

from kdownloader import formats, system, urls
from kdownloader.engine import DownloadManager, _as_picture, fetch_post, new_item
from kdownloader.errors import classify_error


class FakeYDL:
    info = None

    def __init__(self, opts):
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, url, download=False):
        return FakeYDL.info


def thumbs(name):
    return [{"url": f"https://example.com/{name}-small.jpg"}, {"url": f"https://example.com/{name}.jpg"}]


class InstagramTests(unittest.TestCase):
    def test_links(self):
        for good in ("https://www.instagram.com/p/abc/", "instagram.com/reel/abc",
                     "https://www.instagram.com/someone/reel/abc/"):
            self.assertTrue(urls.check_video_url(good).ok, good)
        for bad in ("https://www.instagram.com/someone/", "https://www.instagram.com/stories/a/1/"):
            self.assertFalse(urls.check_video_url(bad).ok, bad)
            self.assertFalse(urls.check_playlist_url(bad).ok, bad)

    def test_mixed_post(self):
        FakeYDL.info = {"channel": "kaushan", "webpage_url": "https://www.instagram.com/p/abc/", "entries": [
            {"id": "a", "formats": [], "thumbnails": thumbs("a")},
            {"id": "b", "formats": [{"url": "x"}], "thumbnails": thumbs("b"), "duration": 4}]}
        post = fetch_post("https://www.instagram.com/p/abc/", FakeYDL)
        self.assertEqual([(e.media, e.index) for e in post.entries], [("photo", 1), ("video", 2)])
        self.assertEqual(post.entries[0].thumbnail_url, "https://example.com/a.jpg")
        item = new_item(post.entries[1], "mp4_1080", "/tmp", "playlist")
        self.assertEqual(DownloadManager._pick_options(item), {"noplaylist": False, "playlist_items": "2"})

    def test_single_photo(self):
        FakeYDL.info = {"id": "egg", "channel": "egg", "thumbnails": thumbs("egg")}
        post = fetch_post("https://www.instagram.com/p/egg/", FakeYDL)
        self.assertEqual((post.title, post.entries[0].media, post.entries[0].index), ("Photo by egg", "photo", 0))

    def test_login_wall_message(self):
        self.assertEqual(classify_error("Instagram sent an empty media response").code, "instagram")


class PictureTests(unittest.TestCase):
    def test_webp_becomes_jpg(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as folder:
            source = os.path.join(folder, "T [id1] thumbnail.webp")
            Image.new("RGB", (8, 8), "red").save(source, "WEBP")
            result = _as_picture(source)
            self.assertTrue(result.endswith(".jpg") and os.path.isfile(result))
            self.assertFalse(os.path.exists(source))
            self.assertEqual(system.find_image(folder, "id1", thumbnail=True), result)
            self.assertIsNone(system.find_image(folder, "id1", thumbnail=False))

    def test_presets(self):
        self.assertTrue(formats.is_valid_preset("thumbnail"))
        self.assertTrue(formats.is_valid_preset("photo", formats.IMAGE))


if __name__ == "__main__":
    unittest.main()
