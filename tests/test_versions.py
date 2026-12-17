"""The app, integration and relay share one version number."""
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


class VersionTests(unittest.TestCase):
    def test_every_component_has_the_same_version(self):
        versions = {
            "home-assistant/config.yaml": read("home-assistant/config.yaml", r'^version:\s*["\']?([^"\'\s#]+)'),
            "home-assistant/connector/metrics.py": read("home-assistant/connector/metrics.py", r'^VERSION\s*=\s*"([^"]+)"'),
            "custom_components/home_tunnel/manifest.json": json.loads(
                (ROOT / "custom_components/home_tunnel/manifest.json").read_text(encoding="utf-8"))["version"],
            "custom_components/home_tunnel/const.py": read("custom_components/home_tunnel/const.py", r'^VERSION\s*=\s*"([^"]+)"'),
            "relay/App_Code/HaTunnel.cs": read("relay/App_Code/HaTunnel.cs", r'public const string Version = "([^"]+)";'),
        }
        self.assertEqual(len(set(versions.values())), 1, versions)

    def test_release_manifest_matches(self):
        app = read("home-assistant/config.yaml", r'^version:\s*["\']?([^"\'\s#]+)')
        manifest = json.loads((ROOT / "release-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["latest_relay_version"], app)
        self.assertIn(app, manifest["compatible_home_tunnel_versions"])

    def test_both_changelogs_describe_this_version(self):
        app = read("home-assistant/config.yaml", r'^version:\s*["\']?([^"\'\s#]+)')
        for path in ("CHANGELOG.md", "home-assistant/CHANGELOG.md"):
            self.assertRegex((ROOT / path).read_text(encoding="utf-8"), rf"(?m)^## {re.escape(app)}\s*$", path)


if __name__ == "__main__":
    unittest.main()
