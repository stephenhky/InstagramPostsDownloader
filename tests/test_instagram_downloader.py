import unittest
import sys
import os

# Ensure src is in python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))

from media_downloader.platforms.instagram import InstagramDownloader, extract_owner_username
from media_downloader.core.spreadsheet import format_datetime_ny
from media_downloader.api.routes.spreadsheet import _build_post_item


class TestInstagramUrlExtraction(unittest.TestCase):
    def setUp(self):
        self.downloader = InstagramDownloader()

    def test_extract_post_id_reels(self):
        test_cases = [
            ("https://www.instagram.com/reels/C_abcdef123/", "C_abcdef123"),
            ("https://www.instagram.com/reels/C_abcdef123", "C_abcdef123"),
            ("https://instagram.com/reels/C_abcdef123/", "C_abcdef123"),
            ("http://www.instagram.com/reels/C_abcdef123/", "C_abcdef123"),
            ("https://www.instagram.com/reels/C_abcdef123?igsh=MTc4MmM1YmI2Ng==", "C_abcdef123"),
            ("https://www.instagram.com/reels/C_abcdef123#comments", "C_abcdef123"),
            ("https://www.instagram.com/username/reels/C_abcdef123/", "C_abcdef123"),
            ("https://www.instagram.com/user.name_123/reels/C_abcdef123", "C_abcdef123"),
            ("instagram.com/reels/C_abcdef123", "C_abcdef123"),
            ("reels/C_abcdef123", "C_abcdef123"),
            ("/reels/C_abcdef123/", "C_abcdef123"),
        ]
        for url, expected_id in test_cases:
            with self.subTest(url=url):
                self.assertEqual(self.downloader.extract_post_id(url), expected_id)

    def test_extract_post_id_reel_singular(self):
        test_cases = [
            ("https://www.instagram.com/reel/C_abcdef123/", "C_abcdef123"),
            ("https://www.instagram.com/reel/C_abcdef123", "C_abcdef123"),
            ("https://www.instagram.com/username/reel/C_abcdef123/", "C_abcdef123"),
            ("https://www.instagram.com/reel/C_abcdef123?igsh=xyz", "C_abcdef123"),
        ]
        for url, expected_id in test_cases:
            with self.subTest(url=url):
                self.assertEqual(self.downloader.extract_post_id(url), expected_id)

    def test_extract_post_id_post_and_tv(self):
        test_cases = [
            ("https://www.instagram.com/p/C_abcdef123/", "C_abcdef123"),
            ("https://www.instagram.com/p/C_abcdef123", "C_abcdef123"),
            ("https://www.instagram.com/username/p/C_abcdef123/", "C_abcdef123"),
            ("https://www.instagram.com/tv/C_abcdef123/", "C_abcdef123"),
            ("https://www.instagram.com/username/tv/C_abcdef123", "C_abcdef123"),
        ]
        for url, expected_id in test_cases:
            with self.subTest(url=url):
                self.assertEqual(self.downloader.extract_post_id(url), expected_id)

    def test_extract_post_id_invalid(self):
        invalid_urls = [
            "https://www.instagram.com/explore/",
            "https://www.instagram.com/",
            "https://google.com/test",
            "not a url",
        ]
        for url in invalid_urls:
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    self.downloader.extract_post_id(url, raise_error=True)
                self.assertEqual(self.downloader.extract_post_id(url, raise_error=False), "")

    def test_get_canonical_url_and_resolve_share_url(self):
        test_cases = [
            ("https://www.instagram.com/reel/DfkzEELTRYY", "https://www.instagram.com/p/DfkzEELTRYY/"),
            ("https://www.instagram.com/reel/DfkzEELTRYY/", "https://www.instagram.com/p/DfkzEELTRYY/"),
            ("https://www.instagram.com/reel/DfkzEELTRYY?igsh=MTc4MmM1YmI2Ng==", "https://www.instagram.com/p/DfkzEELTRYY/"),
            ("https://www.instagram.com/reels/DfkzEELTRYY/", "https://www.instagram.com/p/DfkzEELTRYY/"),
            ("https://www.instagram.com/momose_erena/reel/DfkzEELTRYY/", "https://www.instagram.com/p/DfkzEELTRYY/"),
            ("https://www.instagram.com/p/DfkzEELTRYY", "https://www.instagram.com/p/DfkzEELTRYY/"),
            ("https://www.instagram.com/p/DfkzEELTRYY/", "https://www.instagram.com/p/DfkzEELTRYY/"),
            ("https://www.instagram.com/tv/DfkzEELTRYY/", "https://www.instagram.com/p/DfkzEELTRYY/"),
        ]
        for url, expected_canonical in test_cases:
            with self.subTest(url=url):
                self.assertEqual(self.downloader.get_canonical_url(url), expected_canonical)
                self.assertEqual(self.downloader.resolve_share_url(url), expected_canonical)


class TestOwnerUsernameExtraction(unittest.TestCase):
    """Meta tag shapes observed on real Instagram post pages."""

    def test_og_url(self):
        meta = {"og:url": "https://www.instagram.com/alvinaaaaa.t/p/DdHLCXzkrzn/"}
        self.assertEqual(extract_owner_username(meta), "alvinaaaaa.t")

    def test_twitter_title(self):
        meta = {"twitter:title": "➳ Tiff 🐾 (@tyan_yyy) • Instagram photos and videos"}
        self.assertEqual(extract_owner_username(meta), "tyan_yyy")

    def test_description_with_at_prefix_and_mention_in_caption(self):
        meta = {"og:description": "📸 @marco_lam_photography - @tyan_yyy on March 5, 2026"}
        self.assertEqual(extract_owner_username(meta), "tyan_yyy")

    def test_description_without_likes_prefix(self):
        meta = {"description": "alvinaaaaa.t on September 10, 2026: \"1 vs 2 😻\". "}
        self.assertEqual(extract_owner_username(meta), "alvinaaaaa.t")

    def test_description_with_likes_prefix(self):
        meta = {"og:description": "1,234 likes, 56 comments - some.user_1 on October 5, 2025: \"hi\""}
        self.assertEqual(extract_owner_username(meta), "some.user_1")

    def test_truncated_caption_only(self):
        meta = {"og:description": "「🌙みーきゅん日記435日目🌙 今日はお仕事おやすみでした。"}
        self.assertEqual(extract_owner_username(meta), "")

    def test_nothing(self):
        self.assertEqual(extract_owner_username({}, "Instagram"), "")


class TestSpreadsheetDatetimeFormatting(unittest.TestCase):
    def test_format_datetime_ny_est(self):
        # Standard time (EST = UTC-5)
        self.assertEqual(
            format_datetime_ny("2026-11-30T05:33:39.652794+00:00"),
            "2026-11-30 00:33:39 EST",
        )
        self.assertEqual(
            format_datetime_ny("2026-11-30T14:25:07Z"),
            "2026-11-30 09:25:07 EST",
        )

    def test_format_datetime_ny_edt(self):
        # Daylight saving time (EDT = UTC-4)
        self.assertEqual(
            format_datetime_ny("2026-07-15T18:20:10+00:00"),
            "2026-07-15 14:20:10 EDT",
        )

    def test_format_datetime_ny_naive_and_edge_cases(self):
        self.assertEqual(
            format_datetime_ny("2026-11-30 05:33:39"),
            "2026-11-30 00:33:39 EST",
        )
        self.assertEqual(
            format_datetime_ny("2026-11-30 00:33:39 EST"),
            "2026-11-30 00:33:39 EST",
        )
        self.assertEqual(format_datetime_ny(""), "")
        self.assertEqual(format_datetime_ny(None), "")

    def test_build_post_item_formats_datetime_ny(self):
        row = {
            "Datetime": "2026-11-30T14:25:07.413824+00:00",
            "Link": "https://www.instagram.com/p/C_abcdef123/",
            "Platform": "instagram",
            "Status": "DOWNLOADED",
            "Username": "test_user",
        }
        item = _build_post_item(row, [])
        self.assertEqual(item["datetime"], "2026-11-30 09:25:07 EST")
        self.assertEqual(item["status"], "DOWNLOADED")


if __name__ == "__main__":
    unittest.main()
