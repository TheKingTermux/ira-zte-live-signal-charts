"""Tests for the public release and CI build history feed."""
import unittest
from unittest.mock import Mock, patch

from router_app import Api


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class ChangelogHistoryTests(unittest.TestCase):
    def test_returns_release_notes_and_build_metadata_without_private_fields(self):
        release = {
            "tag_name": "1.3-dev.9-pr89.build-2",
            "name": "Beta build",
            "body": "### Perbaikan\n- Fix auto backup launcher",
            "published_at": "2027-01-01T09:22:00Z",
            "html_url": "https://github.com/TheKingTermux/ira-zte-live-signal-charts/releases/tag/example",
            "prerelease": True,
            "draft": False,
            "assets": [{"name": "IRA ZTE Live Signal Charts.apk", "size": 1234, "download_count": 4,
                        "browser_download_url": "https://example.invalid/app.apk"}],
            "author": {"login": "publisher"},
        }
        run = {
            "name": "Release from /build command",
            "display_title": "/build beta",
            "run_number": 89,
            "event": "issue_comment",
            "status": "completed",
            "conclusion": "success",
            "created_at": "2027-01-01T09:22:02Z",
            "html_url": "https://github.com/TheKingTermux/ira-zte-live-signal-charts/actions/runs/89",
            "head_sha": "0123456789abcdef",
            "head_commit": {"message": "private fields must not be copied"},
        }

        def get(url, **kwargs):
            if "/releases?" in url:
                return FakeResponse([release])
            if "/actions/workflows/release-command.yml/runs?" in url:
                return FakeResponse({"workflow_runs": [run]})
            self.fail("Unexpected GitHub API endpoint: " + url)

        with patch("router_app.requests.get", side_effect=get):
            api = Api.__new__(Api)
            api._errors = Mock()
            result = api.get_release_history()

        self.assertTrue(result["success"])
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["releases"][0]["tag_name"], release["tag_name"])
        self.assertEqual(result["releases"][0]["assets"][0]["name"], "IRA ZTE Live Signal Charts.apk")
        self.assertEqual(result["builds"][0]["conclusion"], "success")
        self.assertEqual(result["builds"][0]["head_sha"], "0123456789ab")
        self.assertNotIn("author", result["releases"][0])
        self.assertNotIn("head_commit", result["builds"][0])
        self.assertNotIn("browser_download_url", result["releases"][0]["assets"][0])

    def test_release_api_failure_is_reported_without_fabricating_history(self):
        class FailedResponse(FakeResponse):
            def raise_for_status(self):
                raise RuntimeError("GitHub unavailable")

        with patch("router_app.requests.get", return_value=FailedResponse([])):
            api = Api.__new__(Api)
            api._errors = Mock()
            result = api.get_release_history()

        self.assertFalse(result["success"])
        self.assertIn("GitHub unavailable", result["error"])


if __name__ == "__main__":
    unittest.main()
