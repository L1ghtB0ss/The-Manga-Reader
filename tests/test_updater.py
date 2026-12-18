import json
import unittest
from urllib.error import HTTPError

from the_manga_reader.updater import (
    check_latest_release,
    is_newer_version,
    parse_version,
)


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self):
        return self.payload


class UpdaterTests(unittest.TestCase):
    def test_parse_version_with_optional_v_prefix(self):
        self.assertEqual(parse_version("v1.2.3"), (1, 2, 3))
        self.assertEqual(parse_version("0.2.0"), (0, 2, 0))

    def test_parse_version_rejects_invalid_text(self):
        with self.assertRaises(ValueError):
            parse_version("release-final")

    def test_newer_version_comparison(self):
        self.assertTrue(is_newer_version("v0.3.0", "0.2.0"))
        self.assertFalse(is_newer_version("v0.2.0", "0.2.0"))
        self.assertFalse(is_newer_version("v0.1.9", "0.2.0"))

    def test_detects_a_new_release(self):
        payload = {
            "tag_name": "v0.3.0",
            "name": "The Manga Reader 0.3.0",
            "html_url": "https://github.com/L1ghtB0ss/The-Manga-Reader/releases/tag/v0.3.0",
            "published_at": "2026-12-18T12:00:00Z",
            "body": "Test release",
        }
        result = check_latest_release(
            "0.2.0",
            opener=lambda request, timeout: FakeResponse(payload),
        )
        self.assertEqual(result["status"], "available")
        self.assertEqual(result["tag_name"], "v0.3.0")

    def test_reports_up_to_date(self):
        payload = {"tag_name": "v0.2.0", "html_url": ""}
        result = check_latest_release(
            "0.2.0",
            opener=lambda request, timeout: FakeResponse(payload),
        )
        self.assertEqual(result["status"], "up_to_date")

    def test_reports_no_published_releases_on_404(self):
        def not_found(request, timeout):
            raise HTTPError(request.full_url, 404, "Not Found", {}, None)

        result = check_latest_release("0.2.0", opener=not_found)
        self.assertEqual(result["status"], "no_releases")

    def test_invalid_release_tag_is_not_treated_as_newer(self):
        payload = {"tag_name": "release-final", "html_url": ""}
        result = check_latest_release(
            "0.2.0",
            opener=lambda request, timeout: FakeResponse(payload),
        )
        self.assertEqual(result["status"], "invalid_version")


if __name__ == "__main__":
    unittest.main()
