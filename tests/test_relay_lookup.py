"""The relay stays reachable at its last known address while its name lookup fails or is wrong.

A stand-in relay serves the real protocol over TLS on loopback, under a host name only the patched
lookup knows. These tests run the production connect(), public check and relay_request() against it."""
import asyncio
import base64
import json
import logging
import os
from pathlib import Path
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "home-assistant" / "connector")]
import aiohttp
from aiohttp import web
import connector
import policy
import relaydns
import service
from metrics import Metrics

HOST = "relay.example.test"
KEY = "c" * 64
STATS = {"requests": 0, "errors_4xx": 0, "errors_5xx": 0, "response_bytes": 0, "active_http": 0, "active_ws": 0,
         "queued_http": 0, "events_dropped": 0, "uptime_seconds": 1, "forwarding_enabled": 1}
# Every logger the app defines, read from its source so a new one is covered too; root is there for
# direct logging.warning() calls.
APP_LOGGERS = {"root"}.union(*(re.findall(r'getLogger\("([^"]+)"\)', path.read_text(encoding="utf-8"))
                               for path in (ROOT / "home-assistant" / "connector").glob("*.py")))


def app_output(logs):
    """What the app itself logged, tracebacks included, out of everything assertLogs() captured.

    The stand-in relay runs in the same event loop, so asyncio and aiohttp log its errors as well. Those
    tracebacks differ per system (on Linux one names asyncio's _accept_connection2) and say nothing
    about the app."""
    return "\n".join(line for record, line in zip(logs.records, logs.output, strict=True) if record.name in APP_LOGGERS)


def find_openssl():
    found = shutil.which("openssl")
    if not found and shutil.which("git"):  # Git for Windows ships one
        bundled = Path(shutil.which("git")).resolve().parents[1] / "usr" / "bin" / "openssl.exe"
        found = str(bundled) if bundled.exists() else None
    return found


def make_certificate(directory, name, days=2, issuer="Home Tunnel test", stem=None):
    """A throwaway self-signed certificate; no key is ever kept in the repository."""
    openssl = find_openssl()
    if not openssl:
        if os.environ.get("CI"):
            raise AssertionError("openssl is required to test certificate validation")
        raise unittest.SkipTest("openssl is not installed")
    config, cert, key = (Path(directory) / f"{stem or name}.{suffix}" for suffix in ("cnf", "crt", "key"))
    config.write_text("[req]\ndistinguished_name=dn\nx509_extensions=ext\nprompt=no\n[dn]\nCN="
                      f"{issuer}\n[ext]\n"
                      f"subjectAltName=DNS:{name}\nbasicConstraints=critical,CA:TRUE\n"
                      "keyUsage=critical,digitalSignature,keyCertSign\nsubjectKeyIdentifier=hash\n")
    subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", str(days), "-config", str(config),
                    "-keyout", str(key), "-out", str(cert)], check=True, capture_output=True, timeout=60)
    return cert, key


class Lookups:
    """Stands in for the system resolver, below everything the app does with names."""
    def __init__(self):
        self.mode, self.calls, self.address = "ok", 0, "127.0.0.1"
        self.release = asyncio.Event()

    async def resolve(self, resolver, host, port=0, family=socket.AF_INET):
        if host != HOST:
            raise AssertionError("only the relay's name may be looked up here")
        self.calls += 1
        if self.mode == "hang":
            await self.release.wait()
        elif self.mode == "fail":
            raise socket.gaierror(socket.EAI_NONAME, "sentinel-exception-text")
        return [{"hostname": host, "host": self.address, "port": port, "family": socket.AF_INET, "proto": 0, "flags": 0}]


class Relay:
    """Enough of the IIS relay: the connector socket, public requests through it, and /_pair.ashx."""
    def __init__(self):
        self.socket, self.connects, self.probes, self.keys = None, 0, 0, []
        self.waiting = {}

    async def connect(self, request):
        self.keys.append(request.headers.get("Authorization"))
        self.connects += 1
        socket_ = self.socket = web.WebSocketResponse()
        await socket_.prepare(request)
        await socket_.send_json({"type": "telemetry", "events": [], "stats": STATS})
        async for frame in socket_:
            message = json.loads(frame.data)
            if message["type"] == "ping":
                await socket_.send_json({"type": "pong"})
            elif message["type"] == "http_response":
                self.waiting.pop(message["id"]).set_result(message)
        return socket_

    async def public(self, request):
        self.probes += 1
        if self.socket is None or self.socket.closed:
            return web.Response(status=503)
        rid = os.urandom(16).hex()
        answer = self.waiting[rid] = asyncio.get_running_loop().create_future()
        await self.socket.send_json({"type": "http", "id": rid, "method": "GET", "path": request.raw_path, "headers": {}, "body": ""})
        message = await answer
        return web.Response(status=message["status"], body=base64.b64decode(message["body"]))

    async def pair(self, request):
        self.keys.append(request.headers.get("Authorization"))
        return web.json_response({"action": request.query["action"], "version": "0.5.9"})

    def app(self):
        app = web.Application()
        app.router.add_get("/_connect.ashx", self.connect)
        app.router.add_post("/_pair.ashx", self.pair)
        app.router.add_get("/", self.public)
        return app


class OldServer(Relay):
    """The relay's previous host: still up, with a valid certificate for the name."""
    status = 404

    async def connect(self, request):
        self.connects += 1
        return web.Response(status=self.status, text="sentinel page")

    async def public(self, request):
        self.probes += 1
        return web.Response(status=self.status, text="sentinel page")

    async def pair(self, request):
        return web.Response(status=self.status, text="sentinel page")


class SilentServer(OldServer):
    """Accepts the connector's socket but never answers on it."""
    async def connect(self, request):
        self.connects += 1
        socket_ = web.WebSocketResponse()
        await socket_.prepare(request)
        await socket_.receive()
        await socket_.close()
        return socket_


async def until(condition, timeout=10):
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.01)


class RelayTestCase(unittest.IsolatedAsyncioTestCase):
    """The stand-in relay and the patches around it; other test files build on this too."""
    @classmethod
    def setUpClass(cls):
        cls.certificates = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.certificates.cleanup)
        cls.good = make_certificate(cls.certificates.name, HOST)
        cls.other = make_certificate(cls.certificates.name, "other.example.test")

    def use(self, *patches):
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

    async def serve(self, handler, tls=None, address="127.0.0.1", port=0):
        runner = web.AppRunner(handler, access_log=None, shutdown_timeout=0.1)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        site = web.TCPSite(runner, address, port, ssl_context=tls)
        await site.start()
        return site._server.sockets[0].getsockname()[1]

    @staticmethod
    def server_tls(certificate):
        server = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        server.load_cert_chain(*certificate)
        return server

    async def lookups_go_to(self, server, certificate=None):
        """From now on the relay's name leads to `server`, on another address and the same port."""
        try:
            await self.serve(server.app(), self.server_tls(certificate or self.good), "127.0.0.2", self.port)
        except OSError:
            self.skipTest("this system has no second loopback address")
        self.lookups.address = "127.0.0.2"
        return server

    async def start_relay(self, certificate=None, trusted=None):
        """Serve `certificate`; the app trusts `trusted` (both default to the relay's own)."""
        self.relay = Relay()
        self.port = await self.serve(self.relay.app(), self.server_tls(certificate or self.good))
        home = web.Application()

        async def page(request):
            return web.Response(text="home")
        home.router.add_get("/", page)
        local = f"http://127.0.0.1:{await self.serve(home)}"

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.state = Path(directory.name)
        token = self.state / "tunnel-token.txt"
        token.write_text(KEY + "\n")
        self.connection = {"public_url": f"https://{HOST}:{self.port}"}
        self.trusted = str((trusted or self.good)[0])
        tls = ssl.create_default_context(cafile=self.trusted)
        tls.verify_flags |= ssl.VERIFY_X509_STRICT  # the default from Python 3.13, which the app image runs
        self.lookups = Lookups()
        lookups = self.lookups
        self.metrics = Metrics(self.state / "ips.json", self.state / "traffic.json")
        self.use(
            patch.object(aiohttp.ThreadedResolver, "resolve", lambda *args, **kwargs: lookups.resolve(*args, **kwargs)),
            patch.object(relaydns, "RESOLVER", relaydns.RelayResolver()),
            patch.object(relaydns, "ADDRESS_PATH", self.state / "relay-address.json"),
            patch("aiohttp.connector._SSL_CONTEXT_VERIFIED", tls),
            patch.multiple(connector, TLS=tls, METRICS=self.metrics, TOKEN_PATH=token, STATUS_PATH=self.state / "status.json",
                           AUDIT=type("Audit", (), {"write": lambda self, value: None})(), LOCAL=local,
                           REMOTE=f"wss://{HOST}:{self.port}/_connect.ashx", ORIGIN=f"https://{HOST}:{self.port}",
                           PUBLIC_CHECK_START_DELAY=0.05, PUBLIC_CHECK_INTERVAL=0.05, HEARTBEAT_INTERVAL=0.05),
            patch.object(policy, "LOCAL", local),
            patch.object(service, "TOKEN", token))

    async def tunnel(self):
        task = asyncio.create_task(connector.connect())

        async def stop():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self.addAsyncCleanup(stop)
        return task

    async def verified_tunnel(self):
        self.metrics.public_verified_at = None
        task = await self.tunnel()
        await until(lambda: self.metrics.public_verified_at is not None or task.done())
        self.assertFalse(task.done(), "the tunnel should be up and forwarding")
        return task

    def restart(self):
        """A new process: nothing in memory, only the private state file."""
        self.use(patch.object(relaydns, "RESOLVER", relaydns.RelayResolver()))


class RelayLookupTests(RelayTestCase):
    async def test_without_a_remembered_address_a_failed_lookup_drops_a_working_tunnel(self):
        """The behaviour before 0.11.0, kept as a reproduction: a plain resolver, and a check that
        counts a failed lookup like any other failure."""
        await self.start_relay()

        async def old_check(self, session):
            return await new_check(self, session) or False
        new_check = connector.Connector.check_public
        self.use(patch.object(relaydns.RelayResolver, "resolve", lambda self, host, port=0, family=0: relaydns.lookup(host, port, family)),
                 patch.object(connector.Connector, "check_public", old_check))
        tunnel = await self.verified_tunnel()
        self.lookups.mode = "fail"
        await asyncio.wait_for(tunnel, 10)  # nothing was wrong with it, yet the connector closed it
        self.assertEqual(self.metrics.public_check_failures, 2)
        self.assertEqual(self.metrics.automatic_reconnects, 1)
        for attempt in range(2):
            with self.assertRaises(aiohttp.ClientConnectorDNSError):
                await connector.connect()
        for action in ("version", "refused", "blocks"):
            with self.assertRaises(aiohttp.ClientConnectorDNSError):
                await service.relay_request(self.connection, action)
        self.assertEqual(self.relay.connects, 1)
        self.lookups.mode = "ok"
        await self.verified_tunnel()
        self.assertEqual(self.relay.connects, 2)

    async def test_failed_lookups_leave_the_tunnel_checks_and_requests_working(self):
        await self.start_relay()
        tunnel = await self.verified_tunnel()
        self.lookups.mode = "fail"
        probes, calls = self.relay.probes, self.lookups.calls
        await until(lambda: self.relay.probes >= probes + 4 or tunnel.done())
        self.assertFalse(tunnel.done())
        self.assertEqual((self.metrics.public_check_failures, self.metrics.automatic_reconnects), (0, 0))
        self.assertGreaterEqual(self.lookups.calls, calls + 4, "every attempt tries a fresh lookup")
        for action in ("version", "refused", "blocks"):
            self.assertEqual(await service.relay_request(self.connection, action), (200, {"action": action, "version": "0.5.9"}))
        # A dropped tunnel comes back during the failure.
        await self.relay.socket.close()
        await asyncio.wait_for(tunnel, 10)
        calls = self.lookups.calls
        await self.verified_tunnel()
        self.assertEqual(self.relay.connects, 2)
        self.assertGreater(self.lookups.calls, calls)

    async def test_address_survives_a_restart_and_stays_private(self):
        await self.start_relay()
        await service.relay_request(self.connection, "version")
        saved = self.state / "relay-address.json"
        self.assertFalse(saved.exists(), "only an answer on a tunnel proves an address")
        tunnel = await self.verified_tunnel()
        tunnel.cancel()
        await asyncio.gather(tunnel, return_exceptions=True)
        self.assertEqual(json.loads(saved.read_text()), {"host": HOST, "addresses": ["127.0.0.1"]})
        if os.name == "posix":
            self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
        self.lookups.mode = "fail"
        self.restart()
        with self.assertLogs(level=logging.INFO) as logs:
            await self.verified_tunnel()
            self.assertEqual((await service.relay_request(self.connection, "version"))[0], 200)
        text = app_output(logs)
        self.assertIn("Relay name lookup failed; using the last known address", text)
        for secret in (HOST, "127.0.0.1", KEY, "sentinel-exception-text", "https://", "wss://"):
            self.assertNotIn(secret, text)
        self.assertEqual(list(self.state.glob("*.tmp")), [])

    async def test_hanging_lookup_is_cut_off_and_not_repeated_in_parallel(self):
        await self.start_relay()
        relaydns.RESOLVER.remember(HOST, ["127.0.0.1"])
        self.assertEqual(relaydns.LOOKUP_TIMEOUT, 3)
        self.lookups.mode, calls = "hang", self.lookups.calls
        started = time.monotonic()
        answers = await asyncio.gather(*(service.relay_request(self.connection, "version") for _ in range(3)))
        self.assertEqual([status for status, _ in answers], [200] * 3)
        self.assertLess(time.monotonic() - started, 4.5)  # the public check allows 5 s to connect
        self.assertEqual(self.lookups.calls, calls + 1)
        self.lookups.release.set()
        await until(lambda: not relaydns.RESOLVER.pending)
        self.lookups.mode = "ok"
        await service.relay_request(self.connection, "version")
        self.assertEqual(self.lookups.calls, calls + 2)

    async def test_public_check_survives_a_hanging_lookup(self):
        await self.start_relay()
        tunnel = await self.verified_tunnel()
        self.lookups.mode, self.metrics.public_verified_at = "hang", None
        await until(lambda: self.metrics.public_verified_at is not None or tunnel.done())
        self.assertFalse(tunnel.done())
        self.assertEqual(self.metrics.public_check_failures, 0)
        self.lookups.release.set()

    async def test_nothing_remembered_does_not_count_against_an_open_tunnel(self):
        await self.start_relay()
        tunnel = await self.verified_tunnel()
        relaydns.RESOLVER.forget()
        self.lookups.mode, calls = "fail", self.lookups.calls
        await until(lambda: self.lookups.calls >= calls + 5 or tunnel.done())
        self.assertFalse(tunnel.done())
        self.assertEqual(self.metrics.public_check_failures, 0)

    async def test_other_check_failures_still_count(self):
        await self.start_relay()
        tunnel = await self.verified_tunnel()
        self.lookups.mode = "fail"
        with patch.object(connector.Connector, "http", lambda self, message: self.send(
                {"type": "http_response", "id": message["id"], "status": 503, "headers": {}, "body": ""})):
            await asyncio.wait_for(tunnel, 10)
        self.assertEqual(self.metrics.automatic_reconnects, 1)

    async def refused_with(self, certificate, trusted):
        await self.start_relay(certificate, trusted)
        relaydns.RESOLVER.remember(HOST, ["127.0.0.1"])
        self.lookups.mode = "fail"
        with self.assertRaises(aiohttp.ClientConnectorCertificateError):
            await connector.connect()
        with self.assertRaises(aiohttp.ClientConnectorCertificateError):
            await service.relay_request(self.connection, "version")
        self.assertEqual(self.relay.keys, [], "the connector key must never be sent")

    async def test_remembered_address_with_another_hosts_certificate_is_refused(self):
        await self.refused_with(self.other, self.other)  # trusted, but issued for a different name

    async def test_remembered_address_with_an_untrusted_certificate_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            await self.refused_with(make_certificate(directory, HOST), self.good)

    async def test_certificate_check_uses_the_remembered_address_and_the_host_name(self):
        await self.start_relay()
        relaydns.RESOLVER.remember(HOST, ["127.0.0.1"])
        self.lookups.mode = "fail"
        for served, error in ((self.good, None), (self.other, "not_trusted")):
            with self.subTest(error=error):
                health = self.state / f"health-{error}.json"
                server = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
                server.load_cert_chain(*served)
                port = await self.serve(web.Application(), server)
                paired = self.state / "connection.json"
                paired.write_text(json.dumps({"public_url": f"https://{HOST}:{port}"}))
                real_sleep = asyncio.sleep
                with patch.dict(os.environ, {"SSL_CERT_FILE": self.trusted}), \
                        patch.multiple(service, CONNECTION=paired, RELAY_HEALTH=health), \
                        patch.object(service.asyncio, "sleep", lambda delay: real_sleep(0 if delay == 20 else delay)):
                    task = asyncio.create_task(service.certificate_checker())
                    try:
                        await until(health.exists)
                    finally:
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)
                facts = json.loads(health.read_text())
                self.assertEqual(facts["certificate_error"], error)
                self.assertNotIn("127.0.0.1", json.dumps(facts))


class WrongAddressTests(RelayTestCase):
    """What happened on 2026-12-21: lookups succeed, but with the address of the previous server."""
    def saved(self):
        return json.loads((self.state / "relay-address.json").read_text())["addresses"]

    async def test_without_the_fallback_a_wrong_address_drops_a_working_tunnel(self):
        """The behaviour before 0.11.0: every request goes only where the lookup says."""
        await self.start_relay()
        self.use(patch.object(relaydns, "routes", lambda host: [relaydns.Route()]))
        tunnel = await self.verified_tunnel()
        await self.lookups_go_to(OldServer())
        await asyncio.wait_for(tunnel, 10)
        self.assertEqual(self.metrics.automatic_reconnects, 1)
        with self.assertRaises(aiohttp.WSServerHandshakeError):
            await connector.connect()
        for action in ("version", "refused", "blocks"):
            self.assertEqual((await service.relay_request(self.connection, action))[0], 404)

    async def test_tunnel_checks_and_requests_keep_working(self):
        await self.start_relay()
        tunnel = await self.verified_tunnel()
        for status in (404, 503, 403, 200):
            with self.subTest(status=status):
                if status == 404:
                    old = await self.lookups_go_to(OldServer())
                old.status = status
                probes, seen = old.probes, self.relay.probes
                await until(lambda: old.probes >= probes + 3 and self.relay.probes >= seen + 3 or tunnel.done())
                self.assertFalse(tunnel.done())
                self.assertEqual((self.metrics.public_check_failures, self.metrics.automatic_reconnects), (0, 0))
                for action in ("version", "refused", "blocks"):
                    self.assertEqual(await service.relay_request(self.connection, action), (200, {"action": action, "version": "0.5.9"}))
        # A dropped tunnel comes back too, also in a new process, trying the looked-up address first.
        await self.relay.socket.close()
        await asyncio.wait_for(tunnel, 10)
        self.restart()
        with self.assertLogs(level=logging.INFO) as logs:
            await self.verified_tunnel()
            await until(lambda: "keeping the tunnel" in app_output(logs))
        self.assertEqual((old.connects, self.relay.connects), (1, 2))
        self.assertEqual(self.saved(), ["127.0.0.1"])
        text = app_output(logs)
        self.assertIn("No relay accepted the connector at the looked-up address (HTTP 200)", text)
        self.assertEqual(text.count("keeping the tunnel"), 1)
        for secret in (HOST, "127.0.0.", KEY, "sentinel", "https://", "wss://"):
            self.assertNotIn(secret, text)

    async def test_a_socket_that_never_gets_a_pong_is_not_the_relay(self):
        await self.start_relay()
        relaydns.RESOLVER.remember(HOST, ["127.0.0.1"])
        old = await self.lookups_go_to(SilentServer())
        await self.verified_tunnel()
        self.assertEqual((old.connects, self.relay.connects), (1, 1))
        self.assertEqual(self.saved(), ["127.0.0.1"])

    async def test_wrong_address_that_does_not_answer(self):
        await self.start_relay()
        relaydns.RESOLVER.remember(HOST, ["127.0.0.1"])
        self.lookups.address = "127.0.0.2"  # nothing listens there
        self.assertEqual((await service.relay_request(self.connection, "version"))[0], 200)
        await self.verified_tunnel()

    async def test_a_tunnel_that_is_broken_on_the_right_relay_is_still_closed(self):
        await self.start_relay()
        tunnel = await self.verified_tunnel()
        await self.lookups_go_to(OldServer())
        with patch.object(connector.Connector, "http", lambda self, message: self.send(
                {"type": "http_response", "id": message["id"], "status": 503, "headers": {}, "body": ""})):
            await asyncio.wait_for(tunnel, 10)
        self.assertEqual(self.metrics.automatic_reconnects, 1)

    async def test_a_relay_that_moved_gets_the_tunnel(self):
        await self.start_relay()
        tunnel = await self.verified_tunnel()
        moved = await self.lookups_go_to(Relay())  # accepts the key, unlike the old server
        await asyncio.wait_for(tunnel, 10)
        await self.verified_tunnel()
        self.assertEqual((moved.connects, self.relay.connects), (1, 1))
        self.assertEqual(self.saved(), ["127.0.0.2"])

    async def test_certificates_are_checked_on_both_addresses(self):
        await self.start_relay(self.other)  # remembered, but it can't prove the relay's name
        relaydns.RESOLVER.remember(HOST, ["127.0.0.1"])
        wrong = await self.lookups_go_to(Relay(), self.other)
        with self.assertRaises(aiohttp.ClientConnectorCertificateError):
            await connector.connect()
        with self.assertRaises(aiohttp.ClientConnectorCertificateError):
            await service.relay_request(self.connection, "version")
        self.assertEqual((wrong.keys, self.relay.keys), ([], []))

    async def test_pairing_requests_only_go_to_the_looked_up_address(self):
        await self.start_relay()
        relaydns.RESOLVER.remember(HOST, ["127.0.0.1"])
        await self.lookups_go_to(OldServer())
        self.assertEqual((await service.relay_request(self.connection, "challenge", authenticate=False))[0], 404)
        self.assertEqual(self.relay.keys, [])


class CertificateCheckTests(RelayTestCase):
    """The setup service's certificate check describes the server the tunnel is on."""
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        directory = cls.certificates.name
        cls.current = make_certificate(directory, HOST, 400, "Current issuer", "current")
        cls.expiring = make_certificate(directory, HOST, 2, "Expiring issuer", "expiring")
        cls.moved = make_certificate(directory, HOST, 200, "Moved issuer", "moved")
        cls.bundle = Path(directory) / "bundle.crt"
        cls.bundle.write_bytes(b"".join(pair[0].read_bytes() for pair in (cls.current, cls.expiring, cls.moved)))

    async def start_relay(self, certificate=None):
        await super().start_relay(certificate or self.current, (self.bundle,))
        paired = self.state / "connection.json"
        paired.write_text(json.dumps(self.connection))
        self.health = self.state / "relay-health.json"
        real_sleep = asyncio.sleep
        self.use(patch.dict(os.environ, {"SSL_CERT_FILE": self.trusted}),
                 patch.multiple(service, CONNECTION=paired, RELAY_HEALTH=self.health, ALERTS=self.state / "alerts.json",
                                STATUS=self.state / "status.json", RELAY_VERSION=self.state / "relay-version.json",
                                RELAY_RELEASE=self.state / "relay-release.json", EVENTS=self.state / "events.json",
                                CERT_POLL_INTERVAL=0.02),
                 patch.object(service.asyncio, "sleep", lambda delay, *args: real_sleep(0 if delay == 20 else delay, *args)))

    async def checker(self):
        task = asyncio.create_task(service.certificate_checker())

        async def stop():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self.addAsyncCleanup(stop)

    async def facts(self, issuer=None, error=None):
        """The saved result, once it is about this issuer or this error."""
        def read():
            return json.loads(self.health.read_text()) if self.health.exists() else {}

        def matches():
            facts = read()
            return bool(facts) and facts["certificate_error"] == error and facts.get("certificate_issuer") == issuer
        try:
            await until(matches, 5)
        except TimeoutError:
            self.fail(f"expected issuer {issuer!r} and error {error!r}, got {read()}")
        return read()

    async def certificate_alerts(self):
        sent = []

        async def notify(event, title, message, *args, **kwargs):
            sent.append(event)
        with patch.object(service, "notify", notify):
            await service.evaluate_alerts(None)
        return [event for event in sent if event == "certificate"]

    async def test_an_outdated_lookup_does_not_report_the_previous_server(self):
        await self.start_relay()
        await self.verified_tunnel()
        previous = OldServer()
        await self.lookups_go_to(previous, self.expiring)
        await self.checker()
        facts = await self.facts("Current issuer")
        self.assertGreater(facts["certificate_days_left"], 390)
        self.assertEqual(await self.certificate_alerts(), [])

    async def test_an_outdated_lookup_to_an_untrusted_server_is_not_reported(self):
        await self.start_relay()
        await self.verified_tunnel()
        await self.lookups_go_to(OldServer(), self.other)
        await self.checker()
        await self.facts("Current issuer")

    async def test_the_tunnels_relay_is_still_reported_when_expiring(self):
        await self.start_relay(self.expiring)
        await self.verified_tunnel()
        await self.lookups_go_to(OldServer(), self.current)
        await self.checker()
        facts = await self.facts("Expiring issuer")
        self.assertLess(facts["certificate_days_left"], 14)
        self.assertEqual(await self.certificate_alerts(), ["certificate"])

    async def test_the_tunnels_relay_is_still_reported_when_untrusted(self):
        await self.start_relay(self.other)  # issued for another name; an open tunnel outlives such a change
        relaydns.RESOLVER.remember(HOST, ["127.0.0.1"])
        connector.write_runtime_status("connected")
        await self.lookups_go_to(OldServer(), self.current)
        await self.checker()
        await self.facts(error="not_trusted")

    async def test_a_moved_relay_is_checked_once_the_tunnel_is_there(self):
        await self.start_relay()
        tunnel = await self.verified_tunnel()
        await self.checker()
        await self.facts("Current issuer")
        await self.lookups_go_to(Relay(), self.moved)
        await asyncio.wait_for(tunnel, 10)
        await self.verified_tunnel()
        await self.facts("Moved issuer")

    async def test_without_a_tunnel_yet_the_looked_up_address_is_checked(self):
        await self.start_relay(self.expiring)
        await self.checker()
        await self.facts("Expiring issuer")
        self.assertEqual(await self.certificate_alerts(), ["certificate"])

    async def test_an_old_address_does_not_hide_a_problem_while_the_tunnel_is_down(self):
        await self.start_relay()
        relaydns.RESOLVER.remember(HOST, ["127.0.0.1"])
        connector.write_runtime_status("disconnected")
        await self.lookups_go_to(OldServer(), self.other)  # here: a new server with the wrong certificate
        await self.checker()
        await self.facts(error="not_trusted")

    async def test_the_check_runs_again_when_the_tunnel_connects_elsewhere(self):
        await self.start_relay()
        relaydns.RESOLVER.remember(HOST, ["127.0.0.1"])
        await self.lookups_go_to(OldServer(), self.expiring)
        await self.checker()  # before the tunnel is up, so only the lookup says where the relay is
        await self.facts("Expiring issuer")
        await self.verified_tunnel()
        await self.facts("Current issuer")


class RememberedAddressTests(unittest.TestCase):
    def test_only_valid_addresses_for_the_same_host_are_used(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "relay-address.json"
            with patch.object(relaydns, "ADDRESS_PATH", path):
                resolver = relaydns.RelayResolver()
                resolver.remember(HOST, ["192.0.2.1", "2001:db8::1", "192.0.2.1"])
                self.assertEqual([row["host"] for row in resolver.fallback(HOST, 443, socket.AF_UNSPEC)], ["192.0.2.1", "2001:db8::1"])
                self.assertEqual([row["host"] for row in resolver.fallback(HOST, 443, socket.AF_INET6)], ["2001:db8::1"])
                self.assertEqual(resolver.fallback("new.example.test", 443, socket.AF_UNSPEC), [])
                for bad in ("{", "[]", "null", '{"host":"%s"}' % HOST, '{"host":"%s","addresses":["evil.example"]}' % HOST,
                            '{"host":"%s","addresses":[1]}' % HOST, '{"host":"%s","addresses":[]}' % HOST, "x" * 5000):
                    path.write_text(bad)
                    with self.subTest(bad=bad[:40]):
                        self.assertEqual(relaydns.RelayResolver().fallback(HOST, 443, socket.AF_UNSPEC), [])
                resolver.forget()
                self.assertFalse(path.exists())
                self.assertEqual(resolver.fallback(HOST, 443, socket.AF_UNSPEC), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
