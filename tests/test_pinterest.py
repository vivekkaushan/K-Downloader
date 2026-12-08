import unittest

import _bootstrap  # noqa: F401

from kdownloader import urls
from kdownloader.engine import fetch_post
from test_instagram import FakeYDL, thumbs


class PinterestTests(unittest.TestCase):
    def test_links(self):
        for good in ("https://www.pinterest.com/pin/664281013778109217/", "pin.it/abc123",
                     "https://co.pinterest.com/pin/1/", "https://www.pinterest.co.uk/pin/a-title--1/"):
            check = urls.check_video_url(good)
            self.assertTrue(check.ok and urls.is_pinterest(check.url), good)
        board = "https://www.pinterest.com/someone/board/"
        self.assertFalse(urls.check_video_url(board).ok)
        self.assertFalse(urls.check_playlist_url(board).ok)
        for other in ("https://pinterest.evil.example/pin/1/", "https://notpinterest.com/pin/1/"):
            self.assertFalse(urls.is_pinterest(other), other)

    def test_untitled_photo_and_opaque_link(self):
        FakeYDL.info = {"id": "3", "title": "Pinterest video #3", "uploader": "Flickr", "thumbnails": thumbs("p")}
        self.assertEqual(fetch_post("https://www.pinterest.com/pin/3/", FakeYDL).title, "Photo by Flickr")
        self.assertFalse(urls.check_video_url("https://www.pinterest.com/pin/e1_AfqPS/").ok)

    def test_photo_pin_keeps_its_title(self):
        FakeYDL.info = {"id": "1", "title": "Blue nails", "thumbnails": thumbs("p"), "formats": []}
        post = fetch_post("https://www.pinterest.com/pin/1/", FakeYDL)
        self.assertEqual((post.title, post.entries[0].media), ("Blue nails", "photo"))

    def test_untitled_video_pin(self):
        FakeYDL.info = {"id": "2", "title": "", "thumbnails": thumbs("v"), "formats": [{"url": "x"}]}
        post = fetch_post("https://www.pinterest.com/pin/2/", FakeYDL)
        self.assertEqual((post.title, post.entries[0].media), ("Video by Pinterest", "video"))


if __name__ == "__main__":
    unittest.main()
