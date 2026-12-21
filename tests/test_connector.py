import asyncio
import base64
import contextlib
import importlib.util
import json
import gzip
import random
import logging
import os
from pathlib import Path
import ssl
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "home-assistant" / "connector")]
import aiohttp
from aiohttp import web
from yarl import URL
from yarl import URL
import connector
import policy
import service
from metrics import Metrics, application
spec = importlib.util.spec_from_file_location("rotate_key", ROOT / "tools" / "rotate_key.py")
rotation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rotation)

RID = "a" * 32

def request(**changes):
    message = {"type": "http", "id": RID, "method": "GET", "path": "/api/", "headers": {}, "body": ""}
    message.update(changes)
    return message

class SecurityPolicyTests(unittest.TestCase):
    def test_configured_size_limits_are_clamped_to_the_ceiling(self):
        ceiling = 8 * 1024 * 1024
        self.assertEqual(policy._limit_mb(2, ceiling), 2 * 1024 * 1024)      # a lower value is honoured
        self.assertEqual(policy._limit_mb(16, ceiling), ceiling)            # above the ceiling is clamped down
        self.assertEqual(policy._limit_mb(8, ceiling), ceiling)            # the default equals the ceiling
        for bad in (0, -1, None, "", "x"):                                 # 0 or invalid means the ceiling
            self.assertEqual(policy._limit_mb(bad, ceiling), ceiling)

    def test_root_only_options_use_the_explicit_url_environment(self):
        original_read_text = Path.read_text
        def read_text(path, *args, **kwargs):
            if path.name == "options.json" and path.parent.name == "data":
                raise PermissionError("root-only supervisor options")
            return original_read_text(path, *args, **kwargs)
        with patch.dict("os.environ", {"HOMEASSISTANT_URL": "http://ha.example.test:8123"}):
            with patch.object(Path, "read_text", read_text):
                self.assertEqual(policy._settings()["homeassistant_url"], "http://ha.example.test:8123")
    def test_web_ui_setting_overrides_initial_option(self):
        original_read_text = Path.read_text
        def read_text(path, *args, **kwargs):
            if path.name == "options.json" and path.parent.name == "data":
                raise PermissionError("root-only supervisor options")
            if path.name == "settings.json" and path.parent.name == "state":
                return '{"homeassistant_url":"https://ha.example.test:8443"}'
            return original_read_text(path, *args, **kwargs)
        with patch.dict("os.environ", {"HOMEASSISTANT_URL": "http://legacy.example.test:8123"}):
            with patch.object(Path, "read_text", read_text):
                self.assertEqual(policy._settings()["homeassistant_url"], "https://ha.example.test:8443")
    def test_updated_app_option_overrides_saved_dashboard_value(self):
        original_read_text = Path.read_text
        def read_text(path, *args, **kwargs):
            if path.name == "options.json" and path.parent.name == "data":
                return '{"homeassistant_url":"http://new-option.example.test:8123"}'
            if path.name == "settings.json" and path.parent.name == "state":
                return '{"homeassistant_url":"http://dashboard.example.test:8123","app_option_url":"http://old-option.example.test:8123"}'
            if path.name == "connection.json" and path.parent.name == "state":
                return "{}"
            return original_read_text(path, *args, **kwargs)
        with patch.object(Path, "read_text", read_text):
            self.assertEqual(policy._settings()["homeassistant_url"], "http://new-option.example.test:8123")
    def test_no_alternate_destinations_or_traversal(self):
        paths = ["http://evil/", "//evil/", "/\\evil", "/%2fexample.com", "/%252fexample.com", "/../api/", "/%2e%2e/api/", "/api\r\nHost: evil", "/api#fragment", "/%00", "/%25252e%25252e/api/"]
        for value in paths:
            with self.subTest(path=value), self.assertRaises((policy.ProtocolError, UnicodeError)):
                policy.local_url(value)
        self.assertEqual(policy.local_url("/api/?next=https%3A%2F%2Fexample.org"), policy.LOCAL + "/api/?next=https%3A%2F%2Fexample.org")

    def test_destination_never_comes_from_message(self):
        self.assertEqual(policy.local_url("/api/"), policy.LOCAL + "/api/")
        with self.assertRaises(policy.ProtocolError):
            policy.parse(json.dumps(request(destination="https://untrusted.example.test/")))

    def test_malformed_protocol(self):
        invalid = ["{", "[]", "null", '{"type":"pong","type":"http"}', json.dumps(request(id="bad")), json.dumps(request(method="CONNECT")), json.dumps(request(body="!!!!")), json.dumps(request(headers={"Host": "evil"})), json.dumps(request(headers={"X-Forwarded-For": "127.0.0.1"})), json.dumps(request(headers={"Authorization": "token\r\ninjected"})), '{"type":[]}', '{"type":"http"}']
        for raw in invalid:
            with self.subTest(raw=raw), self.assertRaises(policy.ProtocolError):
                policy.parse(raw)

    @patch.object(policy, "ORIGIN", "https://tunnel.example.test")
    def test_websocket_origin_and_target(self):
        value = {"type": "ws_open", "id": RID, "path": "/api/websocket", "headers": {"Origin": policy.ORIGIN}}
        self.assertEqual(policy.parse(json.dumps(value))["path"], "/api/websocket")
        ingress_token = "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9t0U1v"
        for path in [
            f"/api/hassio_ingress/{ingress_token}/api/?EIO=4&transport=websocket",
            f"/api/hassio_ingress/{ingress_token}/comms",
            f"/api/hassio_ingress/{ingress_token}/ace/logs/ws",
            f"/api/hassio_ingress/{ingress_token}/socket.io/?EIO=4&transport=websocket",
        ]:
            value["path"] = path
            with self.subTest(allowed=path):
                self.assertEqual(policy.parse(json.dumps(value))["path"], path)
        for path in [
            "/api/hassio_ingress/short/api",
            f"/api/hassio_ingress/{ingress_token}/api/%2e%2e/websocket",
            f"/api/hassio_ingress/{ingress_token}/a/../../../websocket",
            f"/api/hassio_ingress/{ingress_token}/./api",
            f"/api/hassio_ingress/{ingress_token}/api%2Fwebsocket",
            "/api/hassio/ingress/websocket",
            "/api/events/websocket",
        ]:
            value["path"] = path
            with self.subTest(path=path), self.assertRaises(policy.ProtocolError):
                policy.parse(json.dumps(value))
        value["path"] = "/api/websocket"
        for origin in [None, "null", "https://evil.example", "https://tunnel.example.test.evil.example", "http://tunnel.example.test"]:
            value["headers"] = {} if origin is None else {"Origin": origin}
            with self.assertRaises(policy.ProtocolError):
                policy.parse(json.dumps(value))
        value.update(path="/api/hassio", headers={"Origin": policy.ORIGIN})
        with self.assertRaises(policy.ProtocolError):
            policy.parse(json.dumps(value))
        value.update(path=f"/api/hassio_ingress/{ingress_token}/api", headers={}, native_client=True)
        with self.assertRaises(policy.ProtocolError):
            policy.parse(json.dumps(value))

    def test_explicit_native_websocket_marker(self):
        value = {"type": "ws_open", "id": RID, "path": "/api/websocket", "headers": {}, "native_client": True}
        self.assertTrue(policy.parse(json.dumps(value))["native_client"])
        value["client_ip"] = "203.0.113.1"
        self.assertEqual(policy.parse(json.dumps(value))["client_ip"], "203.0.113.1")
        for marker in (False, 1, "true", None):
            with self.subTest(marker=marker), self.assertRaises(policy.ProtocolError):
                policy.parse(json.dumps({**value, "native_client": marker}))
        for origin in ("", "null", policy.ORIGIN, "https://evil.example", "http://tunnel.example.test"):
            with self.subTest(origin=origin), self.assertRaises(policy.ProtocolError):
                policy.parse(json.dumps({**value, "headers": {"Origin": origin}}))
        with self.assertRaises(policy.ProtocolError):
            policy.parse(json.dumps({**value, "path": "/api/states"}))
        with self.assertRaises(policy.ProtocolError):
            policy.parse(json.dumps({**value, "client_ip": "not-an-IP"}))

    def test_http_client_ip_from_relay(self):
        value = request()
        self.assertNotIn("client_ip", policy.parse(json.dumps(value)), "older relays send none")
        value["client_ip"] = "2001:db8::7"
        self.assertEqual(policy.parse(json.dumps(value))["client_ip"], "2001:db8::7")
        for bad in ("not-an-IP", "", None, "203.0.113.1, 10.0.0.1"):
            with self.subTest(bad=bad), self.assertRaises(policy.ProtocolError):
                policy.parse(json.dumps({**value, "client_ip": bad}))
        with self.assertRaises(policy.ProtocolError):
            policy.parse(json.dumps({**value, "native_client": True}))

    def test_message_payload_limits_and_utf8(self):
        self.assertEqual(policy.payload(base64.b64encode(b"a" * 8).decode(), 8), b"a" * 8)
        with self.assertRaises(policy.ProtocolError):
            policy.payload(base64.b64encode(b"a" * 9).decode(), 8)
        with self.assertRaises(policy.ProtocolError):
            policy.parse("x" * (policy.MAX_FRAME + 1))
        with self.assertRaises(policy.ProtocolError):
            policy.parse(json.dumps({"type": "ws_data", "id": RID, "kind": "text", "data": "/w=="}))

    def test_runtime_key_missing_and_rotation(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                policy.token_from_file(directory / "tunnel-token.txt")
            rotation.rotate(directory)
            old = policy.token_from_file(directory / "tunnel-token.txt")
            self.assertEqual(len(old), 64)
            rotation.rotate(directory)
            keys = json.loads((directory / "tunnel-keys.json").read_text())
            self.assertNotEqual(keys["active"], old)
            self.assertEqual(keys["previous"], old)
            rotation.rotate(directory, 0)
            self.assertNotIn("previous", json.loads((directory / "tunnel-keys.json").read_text()))

    def test_tls_validation_and_container_restrictions(self):
        self.assertTrue(connector.TLS.check_hostname)
        self.assertEqual(connector.TLS.verify_mode, ssl.CERT_REQUIRED)
        config = (ROOT / "home-assistant/config.yaml").read_text()
        for item in ["hassio_api: false", "docker_api: false", "full_access: false", "host_network: false", "host_pid: false", "read_only: true"]:
            self.assertIn(item, config)
        self.assertNotIn("homeassistant_config", config)
        docker = (ROOT / "home-assistant/Dockerfile").read_text()
        # Effective UID/capabilities and writable fresh storage are checked by
        # the network-isolated container CI step after its setup entrypoint.
        self.assertNotIn("COPY tunnel-token", docker)

    def test_runtime_checks_fail_closed(self):
        status = dict.fromkeys(('non_root', 'no_capabilities', 'no_ha_config', 'no_supervisor_token', 'no_docker_socket', 'secrets_readonly', 'key_private'), True)
        connector.verify_runtime(status)
        for name in status:
            with self.subTest(control=name), self.assertRaises(policy.ProtocolError):
                connector.verify_runtime({**status, name: False})

class FakeTunnel:
    def __init__(self): self.sent = []; self.closed = False
    async def send_json(self, value): self.sent.append(value)
    async def close(self): self.closed = True

class FakeContent:
    def __init__(self, blocks): self.blocks = blocks
    async def iter_chunked(self, size):
        for block in self.blocks:
            for start in range(0,len(block),size): yield block[start:start+size]

class Response:
    def __init__(self, status=200, blocks=None, headers=None):
        self.status = status; self.content = FakeContent(blocks or [b"ok"]); self.headers = headers or {"Content-Type": "text/plain"}
    async def __aenter__(self): return self
    async def __aexit__(self, *args): pass

class FakeLocal:
    def __init__(self, response=None, failure=None): self.response = response; self.failure = failure; self.calls = []
    def request(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if self.failure: raise self.failure
        return self.response

class ConnectorAsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_app_configuration_and_dashboard_settings_reconcile(self):
        with tempfile.TemporaryDirectory() as temporary:
            settings_path = Path(temporary) / "settings.json"
            settings_path.write_text(json.dumps({
                "homeassistant_url": "http://dashboard.example.test:8123",
                "app_option_url": "http://option.example.test:8123",
            }))
            with patch.object(service, "SETTINGS", settings_path), patch.dict("os.environ", {"HOMEASSISTANT_URL": "http://option.example.test:8123"}):
                self.assertEqual(service.ensure_settings(), "http://dashboard.example.test:8123")
            with patch.object(service, "SETTINGS", settings_path), patch.dict("os.environ", {"HOMEASSISTANT_URL": "http://new-option.example.test:8123"}):
                self.assertEqual(service.ensure_settings(), "http://new-option.example.test:8123")
                saved = json.loads(settings_path.read_text())
                self.assertEqual(saved["app_option_url"], "http://new-option.example.test:8123")

    def test_dashboard_metrics_token_is_generated_and_persisted_privately(self):
        with tempfile.TemporaryDirectory() as temporary:
            state_path = Path(temporary) / "metrics-token.txt"
            legacy_path = Path(temporary) / "legacy-metrics-token.txt"
            with patch.object(service, "METRICS_TOKEN_STATE", state_path), patch.object(service, "METRICS_TOKEN", legacy_path), patch.dict("os.environ", {"HOME_TUNNEL_METRICS_TOKEN": ""}):
                first = service.ensure_metrics_token()
                second = service.ensure_metrics_token()
            self.assertRegex(first, r"\A[0-9a-f]{64}\Z")
            self.assertEqual(second, first)
            self.assertEqual(state_path.read_text().strip(), first)

    async def test_dashboard_telemetry_exposes_recent_callers_without_session_lists(self):
        token = "a" * 64
        metrics_payload = {
            "status": "online", "healthy": True, "risk_status": "normal",
            "clients": [{"ip": "203.0.113.1"}], "authenticated_ips": 1,
            "caller_ips": [{"ip":"203.0.113.1", "status":"authenticated", "requests":4}],
            "recent_requests": [{"ip": "203.0.113.1", "method": "GET", "route": "/api/states/lamp", "status": 200, "url": "/private?token=secret"}],
        }
        metric_app = web.Application()
        async def read_metrics(request):
            self.assertEqual(request.headers.get("Authorization"), f"Bearer {token}")
            return web.json_response(metrics_payload)
        metric_app.router.add_get("/metrics", read_metrics)
        runner = web.AppRunner(metric_app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        class Request:
            pass
        try:
            with patch.object(service, "METRICS_URL", f"http://127.0.0.1:{port}/metrics"), patch.dict("os.environ", {"HOME_TUNNEL_METRICS_TOKEN": token}):
                response = await service.telemetry(Request())
            result = json.loads(response.text)
            self.assertTrue(result["available"])
            self.assertEqual(result["metrics"]["recent_requests"], [{"ip": "203.0.113.1", "method": "GET", "route": "/api/states/lamp", "status": 200}])
            self.assertEqual(result["metrics"]["caller_ips"], [{"ip":"203.0.113.1", "status":"authenticated", "requests":4}])
            self.assertNotIn("clients", result["metrics"])
            self.assertNotIn("authenticated_ips", result["metrics"])
        finally:
            await runner.cleanup()

    def test_dashboard_telemetry_keeps_recent_request_ip_but_strips_session_lists(self):
        result = service.sanitize_telemetry({
            "status": "online", "clients": [{"ip": "203.0.113.1"}],
            "authenticated_sessions": [{"ip": "203.0.113.2"}], "authenticated_ips": 2,
            "last_client_ip": "203.0.113.1",
            "recent_requests": [{"ip": "203.0.113.3", "url": "/private?q=secret", "method": "GET", "route": "/api/states/lamp", "status": 200}],
        })
        self.assertEqual(result["recent_requests"], [{"ip": "203.0.113.3", "method": "GET", "route": "/api/states/lamp", "status": 200}])
        self.assertFalse({"clients", "authenticated_sessions", "authenticated_ips", "last_client_ip"} & result.keys())

    async def test_ingress_settings_save_url_and_restart_connector(self):
        class Request:
            async def json(self):
                return {"homeassistant_url": "http://new-ha.example.test:8123/"}
        class Child:
            returncode = None
            def __init__(self): self.terminated = False
            def terminate(self): self.terminated = True
        with tempfile.TemporaryDirectory() as temporary:
            settings_path = Path(temporary) / "settings.json"
            child = Child()
            with patch.object(service, "SETTINGS", settings_path), patch.object(service, "child", child), patch.dict("os.environ", {"HOMEASSISTANT_URL": "http://legacy.example.test:8123"}):
                response = await service.update_settings(Request())
                self.assertEqual(response.status, 200)
                self.assertEqual(json.loads(response.text), {"homeassistant_url": "http://new-ha.example.test:8123", "restarting": True})
                self.assertTrue(child.terminated)
                self.assertEqual(json.loads(settings_path.read_text()), {
                    "homeassistant_url": "http://new-ha.example.test:8123",
                    "app_option_url": "http://legacy.example.test:8123",
                    "geolocation_enabled": False,
                    "app_option_geolocation": False,
                })
                class InvalidRequest:
                    async def json(self):
                        return {"homeassistant_url": "https://user:pass@ha.example.test/path"}
                with self.assertRaises(web.HTTPBadRequest):
                    await service.update_settings(InvalidRequest())
    async def test_large_model_streams_in_bounded_acknowledged_chunks(self):
        # A standalone fixture keeps tunnel tests independent of the 3D app.
        data = gzip.compress(random.Random(42).randbytes(5 * 1024 * 1024), mtime=0)
        class AcknowledgingTunnel(FakeTunnel):
            async def send_json(self, value):
                await super().send_json(value)
                if value['type']=='http_chunk':
                    await relay.dispatch(json.dumps({'type':'http_ack','id':RID,'sequence':value['sequence']}))
        tunnel = AcknowledgingTunnel()
        local = FakeLocal(Response(blocks=[data],headers={'Content-Type':'application/octet-stream','Content-Encoding':'gzip','Content-Length':str(len(data))}))
        relay = connector.Connector(tunnel,local)
        await relay.http(request(path='/local/floorplan3d/model-193.bin'))
        self.assertEqual(tunnel.sent[0]['type'],'http_start')
        self.assertEqual(tunnel.sent[0]['headers']['Content-Encoding'],'gzip')
        chunks=[base64.b64decode(x['body']) for x in tunnel.sent if x['type']=='http_chunk']
        self.assertTrue(all(len(x)<=policy.HTTP_CHUNK for x in chunks))
        self.assertEqual(b''.join(chunks),data)
        self.assertEqual(tunnel.sent[-1]['type'],'http_end')
        self.assertEqual(local.calls[0][1]['headers']['Accept-Encoding'],'gzip')
        self.assertFalse(relay.http_acks)

    async def test_live_stream_without_content_length_is_relayed_as_chunks(self):
        # An MJPEG camera stream (multipart/x-mixed-replace) carries no Content-Length and never ends;
        # it must be relayed chunk by chunk as frames arrive, not buffered until it fails with a 502.
        frames = [b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + bytes([i % 256]) * 2048 for i in range(4)]
        class AcknowledgingTunnel(FakeTunnel):
            async def send_json(self, value):
                await super().send_json(value)
                if value['type'] == 'http_chunk':
                    await relay.dispatch(json.dumps({'type':'http_ack','id':RID,'sequence':value['sequence']}))
        tunnel = AcknowledgingTunnel()
        local = FakeLocal(Response(blocks=frames, headers={'Content-Type':'multipart/x-mixed-replace; boundary=frame'}))
        relay = connector.Connector(tunnel, local)
        await relay.http(request(path='/api/camera_proxy_stream/camera.front'))
        self.assertEqual(tunnel.sent[0]['type'], 'http_start')
        self.assertTrue(tunnel.sent[0]['headers']['Content-Type'].startswith('multipart/x-mixed-replace'))
        chunks = [base64.b64decode(x['body']) for x in tunnel.sent if x['type'] == 'http_chunk']
        self.assertTrue(all(len(x) <= policy.HTTP_CHUNK for x in chunks))
        self.assertEqual(b''.join(chunks), b''.join(frames))
        self.assertEqual(tunnel.sent[-1]['type'], 'http_end')
        self.assertFalse(any(x['type'] == 'http_response' for x in tunnel.sent))
        # The request disables the session's overall timeout, so a long stream is not cut off.
        self.assertIsNone(local.calls[0][1]['timeout'].total)
        self.assertFalse(relay.http_acks)

    async def test_live_stream_is_not_capped_at_max_response(self):
        # A live stream keeps flowing past MAX_RESPONSE; only its idle read timeout bounds it.
        frames = [b"x" * 2048 for _ in range(8)]
        class AcknowledgingTunnel(FakeTunnel):
            async def send_json(self, value):
                await super().send_json(value)
                if value['type'] == 'http_chunk':
                    await relay.dispatch(json.dumps({'type':'http_ack','id':RID,'sequence':value['sequence']}))
        tunnel = AcknowledgingTunnel()
        local = FakeLocal(Response(blocks=frames, headers={'Content-Type':'text/event-stream'}))
        relay = connector.Connector(tunnel, local)
        with patch.object(connector, 'MAX_RESPONSE', 4096):
            await relay.http(request(path='/api/stream'))
        chunks = [base64.b64decode(x['body']) for x in tunnel.sent if x['type'] == 'http_chunk']
        self.assertEqual(b''.join(chunks), b''.join(frames))  # all 16 KB relayed despite the 4 KB cap
        self.assertEqual(tunnel.sent[-1]['type'], 'http_end')

    async def test_response_without_content_length_is_still_buffered(self):
        # A normal body of unknown length stays a single buffered response; only streaming content
        # types are relayed live, so ordinary responses are unchanged.
        local = FakeLocal(Response(blocks=[b"hello ", b"world"], headers={'Content-Type':'text/plain'}))
        tunnel = FakeTunnel()
        await connector.Connector(tunnel, local).http(request())
        self.assertEqual(tunnel.sent[0]['type'], 'http_response')
        self.assertEqual(base64.b64decode(tunnel.sent[0]['body']), b"hello world")

    async def test_visitor_address_reaches_home_assistant(self):
        # Off by default: Home Assistant refuses the header until it trusts this app.
        local = FakeLocal(Response())
        await connector.Connector(FakeTunnel(), local).http(request(client_ip="203.0.113.9"))
        self.assertNotIn("X-Forwarded-For", local.calls[0][1]["headers"])
        self.enterContext(patch.dict(connector.OPTIONS, {"forward_client_ip": True}))
        # HTTP: the relay's client_ip becomes X-Forwarded-For; without it, nothing is added.
        local = FakeLocal(Response())
        await connector.Connector(FakeTunnel(), local).http(request(client_ip="203.0.113.9", headers={"User-Agent": "phone"}))
        self.assertEqual(local.calls[0][1]["headers"], {"User-Agent": "phone", "X-Forwarded-For": "203.0.113.9"})
        local = FakeLocal(Response())
        await connector.Connector(FakeTunnel(), local).http(request())
        self.assertNotIn("X-Forwarded-For", local.calls[0][1]["headers"])
        # WebSocket: the same, so HA's websocket login sees the visitor too.
        seen = []
        class Socket:
            async def __aenter__(self): return self
            async def __aexit__(self, *args): pass
            def __aiter__(self): return self.frames()
            async def frames(self):
                return
                yield
        class Local:
            async def ws_connect(self, *args, **kwargs):
                seen.append(kwargs["headers"])
                return Socket()
        await connector.Connector(FakeTunnel(), Local()).websocket({"id": RID, "path": "/api/websocket", "headers": {}, "client_ip": "198.51.100.4"})
        self.assertEqual(seen, [{"X-Forwarded-For": "198.51.100.4"}])

    async def test_country_rule_denies_the_request_before_home_assistant(self):
        class FakeDB:
            def country(self, ip):
                return "RU" if ip == "203.0.113.7" else "PT"
        self.enterContext(patch.object(connector.GUARD, "policy", {"mode": "block", "codes": ["RU"], "travel": []}))
        self.enterContext(patch.object(connector.GUARD, "db", FakeDB()))
        # Blocked country: a 403 goes back at once and nothing reaches Home Assistant or spawns a job.
        tunnel, local = FakeTunnel(), FakeLocal(Response())
        relay = connector.Connector(tunnel, local)
        before = len(connector.METRICS.country_denials)
        await relay.dispatch(json.dumps(request(client_ip="203.0.113.7")))
        self.assertEqual(tunnel.sent, [{"type": "http_response", "id": RID, "status": 403, "headers": {}, "body": ""}])
        self.assertEqual(local.calls, [])
        self.assertFalse(relay.jobs)
        self.assertEqual(len(connector.METRICS.country_denials), before + 1)
        self.assertEqual(connector.METRICS.country_denials[-1]["country"], "RU")
        # Allowed country: not denied — it is forwarded (a job is spawned), so no 403 is sent.
        tunnel2 = FakeTunnel()
        relay2 = connector.Connector(tunnel2, FakeLocal(Response()))
        await relay2.dispatch(json.dumps(request(client_ip="198.51.100.2")))
        self.assertEqual(tunnel2.sent, [])
        self.assertEqual(len(relay2.jobs), 1)
        for _, task in list(relay2.jobs.values()):
            task.cancel()

    async def test_option_reaches_the_isolated_connector(self):
        # In the app the connector can't read /data/options.json, so OPTIONS lacks the option; the
        # service reads it and passes HOME_TUNNEL_FORWARD_CLIENT_IP when it starts the connector.
        self.enterContext(patch.dict(connector.OPTIONS, {}, clear=True))
        for value, expected in (("1", {"X-Forwarded-For": "203.0.113.9"}), ("0", {}), (None, {})):
            env = {"HOME_TUNNEL_FORWARD_CLIENT_IP": value} if value else {}
            with patch.dict("os.environ", env, clear=False):
                if value is None:
                    os.environ.pop("HOME_TUNNEL_FORWARD_CLIENT_IP", None)
                local = FakeLocal(Response())
                await connector.Connector(FakeTunnel(), local).http(request(client_ip="203.0.113.9"))
                self.assertEqual({k: v for k, v in local.calls[0][1]["headers"].items() if k == "X-Forwarded-For"}, expected, value)
        with tempfile.TemporaryDirectory() as temporary:
            options = Path(temporary) / "options.json"
            # In the app, start.sh passes the option in the environment; that wins over the file.
            options.write_text(json.dumps({"forward_client_ip": False}))
            for value, expected in (("1", True), ("0", False)):
                with patch.dict("os.environ", {"HOME_TUNNEL_FORWARD_CLIENT_IP": value}):
                    self.assertIs(service.forward_client_ip_option(options), expected, value)
            self.enterContext(patch.dict("os.environ", {}, clear=False))
            os.environ.pop("HOME_TUNNEL_FORWARD_CLIENT_IP", None)
            options.unlink()
            self.assertFalse(service.forward_client_ip_option(options), "missing file")
            options.write_text(json.dumps({"forward_client_ip": True}))
            self.assertTrue(service.forward_client_ip_option(options))
            for text in (json.dumps({"forward_client_ip": "true"}), json.dumps({}), "[]", "{"):
                options.write_text(text)
                self.assertFalse(service.forward_client_ip_option(options), text)

    async def test_gzip_expansion_is_bounded_and_truncation_aborts(self):
        class AcknowledgingTunnel(FakeTunnel):
            async def send_json(self,value):
                await super().send_json(value)
                if value['type']=='http_chunk': relay.http_acks[RID][1].set()
        for data,limit in [(gzip.compress(b'x'*20000),4096),(gzip.compress(b'hello')[:-3],policy.MAX_RESPONSE)]:
            tunnel=AcknowledgingTunnel();relay=connector.Connector(tunnel,FakeLocal(Response(blocks=[data],headers={'Content-Encoding':'gzip'})))
            with patch.object(connector,'MAX_RESPONSE',limit),self.assertLogs('amdeploy-tunnel',logging.WARNING):
                await relay.http(request())
            self.assertEqual(tunnel.sent[-1]['type'],'http_abort')
            self.assertFalse(relay.http_acks)
    async def test_session_requires_real_ha_auth_ok_and_cleans_up(self):
        for result_type in ("auth_ok","auth_invalid"):
            temporary = tempfile.TemporaryDirectory()
            self.addCleanup(temporary.cleanup)
            store = Metrics(history_path=Path(temporary.name) / "caller-ips.json"); observed = []
            class Socket:
                async def __aenter__(self): return self
                async def __aexit__(self,*args): pass
                def __aiter__(self): return self.frames()
                async def frames(self):
                    yield types.SimpleNamespace(type=aiohttp.WSMsgType.TEXT,data=json.dumps({"type":"auth_required"}))
                    observed.append(RID in store.sessions)
                    yield types.SimpleNamespace(type=aiohttp.WSMsgType.TEXT,data=json.dumps({"type":result_type}))
                    observed.append(RID in store.sessions)
            class Local:
                async def ws_connect(self,*args,**kwargs): return Socket()
            with patch.object(connector,"METRICS",store):
                await connector.Connector(FakeTunnel(),Local()).websocket({"id":RID,"path":"/api/websocket","headers":{},"client_ip":"203.0.113.1"})
            self.assertEqual(observed,[False,result_type=="auth_ok"])
            self.assertFalse(store.sessions)

    async def test_client_summary_deduplicates_expires_and_tracks_confirmed_sessions(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        store = Metrics(history_path=Path(temporary.name) / "caller-ips.json")
        event = {"ip":"203.0.113.1", "method":"GET", "route":"api", "status":200, "duration_ms":20, "request_bytes":0, "response_bytes":10}
        store.connected = True
        store.audit_ok = True
        store.update({"stats":{"requests":2,"response_bytes":20,"uptime_seconds":1},"events":[event,event]}, {}, now=100)
        self.assertEqual(store.snapshot(now=101)["unique_ips_15m"],1)
        self.assertEqual(store.snapshot(now=101)["clients"][0]["calls"],2)
        self.assertEqual(store.snapshot(now=101)["authenticated_ips"],0)
        store.authenticated(RID,event["ip"])
        store.authenticated("b"*32,event["ip"])
        self.assertEqual(store.snapshot(now=101)["authenticated_connections"],2)
        self.assertEqual(store.snapshot(now=101)["authenticated_ips"],1)
        store.closed(RID)
        self.assertEqual(store.snapshot(now=101)["authenticated_connections"],1)
        store.closed("b"*32)
        self.assertEqual(store.snapshot(now=101)["authenticated_ips"],0)
        self.assertEqual(store.snapshot(now=1001)["unique_ips_15m"],0)

    def test_caller_ip_history_persists_confirmed_login_and_can_be_cleared(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "caller-ips.json"
            store = Metrics(history_path=path)
            store.observe_ip("203.0.113.7", now=time.time())
            store.authenticated("session", "203.0.113.7")
            first = store.snapshot()["caller_ips"][0]
            self.assertEqual(first["status"], "authenticated")
            self.assertEqual(first["requests"], 1)
            self.assertTrue(path.exists())
            restored = Metrics(history_path=path)
            row = restored.snapshot()["caller_ips"][0]
            self.assertEqual(row["ip"], "203.0.113.7")
            self.assertEqual(row["status"], "authenticated")
            restored.clear_ip_history()
            self.assertEqual(restored.snapshot()["caller_ips"], [])
            self.assertTrue(restored.ip_history_ok)

    def test_caller_ip_history_expires_and_caps_records(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = Metrics(history_path=Path(temporary) / "caller-ips.json")
            store.ip_history = {
                "192.0.2.1": {"ip":"192.0.2.1", "first_seen":1, "last_seen":1, "authenticated_at":None, "requests":2},
                "192.0.2.2": {"ip":"192.0.2.2", "first_seen":100, "last_seen":100, "authenticated_at":None, "requests":1},
            }
            store.prune_ip_history(30 * 24 * 60 * 60 + 2)
            self.assertEqual(set(store.ip_history), {"192.0.2.2"})
            store.ip_history = {f"192.0.2.{i}": {"ip":f"192.0.2.{i}", "first_seen":i, "last_seen":i, "authenticated_at":None, "requests":0} for i in range(1, 5)}
            with patch("metrics.IP_HISTORY_LIMIT", 2):
                store.prune_ip_history(10)
            self.assertEqual(set(store.ip_history), {"192.0.2.3", "192.0.2.4"})
    async def test_private_metrics_requires_key_and_is_read_only(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        store = Metrics(history_path=Path(temporary.name) / "caller-ips.json")
        store.observe_ip("203.0.113.7")
        runner = web.AppRunner(application(store, "a"*64))
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        try:
            async with aiohttp.ClientSession() as session:
                url = f"http://127.0.0.1:{port}/metrics"
                for headers in [{}, {"Authorization":"Bearer wrong"}]:
                    async with session.get(url, headers=headers) as response:
                        self.assertEqual(response.status, 401)
                async with session.get(url, headers={"Authorization":"Bearer " + "a"*64}) as response:
                    self.assertEqual(response.status, 200)
                    data = await response.json()
                    self.assertEqual(data["status"], "offline")
                    self.assertNotIn("a"*64, json.dumps(data))
                async with session.post(url, headers={"Authorization":"Bearer " + "a"*64}) as response:
                    self.assertEqual(response.status, 405)
                async with session.post(f"http://127.0.0.1:{port}/ip-history/clear") as response:
                    self.assertEqual(response.status, 401)
                async with session.post(f"http://127.0.0.1:{port}/ip-history/clear", headers={"Authorization":"Bearer " + "a"*64}) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(await response.json(), {"cleared": True})
                self.assertEqual(store.snapshot()["caller_ips"], [])
                async with session.get(f"http://127.0.0.1:{port}/api/states") as response:
                    self.assertEqual(response.status, 404)
        finally:
            await runner.cleanup()

    async def test_metrics_staleness_rates_reset_and_bounded_history(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        store = Metrics(history_path=Path(temporary.name) / "caller-ips.json")
        event = {"ip":"203.0.113.1", "method":"GET", "route":"api", "status":200, "duration_ms":20, "request_bytes":0, "response_bytes":10}
        store.connected = True
        store.audit_ok = True
        store.public_checked(True, now=115)
        store.update({"stats":{"requests":100, "response_bytes":10240, "uptime_seconds":100}, "events":[event]*64}, {}, now=100)
        store.update({"stats":{"requests":130, "response_bytes":25600, "uptime_seconds":115, "forwarding_enabled":1}, "events":[]}, {}, now=115)
        data = store.snapshot(now=116)
        self.assertTrue(data["healthy"])
        self.assertEqual(data["requests_per_minute"], 120)
        self.assertEqual(data["http_kib_per_second"], 1)
        self.assertEqual(len(data["recent_requests"]), 20)
        self.assertEqual(store.snapshot(now=161)["status"], "stale")
        store.connected = False
        self.assertEqual(store.snapshot(now=116)["status"], "offline")
        store.update({"stats":{"requests":1, "response_bytes":10, "uptime_seconds":1}, "events":[]}, {}, now=130)
        self.assertEqual(store.request_rate, 0)

    async def test_telemetry_logs_only_validated_metadata(self):
        relay = connector.Connector(FakeTunnel(), None)
        message = {"type":"telemetry", "events":[{"ip":"203.0.113.7", "method":"POST", "route":"auth", "status":401, "duration_ms":35, "request_bytes":100, "response_bytes":20}],
            "stats":dict.fromkeys(("requests", "errors_4xx", "errors_5xx", "response_bytes", "active_http", "active_ws", "queued_http", "events_dropped", "uptime_seconds", "forwarding_enabled"), 0)}
        with self.assertLogs("amdeploy-tunnel", logging.INFO) as logs:
            await relay.dispatch(json.dumps(message))
        output = " ".join(logs.output)
        self.assertIn("203.0.113.7", output)
        self.assertIn("STATS", output)
        for field, value in [("route", "auth?token=SUPERSECRET"), ("ip", "203.0.113.7\\r\\nSUPERSECRET"), ("Authorization", "Bearer SUPERSECRET")]:
            poisoned = json.loads(json.dumps(message))
            poisoned["events"][0][field] = value
            with self.assertRaises(policy.ProtocolError):
                await relay.dispatch(json.dumps(poisoned))

    async def test_closed_browser_socket_does_not_disconnect_tunnel(self):
        class ClosedSocket(HomeSocket):
            async def send_str(self, data):
                raise ConnectionError("closed socket")
        tunnel = FakeTunnel()
        relay = connector.Connector(tunnel, HomeSockets(ClosedSocket()))
        await relay.dispatch(ws_open(RID))
        await until(lambda: RID in relay.sockets)
        await relay.dispatch(ws_data(RID, b"hello"))
        await until(lambda: not relay.jobs)
        self.assertNotIn(RID, relay.sockets)
        self.assertEqual([frame["type"] for frame in tunnel.sent], ["ws_ready", "ws_close"])
        self.assertFalse(tunnel.closed)
        await relay.dispatch(json.dumps({"type": "pong"}))

    async def test_stream_read_is_complete_and_bounded(self):
        self.assertEqual(await connector.bounded_read(FakeContent([b"a", b"bc"]), 3), b"abc")
        with self.assertRaises(policy.ProtocolError):
            await connector.bounded_read(FakeContent([b"abc", b"d"]), 3)

    async def test_redirects_and_upstream_failures_return_safe_errors(self):
        for local in [FakeLocal(Response(status=302, headers={"Location": "https://untrusted.example.test/"})), FakeLocal(failure=TimeoutError("Bearer SUPERSECRET password")), FakeLocal(failure=ConnectionError("secret")), FakeLocal(Response(blocks=[b"a" * (policy.MAX_HTTP + 1)]))]:
            tunnel = FakeTunnel(); relay = connector.Connector(tunnel, local)
            with self.assertLogs("amdeploy-tunnel", logging.WARNING) as logs:
                await relay.http(request())
            self.assertEqual(tunnel.sent[0]["status"], 502)
            self.assertNotIn("SUPERSECRET", " ".join(logs.output))
            self.assertNotIn("password", " ".join(logs.output))

    async def test_http_fixed_target_no_redirects_or_cookie_jar(self):
        local = FakeLocal(Response(blocks=[b"a", b"bc"]))
        tunnel = FakeTunnel()
        await connector.Connector(tunnel, local).http(request())
        args, kwargs = local.calls[0]
        self.assertEqual(args[1].host, URL(policy.LOCAL).host)
        self.assertEqual(args[1].port, URL(policy.LOCAL).port or (443 if URL(policy.LOCAL).scheme == "https" else 80))
        self.assertEqual(args[1].path, "/api/")
        self.assertFalse(kwargs["allow_redirects"])
        self.assertFalse(kwargs["auto_decompress"])
        self.assertEqual(base64.b64decode(tunnel.sent[0]["body"]), b"abc")

    async def test_completed_home_assistant_login_is_recorded_without_credentials(self):
        flow = "0123456789abcdef0123456789abcdef"
        agent = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
        def body(data): return base64.b64encode(json.dumps(data).encode()).decode()
        with tempfile.TemporaryDirectory() as temporary:
            metrics = Metrics(Path(temporary) / "ips.json", Path(temporary) / "traffic.json")
            with patch.object(connector, "METRICS", metrics):
                # Start: public client id only.
                local = FakeLocal(Response(blocks=[json.dumps({"type": "form", "flow_id": flow, "step_id": "init"}).encode()], headers={"Content-Type": "application/json"}))
                await connector.Connector(FakeTunnel(), local).http(request(method="POST", path="/auth/login_flow", client_ip="198.51.100.2",
                    headers={"user-agent": agent}, body=body({"client_id": "https://home-assistant.io/iOS", "handler": ["homeassistant", None]})))
                self.assertEqual(local.calls[0][1]["headers"]["Accept-Encoding"], "identity")
                # A wrong password answers another form: not a sign-in.
                local = FakeLocal(Response(blocks=[json.dumps({"type": "form", "flow_id": flow, "errors": {"base": "invalid_auth"}}).encode()]))
                await connector.Connector(FakeTunnel(), local).http(request(method="POST", path=f"/auth/login_flow/{flow}", client_ip="198.51.100.2",
                    headers={"user-agent": agent}, body=body({"username": "someone", "password": "SUPERSECRET"})))
                self.assertEqual(metrics.snapshot()["signins"], [])
                self.assertEqual(sum(row[7] for row in metrics.traffic), 0)
                # Success.
                local = FakeLocal(Response(blocks=[json.dumps({"type": "create_entry", "flow_id": flow, "result": "AUTHCODE"}).encode()]))
                await connector.Connector(FakeTunnel(), local).http(request(method="POST", path=f"/auth/login_flow/{flow}", client_ip="198.51.100.2",
                    headers={"user-agent": agent}, body=body({"username": "someone", "password": "SUPERSECRET"})))
                signins = metrics.snapshot()["signins"]
                self.assertEqual(len(signins), 1)
                self.assertEqual(sum(row[7] for row in metrics.traffic), 1)
                self.assertEqual((signins[0]["ip"], signins[0]["client"], signins[0]["device"]), ("198.51.100.2", "Home Assistant app (iOS)", "Safari · iPhone"))
                recorded = json.dumps(metrics.snapshot())
                for secret in ("SUPERSECRET", "someone", "AUTHCODE"):
                    self.assertNotIn(secret, recorded)
                # Token refreshes and GETs never count.
                local = FakeLocal(Response(blocks=[json.dumps({"type": "create_entry"}).encode()]))
                await connector.Connector(FakeTunnel(), local).http(request(method="POST", path="/auth/token", client_ip="203.0.113.9"))
                await connector.Connector(FakeTunnel(), local).http(request(method="GET", path=f"/auth/login_flow/{flow}", client_ip="203.0.113.9"))
                self.assertEqual(len(metrics.snapshot()["signins"]), 1)

    async def test_http_job_limit_and_duplicate_ids(self):
        tunnel = FakeTunnel(); relay = connector.Connector(tunnel, None)
        blocker = asyncio.create_task(asyncio.sleep(30))
        try:
            relay.jobs = {str(i): ("http", blocker) for i in range(8)}
            await relay.dispatch(json.dumps(request()))
            self.assertEqual(tunnel.sent[0]["status"], 503)
            relay.jobs = {RID: ("http", blocker)}
            with self.assertRaises(policy.ProtocolError):
                relay.spawn(request(), asyncio.sleep(0))
        finally:
            blocker.cancel(); await asyncio.gather(blocker, return_exceptions=True)

    async def test_message_burst_does_not_disconnect_transport(self):
        relay = connector.Connector(FakeTunnel(), None)
        for _ in range(2000): await relay.dispatch('{"type":"pong"}')
        self.assertFalse(relay.tunnel.closed)

    async def test_transport_disconnect_cancels_pending_work(self):
        class ClosedTunnel(FakeTunnel):
            def __aiter__(self): return self
            async def __anext__(self): raise StopAsyncIteration
        relay = connector.Connector(ClosedTunnel(), None)
        task = asyncio.create_task(asyncio.sleep(30))
        relay.jobs[RID] = ("http", task)
        await relay.run()
        self.assertTrue(task.cancelled())
        self.assertFalse(relay.sockets)

    async def test_redirect_trace_rejects_websocket_redirects(self):
        trace = connector.traces("local")
        with self.assertRaises(policy.ProtocolError):
            await trace.on_request_redirect[0](None, None, None)
        from yarl import URL
        for url in ["http://unconfigured.example.test:8123/", "http://different-ha.example.test:8123/", "https://different-ha.example.test:80/", "http://user@different-ha.example.test:80/"]:
            with self.assertRaises(policy.ProtocolError):
                await trace.on_request_start[0](None, None, types.SimpleNamespace(url=URL(url)))

    async def test_real_websocket_redirect_never_reaches_second_endpoint(self):
        redirected_hits = []
        app = web.Application()
        async def redirect(request):
            return web.Response(status=302, headers={"Location": "/unexpected"})
        async def unexpected(request):
            redirected_hits.append(1)
            return web.Response(text="should never be requested")
        app.router.add_get("/api/websocket", redirect)
        app.router.add_get("/unexpected", unexpected)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        trace = connector.traces("local")
        # Only the test fixture substitutes the HA destination with loopback.
        # Keep the production redirect rejection hook unchanged.
        trace.on_request_start.clear()
        try:
            async with aiohttp.ClientSession(trace_configs=[trace]) as session:
                with self.assertRaises(policy.ProtocolError):
                    await session.ws_connect(f"http://127.0.0.1:{port}/api/websocket")
            self.assertEqual(redirected_hits, [])
        finally:
            await runner.cleanup()


class GatedTunnel(FakeTunnel):
    """Takes frames like a transport whose peer stopped reading: a frame is handed over, then the
    send doesn't return until the gate opens."""
    def __init__(self):
        super().__init__(); self.gate = asyncio.Event()
    async def send_json(self, value):
        await super().send_json(value)
        await self.gate.wait()


def rid(number): return f"{number:032x}"


class SlowRelayTests(unittest.IsolatedAsyncioTestCase):
    """A send that is slow or fails ends one request or socket, never the tunnel."""
    def setUp(self):
        self.enterContext(patch.object(connector, "SEND_TIMEOUT", 0.05))
        logging.getLogger("amdeploy-tunnel").disabled = True
        self.addCleanup(setattr, logging.getLogger("amdeploy-tunnel"), "disabled", False)

    def blocked(self, local=None):
        """A connector whose transport is stuck on a data frame of another request."""
        tunnel = GatedTunnel()
        relay = connector.Connector(tunnel, local)
        relay.queue({"type": "blocker"})
        self.addAsyncCleanup(self.stop, relay)
        return tunnel, relay

    async def stop(self, relay):
        relay.stop_sending()
        relay.writer.cancel()
        await asyncio.gather(relay.writer, return_exceptions=True)

    async def finish(self, relay):
        await asyncio.gather(*[task for _, task in relay.jobs.values()], return_exceptions=True)

    async def drained(self, tunnel, relay):
        tunnel.gate.set()
        await asyncio.wait_for(relay.writer, 5)
        self.assertFalse(tunnel.closed)
        return tunnel.sent[1:]

    async def test_heartbeats_go_ahead_of_queued_page_data_and_do_not_pile_up(self):
        tunnel, relay = self.blocked()
        for number in range(3): relay.queue({"type": "http_response", "id": rid(number)})
        with patch.object(connector, "HEARTBEAT_INTERVAL", 0.01), patch.object(connector.METRICS, "audit_ok", True), \
                patch.object(connector.METRICS, "forwarding_ready", return_value=True):
            heartbeat = asyncio.create_task(relay.heartbeat())
            await asyncio.sleep(0.2)
            self.assertFalse(heartbeat.done())
            heartbeat.cancel()
        sent = await self.drained(tunnel, relay)
        self.assertEqual([frame["type"] for frame in sent], ["ping", "connector_ready"] + ["http_response"] * 3)
        self.assertEqual([frame["id"] for frame in sent[2:]], [rid(0), rid(1), rid(2)])

    async def test_late_final_reply_ends_only_that_request(self):
        tunnel, relay = self.blocked(FakeLocal(Response()))
        await relay.dispatch(json.dumps(request()))
        await self.finish(relay)
        self.assertFalse(relay.jobs)
        # The reply was never written, so the visitor gets one short error instead.
        sent = await self.drained(tunnel, relay)
        self.assertEqual([(frame["type"], frame["status"]) for frame in sent], [("http_response", 502)])

    async def test_reply_already_being_written_is_not_answered_twice(self):
        tunnel = GatedTunnel(); relay = connector.Connector(tunnel, FakeLocal(Response()))
        self.addAsyncCleanup(self.stop, relay)
        await relay.http(request())
        tunnel.gate.set()
        await asyncio.wait_for(relay.writer, 5)
        self.assertEqual([frame["status"] for frame in tunnel.sent], [200])
        self.assertFalse(tunnel.closed)

    async def test_no_abort_when_http_start_was_never_written(self):
        # Relays drop the tunnel on http_abort for a response that hasn't started.
        tunnel, relay = self.blocked(FakeLocal(Response(headers={"Content-Type": "text/event-stream"})))
        await relay.dispatch(json.dumps(request()))
        await self.finish(relay)
        sent = await self.drained(tunnel, relay)
        self.assertEqual([(frame["type"], frame.get("status")) for frame in sent], [("http_response", 502)])

    async def test_abort_follows_an_http_start_that_was_written(self):
        tunnel = GatedTunnel(); relay = connector.Connector(tunnel, FakeLocal(Response(headers={"Content-Type": "text/event-stream"})))
        self.addAsyncCleanup(self.stop, relay)
        await relay.http(request())
        tunnel.gate.set()
        await asyncio.wait_for(relay.writer, 5)
        self.assertEqual([frame["type"] for frame in tunnel.sent], ["http_start", "http_abort"])
        self.assertFalse(tunnel.closed)

    async def test_no_abort_after_http_end_was_written(self):
        # Relays also drop the tunnel on http_abort for a response that has ended.
        class EndStalls(FakeTunnel):
            async def send_json(self, value):
                await super().send_json(value)
                if value["type"] == "http_chunk": relay.http_acks[RID][1].set()
                if value["type"] == "http_end": await asyncio.sleep(0.2)
        tunnel = EndStalls(); relay = connector.Connector(tunnel, FakeLocal(Response(headers={"Content-Type": "text/event-stream"})))
        await relay.http(request())
        await asyncio.wait_for(relay.writer, 5)
        self.assertEqual([frame["type"] for frame in tunnel.sent], ["http_start", "http_chunk", "http_end"])
        self.assertFalse(tunnel.closed)

    async def test_refusals_never_hold_up_the_receive_loop(self):
        tunnel, relay = self.blocked()
        idle = asyncio.create_task(asyncio.sleep(30)); self.addCleanup(idle.cancel)
        relay.jobs = {str(number): ("http", idle) for number in range(connector.MAX_HTTP_JOBS)}
        started = time.monotonic()
        await relay.dispatch(json.dumps(request(id=rid(1))))
        with patch.object(connector.GUARD, "denied", return_value="RU"):
            await relay.dispatch(json.dumps(request(id=rid(2))))
        await relay.dispatch('{"type":"pong"}')
        self.assertLess(time.monotonic() - started, 0.04)
        with patch.object(connector, "MAX_NOTICES", 2):
            await relay.dispatch(json.dumps(request(id=rid(3))))  # bounded: this one is dropped
        sent = await self.drained(tunnel, relay)
        self.assertEqual([(frame["id"], frame["status"]) for frame in sent], [(rid(1), 503), (rid(2), 403)])

    def ws_local(self, frames):
        class Socket:
            async def __aenter__(self): return self
            async def __aexit__(self, *args): pass
            def __aiter__(self): return self.read()
            async def read(self):
                for data in frames: yield types.SimpleNamespace(type=aiohttp.WSMsgType.BINARY, data=data)
        class Local:
            async def ws_connect(self, *args, **kwargs): return Socket()
        return Local()

    async def test_late_ws_ready_closes_only_that_socket(self):
        tunnel, relay = self.blocked(self.ws_local([b"1"]))
        await relay.websocket({"id": RID, "path": "/api/websocket", "headers": {}})
        self.assertEqual([frame["type"] for frame in await self.drained(tunnel, relay)], ["ws_close"])
        self.assertFalse(relay.sockets)

    async def test_dropped_ws_data_closes_the_socket_and_leaves_no_gap(self):
        class StallsLater(GatedTunnel):
            async def send_json(self, value):
                self.sent.append(value)
                if value["type"] == "blocker": await self.gate.wait()
                elif value["type"] == "ws_data": relay.queue({"type": "blocker"})  # another request's data is next
        tunnel = StallsLater(); relay = connector.Connector(tunnel, self.ws_local([b"1", b"2", b"3"]))
        self.addAsyncCleanup(self.stop, relay)
        await relay.websocket({"id": RID, "path": "/api/websocket", "headers": {}})
        tunnel.gate.set()
        await asyncio.wait_for(relay.writer, 5)
        own = [(frame["type"], frame.get("data")) for frame in tunnel.sent if frame.get("id") == RID]
        self.assertEqual(own, [("ws_ready", None), ("ws_data", base64.b64encode(b"1").decode()), ("ws_close", None)])
        self.assertFalse(tunnel.closed)

    async def test_one_failed_send_is_not_a_broken_transport(self):
        class FailsOnce(FakeTunnel):
            async def send_json(self, value):
                if not self.sent:
                    self.sent.append(None)
                    raise ValueError("this frame only")
                await super().send_json(value)
        tunnel = FailsOnce(); relay = connector.Connector(tunnel, FakeLocal(Response()))
        await relay.http(request())
        await relay.http(request(id=rid(1)))
        self.assertEqual(tunnel.sent[-1]["status"], 200)
        self.assertFalse(tunnel.closed)

    async def test_http_start_that_could_not_be_written_gets_an_error_not_an_abort(self):
        class NoStart(FakeTunnel):
            async def send_json(self, value):
                if value["type"] == "http_start": raise ValueError("this frame only")
                await super().send_json(value)
        tunnel = NoStart()
        await connector.Connector(tunnel, FakeLocal(Response(headers={"Content-Type": "text/event-stream"}))).http(request())
        self.assertEqual([(frame["type"], frame.get("status")) for frame in tunnel.sent], [("http_response", 502)])
        self.assertFalse(tunnel.closed)

    async def test_unexpected_task_error_does_not_close_the_tunnel(self):
        async def fails(): raise RuntimeError("bug in one request")
        relay = connector.Connector(FakeTunnel(), None)
        relay.spawn(request(), fails())
        await asyncio.sleep(0.05)
        self.assertFalse(relay.jobs)
        self.assertFalse(relay.tunnel.closed)

    async def test_broken_transport_closes_the_tunnel_and_releases_waiting_requests(self):
        class Broken(FakeTunnel):
            async def send_json(self, value): raise aiohttp.ClientConnectionResetError("gone")
        tunnel = Broken(); relay = connector.Connector(tunnel, FakeLocal(Response()))
        await relay.http(request())
        await asyncio.sleep(0)
        self.assertTrue(tunnel.closed)
        with self.assertRaises(ConnectionError):
            await relay.send({"type": "ws_ready", "id": RID})
        self.assertFalse(relay.notices or relay.data)


class StalledSocketTests(unittest.IsolatedAsyncioTestCase):
    """The same over a real WebSocket whose other end stops reading."""
    BODY = 4 * 1024 * 1024  # more than the kernel buffers of a loopback connection hold

    def setUp(self):
        async def idle(self): await asyncio.sleep(3600)
        self.enterContext(patch.object(connector.Connector, "watch_public", idle))
        self.enterContext(patch.object(connector.METRICS, "audit_ok", True))
        self.enterContext(patch.object(connector.METRICS, "forwarding_ready", return_value=True))
        logging.getLogger("amdeploy-tunnel").disabled = True
        self.addCleanup(setattr, logging.getLogger("amdeploy-tunnel"), "disabled", False)

    async def tunnel(self, handler, local):
        """Connect a Connector, with connect()'s WebSocket settings, to a relay run by handler(ws)."""
        self.connections = 0
        async def accept(request):
            self.connections += 1
            ws = web.WebSocketResponse(max_msg_size=policy.MAX_FRAME, compress=False)
            await ws.prepare(request)
            self.server_transport = request.transport
            with contextlib.suppress(aiohttp.WSMessageTypeError):  # the connector closed at the end of the test
                await handler(ws)
            return ws
        app = web.Application(); app.router.add_get("/", accept)
        runner = web.AppRunner(app, shutdown_timeout=0.1); await runner.setup(); self.addAsyncCleanup(runner.cleanup)
        site = web.TCPSite(runner, "127.0.0.1", 0); await site.start()
        session = aiohttp.ClientSession(); self.addAsyncCleanup(session.close)
        ws = await session.ws_connect(f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}/", heartbeat=20,
                                      max_msg_size=policy.MAX_FRAME, compress=0, timeout=aiohttp.ClientWSTimeout(ws_receive=90, ws_close=0.2))
        relay = connector.Connector(ws, local)
        self.running = asyncio.create_task(relay.run())
        async def stop():
            self.running.cancel()
            await asyncio.gather(self.running, return_exceptions=True)
            await ws.close()
        self.addAsyncCleanup(stop)
        return relay

    def local(self):
        body = self.BODY
        class Socket:
            async def __aenter__(self): return self
            async def __aexit__(self, *args): pass
            def __aiter__(self): return self.read()
            async def read(self):
                for number in range(1000):
                    await asyncio.sleep(0.001)
                    yield types.SimpleNamespace(type=aiohttp.WSMsgType.BINARY, data=number.to_bytes(4, "big") + bytes(256 * 1024))
        class Local(FakeLocal):
            def request(self, *args, **kwargs): return Response(blocks=[bytes(body)])
            async def ws_connect(self, *args, **kwargs): return Socket()
        return Local()

    async def test_13_second_stall_keeps_the_tunnel(self):
        """Real limits throughout. The stall starts just before a ping is due, the longest silence it can cause."""
        received, stalled, resumed, answered = [], asyncio.Event(), asyncio.Event(), asyncio.Event()
        async def handler(ws):
            async def read():
                frame = json.loads((await ws.receive_str()))
                received.append(frame)
                if frame["type"] == "ping": await ws.send_json({"type": "pong"})
                if frame.get("id") == rid(99): answered.set()
                return frame
            while (await read())["type"] != "connector_ready": pass
            await asyncio.sleep(connector.HEARTBEAT_INTERVAL - 0.5)
            await ws.send_json({"type": "ws_open", "id": rid(50), "path": "/api/websocket", "headers": {}, "native_client": True})
            for number in range(6): await ws.send_json(request(id=rid(number)))
            stalled.set()
            await asyncio.sleep(13)
            resumed.set()
            received.append({"type": "resumed"})
            await ws.send_json(request(id=rid(99)))
            while True: await read()
        relay = await self.tunnel(handler, self.local())
        await asyncio.wait_for(stalled.wait(), 15)
        await asyncio.sleep(12)
        self.assertFalse(resumed.is_set())
        self.assertTrue(relay.writing, "the peer's stall must really block the transport")
        self.assertFalse(relay.jobs, "requests end after 10 s; the tunnel does not")
        await asyncio.wait_for(answered.wait(), 15)
        self.assertFalse(self.running.done())
        self.assertFalse(relay.tunnel.closed)
        self.assertEqual(self.connections, 1)
        after = received[[frame["type"] for frame in received].index("resumed") + 1:]
        # Every request got exactly one answer, and nothing the relay would reject.
        for number in range(6):
            self.assertEqual(len([frame for frame in after if frame.get("id") == rid(number)]), 1)
        self.assertFalse([frame for frame in after if frame["type"] == "http_abort"])
        self.assertEqual([frame["status"] for frame in after if frame.get("id") == rid(99)], [200])
        # The browser socket's data has no gap before its close.
        own = [frame for frame in after if frame.get("id") == rid(50)]
        self.assertEqual([own[0]["type"], own[-1]["type"]], ["ws_ready", "ws_close"])
        numbers = [int.from_bytes(base64.b64decode(frame["data"])[:4], "big") for frame in own[1:-1]]
        self.assertEqual(numbers, list(range(len(numbers))))
        self.assertIn("ping", [frame["type"] for frame in after])

    async def test_relay_that_never_answers_pings_is_dropped_at_the_pong_limit(self):
        # Page data blocks the transport, so the pong limit can't depend on a send finishing.
        async def handler(ws):
            for number in range(6): await ws.send_json(request(id=rid(number)))
            await asyncio.sleep(60)
        with patch.object(connector, "HEARTBEAT_INTERVAL", 0.1), patch.object(connector, "PONG_TIMEOUT", 1.5):
            started = time.monotonic()
            relay = await self.tunnel(handler, self.local())
            await asyncio.sleep(1)
            self.assertTrue(relay.writing)
            self.assertFalse(self.running.done())
            await asyncio.wait_for(asyncio.shield(self.running), 5)
        self.assertGreater(time.monotonic() - started, 1.4)
        self.assertFalse(relay.jobs)

    async def test_broken_connection_ends_the_tunnel_at_once(self):
        async def handler(ws):
            for number in range(6): await ws.send_json(request(id=rid(number)))
            await asyncio.sleep(0.5)
            self.server_transport.abort()
            await asyncio.sleep(60)
        relay = await self.tunnel(handler, self.local())
        with contextlib.suppress(policy.ProtocolError):  # an error frame or a plain end, depending on the platform
            await asyncio.wait_for(asyncio.shield(self.running), 5)
        self.assertTrue(self.running.done())
        self.assertFalse(relay.jobs)

    async def test_protocol_violation_and_audit_failure_still_end_the_tunnel(self):
        async def invalid(ws):
            await ws.send_str('{"type":"unknown"}')
            await asyncio.sleep(60)
        await self.tunnel(invalid, None)
        with self.assertRaises(policy.ProtocolError):
            await asyncio.wait_for(asyncio.shield(self.running), 5)
        async def silent(ws): await asyncio.sleep(60)
        with patch.object(connector, "HEARTBEAT_INTERVAL", 0.05), patch.object(connector.METRICS, "audit_ok", False):
            await self.tunnel(silent, None)
            await asyncio.wait_for(asyncio.shield(self.running), 5)


def ws_open(number): return json.dumps({"type": "ws_open", "id": number, "path": "/api/websocket", "headers": {}, "native_client": True})
def ws_data(number, data, kind="text"): return json.dumps({"type": "ws_data", "id": number, "kind": kind, "data": base64.b64encode(data).decode()})
def ws_close(number): return json.dumps({"type": "ws_close", "id": number})


async def until(condition, timeout=5):
    async with asyncio.timeout(timeout):
        while not condition(): await asyncio.sleep(0.002)


class HomeSocket:
    """A Home Assistant WebSocket whose sends and close finish only while their gate is open."""
    def __init__(self, sends=True, closes=True):
        self.sends, self.closes, self.closed = asyncio.Event(), asyncio.Event(), asyncio.Event()
        if sends: self.sends.set()
        if closes: self.closes.set()
        self.got, self.close_calls = [], 0
    async def __aenter__(self): return self
    async def __aexit__(self, *args): await self.close()
    async def send(self, data):
        await self.sends.wait()
        self.got.append(data)
    send_str = send_bytes = send
    async def close(self):
        self.close_calls += 1
        await self.closes.wait()
        if not self.closed.is_set(): self.got.append("close")
        self.closed.set()
    def __aiter__(self): return self
    async def __anext__(self):
        await self.closed.wait()
        raise StopAsyncIteration


class HomeSockets:
    """Hands out the given sockets, then normal ones; None never finishes connecting."""
    def __init__(self, *sockets): self.sockets, self.opened = list(sockets), []
    async def ws_connect(self, *args, **kwargs):
        socket = self.sockets.pop(0) if self.sockets else HomeSocket()
        self.opened.append(socket)
        if socket is None: await asyncio.sleep(3600)
        return socket
    def request(self, *args, **kwargs): return Response()


class SlowHomeAssistantReceiveLoopTests(unittest.IsolatedAsyncioTestCase):
    """The original defect, with the real time limits."""
    async def check(self, slow, stall):
        tunnel, other = FakeTunnel(), HomeSocket()
        relay = connector.Connector(tunnel, HomeSockets(slow, other))
        for number in (1, 2):
            await relay.dispatch(ws_open(rid(number)))
            await until(lambda: rid(number) in relay.sockets)
        event = asyncio.Event()
        relay.http_acks[rid(4)] = (0, event)
        relay.last_pong = 0
        try:
            async with asyncio.timeout(2):
                await relay.dispatch(stall)
                await asyncio.sleep(0.02)  # the send or close is now stuck
                await relay.dispatch('{"type":"pong"}')
                await relay.dispatch(json.dumps({"type": "http_ack", "id": rid(4), "sequence": 0}))
                await relay.dispatch(json.dumps(request(id=rid(3))))
                await relay.dispatch(ws_data(rid(2), b"hi"))
                await until(lambda: other.got == ["hi"] and any(frame.get("id") == rid(3) for frame in tunnel.sent))
            self.assertTrue(event.is_set())
            self.assertGreater(relay.last_pong, 0)
            self.assertFalse(tunnel.closed)
            self.assertIn(rid(1), relay.jobs, "the slow socket must really still be stuck")
        finally:
            jobs = [task for _, task in relay.jobs.values()]
            slow.sends.set(); slow.closes.set()
            for job in jobs: job.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)

    async def test_a_send_that_never_finishes_holds_up_nothing_else(self):
        await self.check(HomeSocket(sends=False), ws_data(rid(1), b"stuck"))

    async def test_a_close_that_never_finishes_holds_up_nothing_else(self):
        await self.check(HomeSocket(closes=False), ws_close(rid(1)))


class LocalQueueTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.multiple(connector, LOCAL_SEND_TIMEOUT=0.2, LOCAL_CLOSE_TIMEOUT=0.2))
        self.tasks = set()

    async def start(self, *sockets):
        """A connector with these sockets open as rid(0), rid(1), ..."""
        self.tasks = asyncio.all_tasks()
        self.tunnel = FakeTunnel()
        relay = connector.Connector(self.tunnel, HomeSockets(*sockets))
        for number in range(len(sockets)):
            await relay.dispatch(ws_open(rid(number)))
            await until(lambda: rid(number) in relay.sockets)
        return relay

    def closes(self): return [frame["id"] for frame in self.tunnel.sent if frame["type"] == "ws_close"]

    async def assert_clean(self, relay):
        """Nothing is left once every job ended: no task, socket or counted byte."""
        await until(lambda: not relay.jobs)
        await until(lambda: asyncio.all_tasks() <= self.tasks)
        self.assertFalse(relay.sockets or relay.closing)
        self.assertEqual(relay.local_queued, 0)
        self.assertFalse(self.tunnel.closed)

    async def test_messages_keep_their_order_and_the_close_comes_last(self):
        slow = HomeSocket(sends=False)
        relay = await self.start(slow)
        for data, kind in ((b"1", "text"), (b"\xff", "binary"), ("\u00e9".encode(), "text"), (b"", "binary")):
            await relay.dispatch(ws_data(rid(0), data, kind))
        await relay.dispatch(ws_close(rid(0)))
        await relay.dispatch(ws_data(rid(0), b"late"))
        await relay.dispatch(ws_close(rid(0)))
        await asyncio.sleep(0.02)
        self.assertEqual((slow.got, slow.close_calls), ([], 0))
        slow.sends.set()
        await self.assert_clean(relay)
        self.assertEqual(slow.got, ["1", b"\xff", "\u00e9", b"", "close"])
        self.assertEqual(self.closes(), [rid(0)])

    async def test_one_socket_over_its_limit_ends_alone(self):
        slow, other = HomeSocket(sends=False), HomeSocket()
        relay = await self.start(slow, other)
        with patch.object(connector, "LOCAL_QUEUE_LIMIT", 1024), self.assertLogs(connector.LOG, logging.INFO) as logs:
            for _ in range(4): await relay.dispatch(ws_data(rid(0), b""))  # empty messages count as 256 bytes
            self.assertEqual(relay.local_queued, 1024)
            self.assertIn(rid(0), relay.sockets)
            await relay.dispatch(ws_data(rid(0), b"SENTINEL"))
            self.assertEqual(relay.local_queued, 0, "freed at once")
            await until(lambda: rid(0) not in relay.jobs)
        self.assertNotIn("SENTINEL", "".join(logs.output))
        self.assertEqual(self.closes(), [rid(0)])
        await relay.dispatch(ws_data(rid(1), b"fine"))
        await until(lambda: other.got == ["fine"])
        await relay.dispatch(ws_close(rid(1)))
        await self.assert_clean(relay)

    async def test_the_largest_message_is_accepted_on_an_idle_socket_and_the_largest_queue_makes_room(self):
        sockets = [HomeSocket(sends=False) for _ in range(4)]
        relay = await self.start(*sockets)
        largest = bytes(policy.MAX_WS)
        for number, count in ((0, 2), (1, 1)):
            for _ in range(count): await relay.dispatch(ws_data(rid(number), largest, "binary"))
        await relay.dispatch(ws_data(rid(2), bytes(connector.LOCAL_QUEUE_TOTAL - 3 * policy.MAX_WS), "binary"))
        self.assertEqual(relay.local_queued, connector.LOCAL_QUEUE_TOTAL)
        await relay.dispatch(ws_data(rid(3), largest, "binary"))
        self.assertEqual(set(relay.sockets), {rid(1), rid(2), rid(3)})
        self.assertLessEqual(relay.local_queued, connector.LOCAL_QUEUE_TOTAL)
        for socket in sockets: socket.sends.set()
        await until(lambda: sockets[3].got == [largest] and relay.local_queued == 0)
        self.assertEqual(self.closes(), [rid(0)])
        for number in (1, 2, 3): await relay.dispatch(ws_close(rid(number)))
        await self.assert_clean(relay)

    async def test_a_failed_or_late_send_ends_only_that_session(self):
        class Fails(HomeSocket):
            async def send_str(self, data): raise RuntimeError("SENTINEL")
        for bad in (Fails(), HomeSocket(sends=False), HomeSocket(sends=False, closes=False)):
            with self.subTest(bad=type(bad).__name__), self.assertLogs(connector.LOG, logging.INFO) as logs:
                other = HomeSocket()
                relay = await self.start(bad, other)
                for _ in range(3): await relay.dispatch(ws_data(rid(0), b"PAYLOAD"))
                await until(lambda: rid(0) not in relay.jobs)
                self.assertEqual(self.closes(), [rid(0)])
                await relay.dispatch(ws_data(rid(1), b"fine"))
                await until(lambda: other.got == ["fine"])
                await relay.dispatch(ws_close(rid(1)))
                await self.assert_clean(relay)
                self.assertEqual(self.closes(), [rid(0), rid(1)])
                self.assertEqual({record.getMessage() for record in logs.records} - {"Browser socket did not close in time"},
                                 {"Browser socket unavailable; closing only its session"})

    async def test_a_reload_is_not_refused_while_old_sockets_close(self):
        for old in ([HomeSocket(closes=False) for _ in range(8)], [HomeSocket(sends=False) for _ in range(8)]):
            relay = await self.start(*old)
            await relay.dispatch(ws_open(rid(50)))
            self.assertEqual(self.closes(), [rid(50)], "eight open sockets are still the limit")
            for number in range(8):
                await relay.dispatch(ws_data(rid(number), b"x"))
                await relay.dispatch(ws_close(rid(number)))
            for number in range(100, 108): await relay.dispatch(ws_open(rid(number)))
            await until(lambda: len(relay.sockets) == 8)
            self.assertEqual(set(relay.sockets), {rid(number) for number in range(100, 108)})
            for number in range(100, 108): await relay.dispatch(ws_close(rid(number)))
            await self.assert_clean(relay)
            self.assertEqual(len(self.closes()), 17)

    async def test_open_and_close_cycles_stay_bounded(self):
        with patch.object(connector, "LOCAL_SEND_TIMEOUT", 30):  # nothing may depend on time running out
            relay = await self.start()
            relay.local.sockets = [HomeSocket(closes=False) for _ in range(100)]
            most = 0
            for number in range(100):
                await relay.dispatch(ws_open(rid(number)))
                await until(lambda: rid(number) in relay.sockets)
                await relay.dispatch(ws_close(rid(number)))
                most = max(most, len(relay.jobs))
            self.assertLessEqual(most, connector.MAX_CLOSING + connector.MAX_WEBSOCKETS)
            # Without ever letting another task run, and for sockets that never connect.
            relay.local.sockets = [None] * 100
            for number in range(200, 300):
                await relay.dispatch(ws_open(rid(number)))
                await relay.dispatch(ws_close(rid(number)))
            self.assertLessEqual(len(relay.jobs), connector.MAX_SESSIONS)
            for socket in relay.local.opened:
                if socket: socket.closes.set()
            await self.assert_clean(relay)

    async def test_a_browser_that_leaves_while_connecting_frees_its_place(self):
        relay = await self.start()
        relay.local.sockets = [None] * 8
        for number in range(8): await relay.dispatch(ws_open(rid(number)))
        await until(lambda: len(relay.local.opened) == 8)
        for number in range(8): await relay.dispatch(ws_close(rid(number)))
        await relay.dispatch(ws_open(rid(9)))
        await until(lambda: list(relay.sockets) == [rid(9)])
        await relay.dispatch(ws_close(rid(9)))
        await self.assert_clean(relay)

    async def test_losing_the_tunnel_leaves_nothing_behind(self):
        sockets = [HomeSocket(sends=False, closes=False), HomeSocket(sends=False), HomeSocket(closes=False), HomeSocket()]
        relay = await self.start(*sockets)
        for number in range(4): await relay.dispatch(ws_data(rid(number), b"x"))
        for number in (0, 2): await relay.dispatch(ws_close(rid(number)))
        self.assertGreater(relay.local_queued, 0)
        class Ended:
            def __aiter__(self): return self
            async def __anext__(self): raise StopAsyncIteration
            async def close(self): pass
        relay.tunnel = Ended()
        await asyncio.wait_for(relay.run(), 5)
        await self.assert_clean(relay)

    async def test_malformed_data_still_drops_the_tunnel(self):
        relay = await self.start(HomeSocket())
        good = json.loads(ws_data(rid(0), b"x"))
        for change in ({"data": "%%%"}, {"data": base64.b64encode(b"\xff").decode()}, {"kind": "other"},
                       {"data": base64.b64encode(bytes(policy.MAX_WS + 1)).decode()}):
            with self.subTest(change=str(change)[:40]), self.assertRaises(policy.ProtocolError):
                await relay.dispatch(json.dumps({**good, **change}))
        await relay.dispatch(ws_close(rid(0)))
        await self.assert_clean(relay)


class StalledHomeAssistantTests(unittest.IsolatedAsyncioTestCase):
    """The same over real WebSockets to a server with one handler that never reads."""
    async def asyncSetUp(self):
        self.got, self.gone, self.sockets = [], asyncio.Event(), []
        async def stuck(request):
            ws = web.WebSocketResponse(max_msg_size=policy.MAX_WS); await ws.prepare(request)
            request.transport.pause_reading()
            await asyncio.sleep(3600)
        async def echo(request):
            ws = web.WebSocketResponse(max_msg_size=policy.MAX_WS); await ws.prepare(request)
            async for message in ws:
                self.got.append(message.data)
                await ws.send_str("echo")
            self.got.append(ws.close_code)
            self.gone.set()
            return ws
        app = web.Application(); app.router.add_get("/stuck", stuck); app.router.add_get("/echo", echo)
        runner = web.AppRunner(app, shutdown_timeout=0.1); await runner.setup(); self.addAsyncCleanup(runner.cleanup)
        site = web.TCPSite(runner, "127.0.0.1", 0); await site.start()
        self.session = aiohttp.ClientSession(); self.addAsyncCleanup(self.session.close)
        base, tests, routes = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}", self, ["/stuck", "/echo"]
        class Local:
            async def ws_connect(self, url, **options):
                tests.sockets.append(await tests.session.ws_connect(base + routes.pop(0), **options))
                return tests.sockets[-1]
        self.tunnel = FakeTunnel()
        self.relay = connector.Connector(self.tunnel, Local())
        for number in (0, 1):
            await self.relay.dispatch(ws_open(rid(number)))
            await until(lambda: rid(number) in self.relay.sockets)

    async def fill(self):
        """Queue until the connection really is stuck."""
        self.transport = self.sockets[0]._writer.transport
        for _ in range(100):  # how much the kernel takes first depends on the platform
            await self.relay.dispatch(ws_data(rid(0), bytes(1024 * 1024), "binary"))
            await asyncio.sleep(0.02)
            if self.transport.get_write_buffer_size() and self.relay.local_queued > 1024 * 1024: break
        await asyncio.sleep(0.1)
        self.assertGreater(self.transport.get_write_buffer_size(), 0)
        self.assertGreater(self.relay.local_queued, 1024 * 1024)

    async def check_cut(self):
        """The stuck connection is gone, not left waiting to flush, while the other one still works."""
        await until(lambda: rid(0) not in self.relay.jobs)
        self.assertTrue(self.sockets[0].closed)
        await until(lambda: self.transport.get_extra_info("socket").fileno() == -1)
        self.assertEqual(len(self.session.connector._acquired), 1)
        self.assertEqual([frame["id"] for frame in self.tunnel.sent if frame["type"] == "ws_close"], [rid(0)])
        for data in (b"1", b"2"): await self.relay.dispatch(ws_data(rid(1), data))
        await self.relay.dispatch(ws_close(rid(1)))
        await asyncio.wait_for(self.gone.wait(), 5)
        self.assertEqual(self.got, ["1", "2", 1000], "a normal close, after the data")
        await until(lambda: not self.relay.jobs)
        self.assertFalse(self.session.connector._acquired)
        self.assertFalse(self.tunnel.closed)

    async def test_a_stuck_send_is_cut(self):
        with patch.object(connector, "LOCAL_SEND_TIMEOUT", 0.6):
            await self.fill()
            await self.check_cut()

    async def test_a_stuck_close_is_cut(self):
        with patch.object(connector, "LOCAL_SEND_TIMEOUT", 0.8):
            await self.fill()
            await self.relay.dispatch(ws_close(rid(0)))
            await self.check_cut()

    async def test_losing_the_tunnel_does_not_wait_for_a_stuck_socket(self):
        await self.fill()
        self.relay.stop_sending()
        jobs = [task for _, task in self.relay.jobs.values()]
        for job in jobs: job.cancel()
        await asyncio.wait_for(asyncio.gather(*jobs, return_exceptions=True), 2)
        await until(lambda: self.transport.get_extra_info("socket").fileno() == -1)
        self.assertEqual(self.relay.local_queued, 0)


if __name__ == "__main__": unittest.main(verbosity=2)
