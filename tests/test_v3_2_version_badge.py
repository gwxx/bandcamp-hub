import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import APP_VERSION
from app.main import app


class TestVersionBadgeAndLockstep(unittest.TestCase):
    def test_single_source_version_injected_into_index_without_github_api_call(self):
        self.assertEqual(APP_VERSION, "3.3.0")
        self.assertEqual(app.version, APP_VERSION)

        client = TestClient(app)
        resp = client.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.text
        self.assertIn('id="app-version-badge"', html)
        self.assertIn(f"v{APP_VERSION}", html)
        self.assertNotIn("api.github.com", html)

        # Ensure docs lockstep with APP_VERSION
        readme_heading = Path("README.md").read_text(encoding="utf-8").splitlines()[0]
        self.assertIn(f"v{APP_VERSION}", readme_heading)
        changelog = Path("CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(f"## [v{APP_VERSION}]", changelog)


if __name__ == "__main__":
    unittest.main()
