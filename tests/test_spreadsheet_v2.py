import asyncio
import json
import os
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))

import httpx

from media_downloader.api.app import app
from media_downloader.api.routes.spreadsheet import _build_post_item
from media_downloader.core.spreadsheet import rename_s3_media_files
from media_downloader.core.suggestions import (
    build_suffix_history_map,
    is_photographer_account,
    suggest_person_suffixes,
)
from media_downloader.platforms.instagram import extract_display_name_from_title


class TestDisplayNameExtraction(unittest.TestCase):
    def test_extract_display_name_from_title(self):
        self.assertEqual(
            extract_display_name_from_title("元元 (@1105ya) • Instagram photos and videos", "1105ya"),
            "元元",
        )
        self.assertEqual(
            extract_display_name_from_title("1105ya (@1105ya) • Instagram photos and videos", "1105ya"),
            "",
        )
        self.assertEqual(
            extract_display_name_from_title("Other (@someone_else) • Instagram", "1105ya"),
            "",
        )


class TestSuggestionsEngine(unittest.TestCase):
    def test_direct_poster_with_full_name(self):
        post = {
            "username": "1105ya",
            "profile_usernames": ["1105ya"],
            "profile_bio": "Model & Host",
            "caption": "Happy weekend!",
            "metadata": {
                "owner_username": "1105ya",
                "owner_full_name": "元元",
                "profile_full_names": {"1105ya": "元元"},
            },
        }
        self.assertEqual(suggest_person_suffixes(post), ["元元 @1105ya"])

    def test_direct_poster_without_name_falls_back_to_handle(self):
        post = {
            "username": "yanyan_c",
            "profile_usernames": ["yanyan_c"],
            "profile_bio": "Food & Travel",
            "caption": "Hello",
            "metadata": {"owner_username": "yanyan_c"},
        }
        self.assertEqual(suggest_person_suffixes(post), ["@yanyan_c"])

    def test_photographer_post_prioritizes_model_and_history(self):
        metadata_list = [
            {"owner_username": "1105ya", "suffix": "元元 @1105ya"},
        ]
        history = build_suffix_history_map(metadata_list)

        post = {
            "username": "marco_photo_studio",
            "profile_usernames": ["marco_photo_studio"],
            "profile_bio": "📷 Portrait Photographer | 約拍請DM",
            "caption": "Model: @1105ya\nPhoto by @marco_photo_studio",
            "metadata": {
                "owner_username": "marco_photo_studio",
                "tagged_users": ["1105ya"],
            },
        }
        self.assertTrue(is_photographer_account("marco_photo_studio", post["profile_bio"]))
        suggestions = suggest_person_suffixes(post, history)
        self.assertEqual(suggestions, ["元元 @1105ya"])

    def test_unknown_post_returns_empty(self):
        post = {
            "username": "instagram_user",
            "profile_usernames": ["instagram_user"],
            "profile_bio": "",
            "caption": "",
            "metadata": {"owner_username": "instagram_user"},
        }
        self.assertEqual(suggest_person_suffixes(post), [])


class TestRenameFromOriginal(unittest.TestCase):
    @patch("media_downloader.core.spreadsheet.save_spreadsheet_metadata")
    @patch("media_downloader.core.spreadsheet.get_s3_bucket", return_value="test-bucket")
    @patch("media_downloader.core.spreadsheet._get_s3_client")
    @patch("media_downloader.core.spreadsheet.list_s3_post_files")
    def test_rename_replaces_previous_suffix_from_original(
        self, mock_list_files, mock_get_s3, mock_bucket, mock_save_meta
    ):
        mock_list_files.return_value = [
            "spreadsheet/instagram/ABC123/img1_old_suffix.jpg",
            "spreadsheet/instagram/ABC123/metadata.json",
        ]
        meta_payload = {
            "shortcode": "ABC123",
            "suffix": "_old_suffix",
            "media_files": ["img1_old_suffix.jpg"],
        }
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = {
            "Body": MagicMock(read=lambda: json.dumps(meta_payload).encode("utf-8"))
        }
        mock_get_s3.return_value = mock_s3

        new_keys = rename_s3_media_files("spreadsheet/instagram/ABC123", "_new_suffix", from_original=True)
        self.assertIn("spreadsheet/instagram/ABC123/img1_new_suffix.jpg", new_keys)
        mock_s3.copy_object.assert_called_once()
        mock_s3.delete_object.assert_called_once()


class TestSpreadsheetV2Endpoints(unittest.TestCase):
    def _request(self, method: str, path: str, **kwargs):
        async def _run():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await client.request(method, path, **kwargs)
        return asyncio.run(_run())

    def test_spreadsheet_v2_page_loads(self):
        res = self._request("GET", "/spreadsheet-v2")
        self.assertEqual(res.status_code, 200)
        self.assertIn("Spreadsheet v2", res.text)

    @patch("media_downloader.api.routes.spreadsheet.update_row_status", return_value=True)
    @patch("media_downloader.api.routes.spreadsheet.load_all_spreadsheet_metadata", return_value=[])
    @patch("media_downloader.api.routes.spreadsheet.read_sheet_data")
    def test_mark_downloaded_and_revert(self, mock_read, mock_meta, mock_update):
        mock_read.return_value = [
            {
                "datetime": "2026-12-01 10:00:00",
                "link": "https://www.instagram.com/p/TEST123/",
                "platform": "instagram",
                "status": "RENAMED",
                "suffix": "元元 @1105ya",
            }
        ]
        res = self._request(
            "POST",
            "/api/spreadsheet/mark-downloaded",
            json={"url": "https://www.instagram.com/p/TEST123/"},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "DOWNLOADED")
        mock_update.assert_called_with("https://www.instagram.com/p/TEST123/", "DOWNLOADED")

        res_rev = self._request(
            "POST",
            "/api/spreadsheet/revert-download",
            json={"url": "https://www.instagram.com/p/TEST123/"},
        )
        self.assertEqual(res_rev.status_code, 200)
        self.assertEqual(res_rev.json()["status"], "RENAMED")
        mock_update.assert_called_with("https://www.instagram.com/p/TEST123/", "RENAMED")

    @patch("media_downloader.api.routes.spreadsheet.get_s3_media_url", side_effect=lambda k: f"https://s3.example/{k}")
    def test_build_post_item_with_published_at_multi_posters_and_all_media(self, mock_s3_url):
        row = {
            "datetime": "2026-12-07 12:00:00",
            "link": "https://www.instagram.com/p/COLLAB1/",
            "platform": "instagram",
            "status": "S3",
        }
        meta = [
            {
                "shortcode": "COLLAB1",
                "url": "https://www.instagram.com/p/COLLAB1/",
                "owner_username": "alice",
                "profile_usernames": ["alice", "bob"],
                "published_at": "2026-12-06T15:30:00+00:00",
                "profile_full_names": {"alice": "Alice Chen"},
                "media_files": ["pic1.jpg", "clip1.mp4", "pic2.jpg"],
            }
        ]
        item = _build_post_item(row, meta, history_maps={}, include_suggestions=True)
        self.assertEqual(item["profile_usernames"], ["alice", "bob"])
        self.assertTrue(item["published_at"].startswith("2026-12-06 10:30:00"))
        self.assertEqual(item["suggestions"], ["Alice Chen @alice", "@bob"])
        self.assertEqual(
            item["media_items"],
            [
                {"filename": "pic1.jpg", "url": "https://s3.example/spreadsheet/instagram/COLLAB1/pic1.jpg", "type": "image"},
                {"filename": "clip1.mp4", "url": "https://s3.example/spreadsheet/instagram/COLLAB1/clip1.mp4", "type": "video"},
                {"filename": "pic2.jpg", "url": "https://s3.example/spreadsheet/instagram/COLLAB1/pic2.jpg", "type": "image"},
            ],
        )


if __name__ == "__main__":
    unittest.main()
