"""Behaviour of the integration's endpoint checks, add-on API client and WebSocket proxy.

These need Home Assistant, so CI runs them inside its container images, with the
integration mounted beside this folder as ``home_tunnel``. This folder has no
``__init__.py`` on purpose: ``unittest discover -s tests`` on a machine without Home
Assistant skips it. Every server listens on 127.0.0.1 only.
"""
import asyncio
import socket
import unittest
from types import SimpleNamespace
from unittest import mock

import aiohttp
from aiohttp import web
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import Unauthorized

# Importing homeassistant swaps voluptuous for its own schema library, so this comes after
# it: otherwise the schema errors raised here would not be the ones Home Assistant catches.
import voluptuous as vol

from home_tunnel import api as api_module
from home_tunnel import websocket as websocket_module
from home_tunnel.api import ApiError, HomeTunnelApi
from home_tunnel.const import ALLOWED_API_CALLS, CONF_HOST, CONF_TOKEN
from home_tunnel.coordinator import sanitize, validate_endpoint

TOKEN = "a" * 64


class ValidateEndpointTests(unittest.TestCase):
    def test_hosts_are_normalised(self):
        for given, expected in (
            ("Local-Home-Tunnel", "local-home-tunnel"),
            ("app.example.test", "app.example.test"),
            ("192.0.2.10", "192.0.2.10"),
            ("::1", "[::1]"),
            ("[2001:0DB8:0000::0001]", "[2001:db8::1]"),
        ):
            with self.subTest(host=given):
                self.assertEqual(validate_endpoint(given, 8100), (expected, 8100))

    def test_hosts_that_could_redirect_the_token_are_rejected(self):
        for host in (
            "", None, 123, "a" * 254,
            "http://app", "app/path", "app?query", "app#fragment", "user@app", "app\\path",
            "app:8100", "app name", "app\r\nX-Header", "app\n", "-app", "app-", ".app",
        ):
            with self.subTest(host=host), self.assertRaises(ValueError):
                validate_endpoint(host, 8100)

    def test_port_range(self):
        for port in (1, 65535):
            self.assertEqual(validate_endpoint("app", port), ("app", port))
        for port in (0, -1, 65536, "8100", 8100.0, True, None):
            with self.subTest(port=port), self.assertRaises(ValueError):
                validate_endpoint("app", port)


class SanitizeTests(unittest.TestCase):
    def test_client_identities_are_removed_and_other_data_kept(self):
        data = {
            "status": "connected",
            "clients": [{"ip": "192.0.2.1"}],
            "authenticated_sessions": [{"ip": "192.0.2.1"}],
            "authenticated_ips": ["192.0.2.1"],
            "last_client_ip": "192.0.2.1",
            "recent_requests": [{"ip": "192.0.2.1", "status": 200}, "192.0.2.2", None],
        }
        self.assertEqual(sanitize(data), {"status": "connected", "recent_requests": [{"status": 200}]})

    def test_input_is_not_changed(self):
        data = {"clients": [], "recent_requests": [{"ip": "192.0.2.1"}]}
        sanitize(data)
        self.assertEqual(data, {"clients": [], "recent_requests": [{"ip": "192.0.2.1"}]})

    def test_missing_or_unexpected_recent_requests(self):
        self.assertEqual(sanitize({"status": "off"}), {"status": "off"})
        self.assertEqual(sanitize({"recent_requests": 3}), {"recent_requests": 3})


class LoopbackAddOn(unittest.IsolatedAsyncioTestCase):
    """A stand-in for the add-on's port 8099 that records what reaches it."""

    async def asyncSetUp(self):
        self.requests = []
        self.reply_status = 200
        self.reply_text = '{"ok": true}'
        self.reply_delay = 0

        async def handle(request):
            self.requests.append(SimpleNamespace(
                method=request.method,
                path=request.path,
                query=dict(request.query),
                authorization=request.headers.get("Authorization"),
                body=await request.text(),
            ))
            await asyncio.sleep(self.reply_delay)
            return web.Response(status=self.reply_status, text=self.reply_text)

        application = web.Application()
        application.router.add_route("*", "/{tail:.*}", handle)
        runner = web.AppRunner(application)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        self.port = runner.addresses[0][1]
        self.session = aiohttp.ClientSession()
        self.addAsyncCleanup(self.session.close)


class ApiTests(LoopbackAddOn):
    def client(self, port=None):
        return HomeTunnelApi(self.session, "127.0.0.1", port or self.port, TOKEN)

    async def test_every_allowed_call_is_sent_with_the_token(self):
        for method, path in sorted(ALLOWED_API_CALLS):
            with self.subTest(method=method, path=path):
                self.requests.clear()
                self.assertEqual(await self.client().call(method, path), {"ok": True})
                [request] = self.requests
                self.assertEqual((request.method, request.path), (method, f"/api/{path}"))
                self.assertEqual(request.authorization, f"Bearer {TOKEN}")
                self.assertEqual(request.body, "{}" if method == "POST" else "")

    async def test_method_case_query_and_body_are_forwarded(self):
        await self.client().call("get", "history", body={"ignored": 1}, query={"hours": 6})
        await self.client().call("post", "blocks", body={"ip": "192.0.2.1"})
        get, post = self.requests
        self.assertEqual((get.method, get.query, get.body), ("GET", {"hours": "6"}, ""))
        self.assertEqual((post.method, post.body), ("POST", '{"ip": "192.0.2.1"}'))

    async def test_calls_outside_the_allow_list_never_leave(self):
        for method, path in (
            ("GET", "unpair"), ("POST", "status"), ("DELETE", "blocks"), ("GET", "metrics"),
            ("GET", "/status"), ("GET", "status/"), ("GET", "status?all=1"), ("GET", "Status"),
            ("GET", "status/../unpair"), ("GET", "../metrics"), ("GET", "http://192.0.2.1/"),
        ):
            with self.subTest(method=method, path=path):
                with self.assertRaises(ApiError) as caught:
                    await self.client().call(method, path)
                self.assertEqual(caught.exception.status, 403)
        self.assertEqual(self.requests, [])

    async def test_add_on_errors_keep_their_status_and_message(self):
        for status, text, message in (
            (400, "400: Setup code expired", "Setup code expired"),
            (401, "Not authorised", "Not authorised"),
            (500, "", "Request failed (500)"),
        ):
            with self.subTest(status=status):
                self.reply_status, self.reply_text = status, text
                with self.assertRaises(ApiError) as caught:
                    await self.client().call("GET", "status")
                self.assertEqual((caught.exception.status, str(caught.exception)), (status, message))

    async def test_empty_answer_is_an_empty_object(self):
        self.reply_text = ""
        self.assertEqual(await self.client().call("POST", "enable"), {})

    async def test_invalid_json_is_a_gateway_error(self):
        self.reply_text = "<html>not json</html>"
        with self.assertRaises(ApiError) as caught:
            await self.client().call("GET", "status")
        self.assertEqual((caught.exception.status, str(caught.exception)), (502, "Add-on returned invalid JSON"))

    async def test_unreachable_add_on(self):
        with socket.socket() as unused:
            # Bound but not listening: connections are refused and no one else can take the port.
            unused.bind(("127.0.0.1", 0))
            with self.assertRaises(ApiError) as caught:
                await self.client(unused.getsockname()[1]).call("GET", "status")
        self.assertEqual((caught.exception.status, str(caught.exception)), (502, "Home Tunnel add-on is unreachable"))

    async def test_slow_add_on_times_out(self):
        self.reply_delay = 1
        with mock.patch.object(api_module, "API_TIMEOUT_SECONDS", 0.05):
            with self.assertRaises(ApiError) as caught:
                await self.client().call("GET", "status")
        self.assertEqual((caught.exception.status, str(caught.exception)), (502, "Home Tunnel add-on is unreachable"))


class Connection:
    """The parts of Home Assistant's ActiveConnection that ws_api and its decorators use."""

    def __init__(self, is_admin=True):
        self.user = SimpleNamespace(is_admin=is_admin)
        self.reply = asyncio.get_running_loop().create_future()

    def send_result(self, msg_id, result=None):
        self.reply.set_result(("result", msg_id, result))

    def send_error(self, msg_id, code, message):
        self.reply.set_result(("error", msg_id, code, message))

    def async_handle_exception(self, msg, err):
        self.reply.set_exception(err)


class WebSocketTests(LoopbackAddOn):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.entries = [self.entry(ConfigEntryState.LOADED)]
        self.tasks = []
        self.hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_entries=lambda domain: self.entries),
            async_create_background_task=self.create_task,
        )
        for name, value in (
            ("async_get_clientsession", lambda hass: self.session),
            ("DEFAULT_API_PORT", self.port),
        ):
            patcher = mock.patch.object(websocket_module, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def create_task(self, coroutine, name, **kwargs):
        task = asyncio.get_running_loop().create_task(coroutine, name=name)
        self.tasks.append(task)
        return task

    @staticmethod
    def entry(state, token=TOKEN):
        return SimpleNamespace(state=state, data={CONF_HOST: "127.0.0.1", CONF_TOKEN: token})

    async def send(self, **fields):
        connection = Connection()
        message = {"id": 7, "type": "home_tunnel/api", "method": "GET", "path": "status", **fields}
        websocket_module.ws_api(self.hass, connection, message)
        return await asyncio.wait_for(connection.reply, 5)

    async def test_result_is_returned_to_the_panel(self):
        self.assertEqual(await self.send(query={"hours": 1}), ("result", 7, {"data": {"ok": True}}))
        [request] = self.requests
        self.assertEqual((request.path, request.query), ("/api/status", {"hours": "1"}))
        self.assertEqual(request.authorization, f"Bearer {TOKEN}")

    async def test_the_loaded_entry_is_used(self):
        self.entries.insert(0, self.entry(ConfigEntryState.SETUP_ERROR, "b" * 64))
        await self.send(method="POST", path="settings", body={"a": 1})
        [request] = self.requests
        self.assertEqual((request.authorization, request.body), (f"Bearer {TOKEN}", '{"a": 1}'))

    async def test_not_set_up(self):
        for entries in ([], [self.entry(ConfigEntryState.NOT_LOADED)]):
            self.entries = entries
            self.assertEqual(await self.send(), ("error", 7, "not_loaded", "Home Tunnel is not set up"))
        self.assertEqual(self.requests, [])

    async def test_add_on_error_reaches_the_panel(self):
        self.reply_status, self.reply_text = 409, "409: Already paired"
        self.assertEqual(await self.send(method="POST", path="pair"), ("error", 7, "api_error", "Already paired"))

    async def test_call_outside_the_allow_list_is_refused(self):
        self.assertEqual(
            await self.send(path="unpair"), ("error", 7, "api_error", "Call not allowed: GET unpair")
        )
        self.assertEqual(self.requests, [])

    async def test_non_admin_is_refused_before_anything_runs(self):
        with self.assertRaises(Unauthorized):
            websocket_module.ws_api(self.hass, Connection(is_admin=False), {"id": 7})
        self.assertEqual((self.tasks, self.requests), ([], []))

    async def test_message_schema(self):
        schema = websocket_module.ws_api._ws_schema
        valid = {"id": 1, "type": "home_tunnel/api", "method": "GET", "path": "status"}
        schema(valid)
        for change in (
            {"method": "DELETE"}, {"path": ""}, {"path": "a" * 65}, {"path": 1},
            {"body": []}, {"query": {"hours": [1]}}, {"host": "192.0.2.1"},
        ):
            with self.subTest(change=change), self.assertRaises(vol.Invalid):
                schema({**valid, **change})


if __name__ == "__main__":
    unittest.main()
