"""Static checks on the Home Tunnel integration's packaged files."""
import json
import unittest
from pathlib import Path

INTEGRATION = Path(__file__).resolve().parents[1] / "custom_components" / "home_tunnel"


class TranslationFileTests(unittest.TestCase):
    def test_english_translation_matches_strings(self):
        # Custom integrations don't read strings.json at run time; Home Assistant shows
        # translations/en.json. Without it the setup forms show raw keys.
        strings = json.loads((INTEGRATION / "strings.json").read_text(encoding="utf-8"))
        english = json.loads((INTEGRATION / "translations" / "en.json").read_text(encoding="utf-8"))
        self.assertEqual(strings, english)


if __name__ == "__main__":
    unittest.main()
