"""Port 8099 admits only a valid Bearer metrics token on /api; no peer is trusted without it."""
import os
from pathlib import Path
import sys
import types
import unittest

from aiohttp import web

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "home-assistant" / "connector")]
import service

TOKEN = "a" * 64
SUPERVISOR = "172.30.32.2"


def request(path, token=None, remote="203.0.113.5"):
    """A minimal stand-in: valid_api_token and the middleware read only path, headers, remote."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return types.SimpleNamespace(path=path, headers=headers, remote=remote)


async def run_middleware(req):
    """Run the authorization middleware; returns (handler_called, response)."""
    calls = []

    async def handler(_request):
        calls.append(True)
        return "ok"

    response = await service.require_api_token(req, handler)
    return bool(calls), response


class ApiTokenTests(unittest.TestCase):
    def setUp(self):
        os.environ["HOME_TUNNEL_METRICS_TOKEN"] = TOKEN

    def tearDown(self):
        os.environ.pop("HOME_TUNNEL_METRICS_TOKEN", None)

    def test_supervisor_peer_without_token_is_rejected(self):
        self.assertFalse(service.valid_api_token(request("/api/status", remote=SUPERVISOR)))

    def test_ingress_helper_and_setup_page_are_gone(self):
        self.assertFalse(hasattr(service, "ingress_only"))
        self.assertFalse(hasattr(service, "setup_page"))
        self.assertFalse(hasattr(service, "restrict_to_ingress"))

    def test_no_root_route(self):
        paths = {route.resource.canonical for route in service.make_app().router.routes() if route.resource}
        self.assertNotIn("/", paths)
        self.assertTrue(all(path.startswith("/api/") for path in paths))

    def test_valid_token_allowed_on_api(self):
        self.assertTrue(service.valid_api_token(request("/api/status", token=TOKEN)))

    def test_token_only_covers_api_paths(self):
        self.assertFalse(service.valid_api_token(request("/", token=TOKEN)))

    def test_wrong_token_rejected(self):
        self.assertFalse(service.valid_api_token(request("/api/status", token="b" * 64)))

    def test_malformed_token_rejected(self):
        self.assertFalse(service.valid_api_token(request("/api/status", token="not-a-hex-token")))

    def test_no_auth_rejected(self):
        self.assertFalse(service.valid_api_token(request("/api/status")))


class RequireApiTokenMiddlewareTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        os.environ["HOME_TUNNEL_METRICS_TOKEN"] = TOKEN

    def tearDown(self):
        os.environ.pop("HOME_TUNNEL_METRICS_TOKEN", None)

    async def test_supervisor_peer_without_token_gets_403(self):
        for path in ("/api/status", "/api/unpair", "/"):
            with self.subTest(path=path):
                called = False
                with self.assertRaises(web.HTTPForbidden):
                    called, _ = await run_middleware(request(path, remote=SUPERVISOR))
                self.assertFalse(called)

    async def test_other_peer_without_token_gets_403(self):
        with self.assertRaises(web.HTTPForbidden):
            await run_middleware(request("/api/status"))

    async def test_wrong_token_gets_403_even_from_supervisor(self):
        with self.assertRaises(web.HTTPForbidden):
            await run_middleware(request("/api/status", token="b" * 64, remote=SUPERVISOR))

    async def test_valid_token_reaches_handler(self):
        called, response = await run_middleware(request("/api/status", token=TOKEN))
        self.assertTrue(called)
        self.assertEqual(response, "ok")

    async def test_valid_token_outside_api_gets_403(self):
        with self.assertRaises(web.HTTPForbidden):
            await run_middleware(request("/", token=TOKEN))


if __name__ == "__main__":
    unittest.main()
