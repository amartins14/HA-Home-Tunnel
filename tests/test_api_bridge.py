"""The integration reaches /api with the metrics token; ingress-only stays unchanged."""
import os
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "home-assistant" / "connector")]
import service

TOKEN = "a" * 64
SUPERVISOR = "172.30.32.2"


def request(path, token=None, remote="203.0.113.5"):
    """A minimal stand-in: ingress_only/valid_api_token read only path, headers, remote."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return types.SimpleNamespace(path=path, headers=headers, remote=remote)


class ApiTokenBridgeTests(unittest.TestCase):
    def setUp(self):
        os.environ["HOME_TUNNEL_METRICS_TOKEN"] = TOKEN

    def tearDown(self):
        os.environ.pop("HOME_TUNNEL_METRICS_TOKEN", None)

    def test_supervisor_ingress_peer_still_allowed(self):
        self.assertTrue(service.ingress_only(request("/api/status", remote=SUPERVISOR)))

    def test_valid_token_allowed_on_api(self):
        self.assertTrue(service.valid_api_token(request("/api/status", token=TOKEN)))

    def test_token_only_covers_api_paths(self):
        # The setup page and anything outside /api are not reachable with the token.
        self.assertFalse(service.valid_api_token(request("/", token=TOKEN)))

    def test_wrong_token_rejected(self):
        self.assertFalse(service.valid_api_token(request("/api/status", token="b" * 64)))

    def test_malformed_token_rejected(self):
        self.assertFalse(service.valid_api_token(request("/api/status", token="not-a-hex-token")))

    def test_no_auth_rejected(self):
        self.assertFalse(service.valid_api_token(request("/api/status")))

    def test_non_ingress_without_token_is_forbidden(self):
        # Neither the Supervisor peer nor a valid token -> the middleware must refuse.
        req = request("/api/status")
        self.assertFalse(service.ingress_only(req))
        self.assertFalse(service.valid_api_token(req))


if __name__ == "__main__":
    unittest.main()
