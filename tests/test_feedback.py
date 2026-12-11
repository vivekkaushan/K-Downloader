import unittest
from urllib.parse import parse_qs, urlsplit

from kdownloader import webui
from kdownloader.constants import APP_NAME, FEEDBACK_EMAIL


class FeedbackTests(unittest.TestCase):
    def test_mailto_has_address_rating_and_text(self):
        url = urlsplit(webui.feedback_mailto(4, "Great & simple\nthanks"))
        self.assertEqual(url.scheme, "mailto")
        self.assertEqual(url.path, FEEDBACK_EMAIL)
        q = parse_qs(url.query)
        self.assertIn(APP_NAME, q["subject"][0])
        self.assertIn("Rating: 4/5", q["body"][0])
        self.assertIn("Great & simple\nthanks", q["body"][0])

    def test_bad_rating_and_long_text_are_safe(self):
        body = parse_qs(urlsplit(webui.feedback_mailto("x", "a" * 5000)).query)["body"][0]
        self.assertIn("Rating: 0/5", body)
        self.assertLess(len(body), 1700)
        self.assertIn("Rating: 5/5", parse_qs(urlsplit(webui.feedback_mailto(99, "")).query)["body"][0])

    def test_app_name(self):
        self.assertEqual(APP_NAME, "EdyBuddy")


if __name__ == "__main__":
    unittest.main()
