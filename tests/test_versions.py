"""Each component's version is written the same everywhere, and releases are documented."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path, pattern):
    match = re.search(pattern, (ROOT / path).read_text(encoding="utf-8"), re.MULTILINE)
    if not match:
        raise AssertionError(f"No version found in {path}")
    return match.group(1)


APP = read("home-assistant/config.yaml", r'^version:\s*["\']?([^"\'\s#]+)')
MANIFEST = json.loads((ROOT / "release-manifest.json").read_text(encoding="utf-8"))


class VersionTests(unittest.TestCase):
    def test_app_version_matches_metrics(self):
        self.assertEqual(read("home-assistant/connector/metrics.py", r'^VERSION\s*=\s*"([^"]+)"'), APP)

    def test_integration_version_matches_const(self):
        manifest = json.loads((ROOT / "custom_components/home_tunnel/manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(read("custom_components/home_tunnel/const.py", r'^VERSION\s*=\s*"([^"]+)"'), manifest["version"])

    def test_release_manifest_matches_relay_and_app(self):
        relay = read("relay/App_Code/HaTunnel.cs", r'public const string Version = "([^"]+)";')
        self.assertEqual(MANIFEST["latest_relay_version"], relay)
        self.assertIn(APP, MANIFEST["compatible_home_tunnel_versions"])

    def test_both_changelogs_describe_this_app_version(self):
        for path in ("CHANGELOG.md", "home-assistant/CHANGELOG.md"):
            self.assertRegex((ROOT / path).read_text(encoding="utf-8"), rf"(?m)^## {re.escape(APP)}\s*$", path)


if __name__ == "__main__":
    unittest.main()
