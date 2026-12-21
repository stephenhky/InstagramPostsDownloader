import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from PIL import Image, features

from media_downloader.core.downloader import build_filename, convert_image_to_jpeg, download_file


def _make_image(path: str, fmt: str, mode: str = "RGB") -> None:
    color = (255, 0, 0, 0) if mode == "RGBA" else (255, 0, 0)
    Image.new(mode, (16, 16), color).save(path, fmt)


class TestConvertToJpeg(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def _assert_jpeg(self, path):
        self.assertTrue(path.endswith(".jpeg"))
        self.assertTrue(os.path.exists(path))
        with Image.open(path) as img:
            self.assertEqual(img.format, "JPEG")
            self.assertEqual(img.mode, "RGB")
        self.assertEqual([f for f in os.listdir(self.dir)], [os.path.basename(path)])

    def test_webp(self):
        src = os.path.join(self.dir, "a.webp")
        _make_image(src, "WEBP")
        self._assert_jpeg(convert_image_to_jpeg(src))

    def test_png_with_transparency_flattened_on_white(self):
        src = os.path.join(self.dir, "a.png")
        _make_image(src, "PNG", mode="RGBA")
        out = convert_image_to_jpeg(src)
        self._assert_jpeg(out)
        with Image.open(out) as img:
            r, g, b = img.getpixel((8, 8))
            self.assertTrue(r > 240 and g > 240 and b > 240)

    def test_heic(self):
        import pillow_heif  # noqa: F401  (registers the HEIF opener/saver)
        src = os.path.join(self.dir, "a.heic")
        _make_image(src, "HEIF")
        self._assert_jpeg(convert_image_to_jpeg(src))

    @unittest.skipUnless(features.check("avif"), "Pillow built without AVIF")
    def test_avif(self):
        src = os.path.join(self.dir, "a.avif")
        _make_image(src, "AVIF")
        self._assert_jpeg(convert_image_to_jpeg(src))

    def test_mislabelled_webp_with_jpg_extension(self):
        src = os.path.join(self.dir, "a.jpg")
        _make_image(src, "WEBP")
        self._assert_jpeg(convert_image_to_jpeg(src))

    def test_existing_jpeg_is_renamed_not_reencoded(self):
        src = os.path.join(self.dir, "a.jpg")
        _make_image(src, "JPEG")
        with open(src, "rb") as f:
            original = f.read()
        out = convert_image_to_jpeg(src)
        self._assert_jpeg(out)
        with open(out, "rb") as f:
            self.assertEqual(f.read(), original)

    def test_video_untouched(self):
        src = os.path.join(self.dir, "a.mp4")
        with open(src, "wb") as f:
            f.write(b"\x00\x00\x00\x18ftypmp42")
        self.assertEqual(convert_image_to_jpeg(src), src)
        self.assertTrue(os.path.exists(src))

    def test_unrecognised_file_untouched(self):
        src = os.path.join(self.dir, "a.jpeg")
        with open(src, "wb") as f:
            f.write(b"not an image")
        self.assertEqual(convert_image_to_jpeg(src), src)
        self.assertEqual(os.listdir(self.dir), ["a.jpeg"])


class TestBuildFilename(unittest.TestCase):
    def test_image_extensions_become_jpeg(self):
        for ext in (".jpg", ".webp", ".png", ".heic", ".avif"):
            name = build_filename(f"https://scontent.cdninstagram.com/v/t51/123_456{ext}?x=1", "SC", 0)
            self.assertEqual(name, "123_456.jpeg")

    def test_video_extension_kept(self):
        name = build_filename("https://scontent.cdninstagram.com/v/t50/123_456.mp4", "SC", 0)
        self.assertEqual(name, "123_456.mp4")


class TestDownloadFileReturnsFinalPath(unittest.TestCase):
    def test_download_converts_and_returns_path(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "src.webp")
            _make_image(src, "WEBP")
            with open(src, "rb") as f:
                payload = f.read()
            os.remove(src)

            resp = MagicMock()
            resp.iter_content.return_value = [payload]
            with patch("media_downloader.core.downloader.requests.get", return_value=resp):
                out = download_file("https://scontent.x/1.webp", os.path.join(d, "1.jpeg"))

            self.assertEqual(out, os.path.join(d, "1.jpeg"))
            with Image.open(out) as img:
                self.assertEqual(img.format, "JPEG")

    def test_download_without_conversion_keeps_original(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "src.webp")
            _make_image(src, "WEBP")
            with open(src, "rb") as f:
                payload = f.read()
            os.remove(src)

            resp = MagicMock()
            resp.iter_content.return_value = [payload]
            target = os.path.join(d, "1.webp")
            with patch("media_downloader.core.downloader.requests.get", return_value=resp):
                out = download_file("https://scontent.x/1.webp", target, convert_to_jpeg=False)

            self.assertEqual(out, target)
            with open(out, "rb") as f:
                self.assertEqual(f.read(), payload)
            self.assertEqual(os.listdir(d), ["1.webp"])


class TestBuildFilenameWithoutConversion(unittest.TestCase):
    def test_original_extensions_kept(self):
        for ext in (".jpg", ".webp", ".png", ".heic", ".avif"):
            name = build_filename(
                f"https://scontent.cdninstagram.com/v/t51/123_456{ext}", "SC", 0, convert_to_jpeg=False
            )
            self.assertEqual(name, f"123_456{ext}")


class TestDownloadApiPassesFlag(unittest.TestCase):
    def setUp(self):
        from media_downloader.api.app import app

        self.app = app
        self.downloader = MagicMock()
        self.downloader.is_authenticated.return_value = True

        async def fake_download_post(**kwargs):
            return {"kwargs": kwargs}

        self.downloader.download_post.side_effect = fake_download_post

    def _post(self, path, body):
        import asyncio
        import httpx

        async def _run():
            transport = httpx.ASGITransport(app=self.app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await client.post(path, json=body)

        with patch.dict(self.app.state.platform_downloaders, {"instagram": self.downloader}):
            return asyncio.run(_run())

    def test_single_download_flag(self):
        for body, expected in (
            ({"url": "https://www.instagram.com/p/ABC/"}, True),
            ({"url": "https://www.instagram.com/p/ABC/", "convert_to_jpeg": False}, False),
        ):
            res = self._post("/api/instagram/download", body)
            self.assertEqual(res.status_code, 200, res.text)
            self.assertIs(self.downloader.download_post.call_args.kwargs["convert_to_jpeg"], expected)

    def test_batch_download_flag(self):
        res = self._post("/api/instagram/batch-download", {"items": [
            {"url": "https://www.instagram.com/p/A/", "convert_to_jpeg": False},
            {"url": "https://www.instagram.com/p/B/"},
        ]})
        self.assertEqual(res.status_code, 200, res.text)
        flags = [c.kwargs["convert_to_jpeg"] for c in self.downloader.download_post.call_args_list]
        self.assertEqual(flags, [False, True])


class TestSpreadsheetSyncPassesFlag(unittest.TestCase):
    ROWS = [{
        "datetime": "2026-12-01 10:00:00",
        "link": "https://www.instagram.com/p/SYNC1/",
        "platform": "instagram",
        "status": "PENDING",
    }]

    def _sync(self, query: str):
        import asyncio
        import httpx
        from media_downloader.api.app import app

        downloader = MagicMock()
        downloader.resolve_share_url.side_effect = lambda u: u
        downloader.get_downloads_dir.return_value = "/nonexistent-dir"

        async def fake_download_post(**kwargs):
            return {"shortcode": "SYNC1", "owner_username": "u"}

        downloader.download_post.side_effect = fake_download_post

        async def _run():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await client.post(f"/api/spreadsheet/sync{query}")

        base = "media_downloader.api.routes.spreadsheet"
        with patch(f"{base}.read_sheet_data", return_value=self.ROWS), \
             patch(f"{base}.load_all_spreadsheet_metadata", return_value=[]), \
             patch(f"{base}.save_spreadsheet_metadata"), \
             patch(f"{base}.update_row_fields"), \
             patch(f"{base}.upload_directory_to_s3"), \
             patch(f"{base}._get_downloader_for_platform", return_value=downloader):
            res = asyncio.run(_run())
        self.assertEqual(res.status_code, 200, res.text)
        return downloader.download_post.call_args.kwargs["convert_to_jpeg"]

    def test_default_converts(self):
        self.assertIs(self._sync(""), True)

    def test_unchecked_keeps_original(self):
        self.assertIs(self._sync("?convert_to_jpeg=false"), False)

    def test_v2_query_with_suggestions(self):
        self.assertIs(self._sync("?include_suggestions=true&convert_to_jpeg=false"), False)


if __name__ == "__main__":
    unittest.main()
