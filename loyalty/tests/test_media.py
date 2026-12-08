"""Проверка раздачи загруженных файлов в production."""

import tempfile
from pathlib import Path

from django.test import TestCase, override_settings


class MediaServingTests(TestCase):
    def test_media_file_is_served_without_debug(self):
        with tempfile.TemporaryDirectory() as media_root:
            file_path = Path(media_root) / "avatar.txt"
            file_path.write_text("media-body", encoding="utf-8")
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.get("/media/avatar.txt")
                self.assertEqual(response.status_code, 200)
                body = b"".join(response.streaming_content)
                response.close()

        self.assertEqual(body, b"media-body")

    def test_missing_media_returns_not_found(self):
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.get("/media/missing.txt")

        self.assertEqual(response.status_code, 404)
