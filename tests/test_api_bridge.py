"""The integration reaches /api with the metrics token; ingress-only stays unchanged."""
import os
from pathlib import Path
import sys
import unittest

from aiohttp.test_utils import make_mocked_request

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "home-assistant" / "connector")]
import service

TOKEN = "a" * 64


class ApiTokenBridgeTests(unittest.TestCase):
    def setUp(self):
        os.environ["HOME_TUNNEL_METRICS_TOKEN"] = TOKEN

    def tearDown(self):
        os.environ.pop("HOME_TUNNEL_METRICS_TOKEN", None)

    def _req(self, path, token=None, remote="10.0.0.5"):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return make_mocked_request("GET", path, headers=headers, remote=remote)

    def test_supervisor_ingress_peer_still_allowed(self):
        self.assertTrue(service.ingress_only(self._req("/api/status", remote="172.30.32.2")))

    def test_valid_token_allowed_on_api(self):
        self.assertTrue(service.valid_api_token(self._req("/api/status", token=TOKEN)))

    def test_token_only_covers_api_paths(self):
        # The setup page and anything outside /api are not reachable with the token.
        self.assertFalse(service.valid_api_token(self._req("/", token=TOKEN)))

    def test_wrong_token_rejected(self):
        self.assertFalse(service.valid_api_token(self._req("/api/status", token="b" * 64)))

    def test_malformed_token_rejected(self):
        self.assertFalse(service.valid_api_token(self._req("/api/status", token="not-a-hex-token")))

    def test_no_auth_rejected(self):
        self.assertFalse(service.valid_api_token(self._req("/api/status")))

    def test_non_ingress_without_token_is_forbidden_overall(self):
        # Neither the Supervisor peer nor a valid token -> the middleware must refuse.
        self.assertFalse(service.ingress_only(self._req("/api/status")))
        self.assertFalse(service.valid_api_token(self._req("/api/status")))


if __name__ == "__main__":
    unittest.main()
