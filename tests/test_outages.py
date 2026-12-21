"""Why the relay couldn't be reached: in the logs, on the timeline and in the offline alert."""
import asyncio
import json
import logging
from pathlib import Path
import re
import socket
import ssl
import tempfile
import time
import types
import unittest
from unittest.mock import patch

import test_relay_lookup as harness  # also puts the connector on sys.path
import aiohttp
from aiohttp import web
import connector
import relaydns
import relayfailure
import service

SECRETS = (harness.HOST, "127.0.0.1", harness.KEY, "sentinel", "https://", "wss://", "_connect", "_pair")


class KindTests(unittest.TestCase):
    def test_every_error_becomes_a_fixed_word(self):
        key = types.SimpleNamespace(ssl=True, host="sentinel-host", port=443, is_ssl=True)
        refused = OSError(111, "sentinel")
        for error, kind, label in (
                (aiohttp.ClientConnectorDNSError(key, refused), "lookup", "name lookup"),
                (socket.gaierror(-2, "sentinel"), "lookup", "name lookup"),
                (aiohttp.ClientConnectorError(key, refused), "connect", "connect"),
                (aiohttp.ServerDisconnectedError("sentinel"), "connect", "connect"),
                (aiohttp.ConnectionTimeoutError("sentinel"), "connect", "connect"),
                (TimeoutError("sentinel"), "connect", "connect"),
                (ConnectionResetError("sentinel"), "connect", "connect"),
                (aiohttp.ClientConnectorCertificateError(key, ssl.SSLCertVerificationError("sentinel")), "tls", "TLS"),
                (aiohttp.ClientConnectorSSLError(key, refused), "tls", "TLS"),
                (aiohttp.WSServerHandshakeError(None, (), status=503, message="sentinel"), "http_503", "HTTP 503"),
                (aiohttp.WSServerHandshakeError(None, (), status=101, message="sentinel"), "other", "other"),
                (aiohttp.ClientResponseError(None, (), status=0, message="sentinel"), "other", "other"),
                (FileNotFoundError("sentinel"), "other", "other"),
                (connector.ProtocolError("sentinel"), "other", "other")):
            with self.subTest(error=type(error).__name__, kind=kind):
                self.assertEqual(relayfailure.failure_kind(error), kind)
                self.assertEqual(relayfailure.label(kind), label)
                self.assertNotIn("sentinel", relayfailure.explain(kind))

    def test_only_known_words_are_accepted_back(self):
        for bad in (None, 5, "", "sentinel", "http_999", "http_50", "http_503\n", ["tls"], {}):
            self.assertIsNone(relayfailure.valid_kind(bad))


class AppOutputTests(unittest.TestCase):
    """The privacy checks read the app's own log lines: all of them, and nothing else."""
    def test_every_app_logger_is_covered(self):
        self.assertLessEqual({connector.LOG.name, service.LOG.name, relaydns.LOG.name}, harness.APP_LOGGERS)
        for path in (harness.ROOT / "home-assistant" / "connector").glob("*.py"):
            source = path.read_text(encoding="utf-8")
            self.assertEqual(source.count("getLogger("), len(re.findall(r'getLogger\("[^"]+"\)', source)),
                             f"{path.name}: name the logger with a plain string, so APP_LOGGERS finds it")

    def test_other_loggers_neither_fail_nor_hide_a_check(self):
        other = logging.getLogger("asyncio")
        for log in (logging.getLogger(name) for name in sorted(harness.APP_LOGGERS)):
            with self.subTest(logger=log.name), self.assertLogs(level=logging.INFO) as logs:
                other.error("_accept_connection2")
                try:
                    raise OSError("sentinel")
                except OSError:
                    log.warning("leak", exc_info=True)
                other.error("_accept_connection2")
            text = harness.app_output(logs)
            self.assertIn("leak", text)
            self.assertIn("sentinel", text, "a traceback the app logs is checked too")
            self.assertNotIn("_connect", text)
        with self.assertLogs(level=logging.INFO) as logs:
            other.error("Tunnel unavailable (TLS, sentinel)")
        self.assertEqual(harness.app_output(logs), "", "another logger can't stand in for the app's own line")


class RealFailureTests(harness.RelayTestCase):
    """The real connect() and relay_request() against the stand-in relay."""
    async def attempts(self, count=2):
        """Run reconnect() for `count` attempts without waiting; returns its logs and the status."""
        waits = []
        real_sleep = asyncio.sleep

        async def sleep(delay):
            if delay < 1:
                return await real_sleep(delay)
            waits.append(delay)
            if len(waits) == count:
                raise asyncio.CancelledError
        with patch.object(connector, "OUTAGE", connector.Outage()), patch.object(connector.asyncio, "sleep", sleep), \
                self.assertLogs(level=logging.INFO) as logs:
            with self.assertRaises(asyncio.CancelledError):
                await connector.reconnect()
            try:
                await service.relay_request(self.connection, "version")
            except aiohttp.ClientError:
                pass
        return harness.app_output(logs), json.loads((self.state / "status.json").read_text())

    async def check(self, kind, label):
        with patch.object(service, "RELAY_FAILURES", {}):
            text, status = await self.attempts()
        self.assertEqual(text.count(f"Tunnel unavailable ({label}, "), 2, text)
        self.assertIn(f"Relay request version failed ({label})", text)
        self.assertEqual((status["connection"], status["failure"]), ("disconnected", kind))
        for secret in SECRETS:
            self.assertNotIn(secret, text)
            self.assertNotIn(secret, json.dumps(status))

    async def test_lookup(self):
        await self.start_relay()
        self.lookups.mode = "fail"
        await self.check("lookup", "name lookup")

    async def test_connect(self):
        await self.start_relay()
        with socket.socket() as closed:
            closed.bind(("127.0.0.1", 0))  # bound but not listening, so connections are refused
            port = closed.getsockname()[1]
            self.connection = {"public_url": f"https://{harness.HOST}:{port}"}
            with patch.object(connector, "REMOTE", f"wss://{harness.HOST}:{port}/_connect.ashx"):
                await self.check("connect", "connect")

    async def test_tls(self):
        await self.start_relay(self.other, self.other)
        await self.check("tls", "TLS")

    async def test_http_status(self):
        async def unavailable(*args):
            return web.Response(status=503, text="sentinel")
        with patch.multiple(harness.Relay, connect=unavailable, pair=unavailable):
            await self.start_relay()
        await self.check("http_503", "HTTP 503")

    async def test_public_check_names_the_kind(self):
        await self.start_relay()
        tunnel = await self.verified_tunnel()
        with self.assertLogs(connector.LOG, logging.WARNING) as logs, \
                patch.object(connector.Connector, "http", lambda self, message: self.send(
                    {"type": "http_response", "id": message["id"], "status": 502, "headers": {}, "body": ""})):
            await asyncio.wait_for(tunnel, 10)
        self.assertIn("Public tunnel check failed (HTTP 502, 1/2)", "\n".join(logs.output))

    async def test_service_logs_a_repeated_failure_once(self):
        await self.start_relay()
        with patch.object(service, "RELAY_FAILURES", {}), self.assertLogs(service.LOG, logging.INFO) as logs:
            self.lookups.mode = "fail"
            for _ in range(3):
                with self.assertRaises(aiohttp.ClientConnectorDNSError):
                    await service.relay_request(self.connection, "refused")
            self.lookups.mode = "ok"
            for _ in range(2):
                await service.relay_request(self.connection, "refused")
        self.assertEqual([record.getMessage() for record in logs.records],
                         ["Relay request refused failed (name lookup)", "Relay request refused works again"])


class TimelineTests(unittest.IsolatedAsyncioTestCase):
    """The connector's real status file, read by the service's real alert check, on one simulated clock."""
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.state = Path(directory.name)
        for name, value in (("connection.json", '{"public_url": "https://sentinel"}'), ("token", "x")):
            (self.state / name).write_text(value)
        self.now, self.sent = 1_000_000.0, []

        async def deliver(target, event, title, message):
            self.sent.append((title, message))
            return True
        settings = {"notifications": {"targets": [{"target": "notify.phone", "enabled": True, "events": {"offline": True}}]}}
        clock = types.SimpleNamespace(time=lambda: self.now, monotonic=lambda: self.now - 999_000)
        for item in (
                patch.multiple(service, CONNECTION=self.state / "connection.json", TOKEN=self.state / "token",
                               STATUS=self.state / "status.json", EVENTS=self.state / "events.json",
                               ALERTS=self.state / "alerts.json", RELAY_RELEASE=self.state / "none",
                               RELAY_VERSION=self.state / "none", RELAY_HEALTH=self.state / "none", time=clock,
                               deliver_notification=deliver, app_settings=lambda: settings),
                patch.multiple(connector, STATUS_PATH=self.state / "status.json", time=clock)):
            item.start()
            self.addCleanup(item.stop)
        self.restart()

    def restart(self):
        """A new connector process."""
        item = patch.object(connector, "OUTAGE", connector.Outage())
        item.start()
        self.addCleanup(item.stop)
        connector.OUTAGE.resume()

    def retry(self, kind="http_503"):
        connector.write_runtime_status("connecting")
        connector.OUTAGE.failed(kind)
        connector.write_runtime_status("disconnected")

    async def look(self):
        await service.evaluate_alerts(None, self.now)

    def events(self):
        return [(row["kind"], row["at"], row["detail"]) for row in service.read_events()]

    async def connected(self):
        connector.write_runtime_status("connected", True)
        await self.look()

    async def test_a_long_outage_has_two_entries_and_one_alert(self):
        await self.connected()
        self.now += 5
        connector.write_runtime_status("disconnected")
        began = self.now
        alerted = None
        for _ in range(40):  # 6 min 40 s of retries, each writing "connecting" again
            self.now += 10
            self.retry()
            await self.look()
            if self.sent and alerted is None:
                alerted = self.now - began
        self.assertEqual(alerted, 180)
        self.assertEqual(len(self.sent), 1)
        self.assertIn("HTTP 503", self.sent[0][1])
        self.assertEqual(self.events(), [("offline", began, relayfailure.explain("http_503"))])
        await self.connected()
        await self.connected()
        self.assertEqual(self.events()[0], ("online", self.now, "The connector reached the relay again after 7 minutes."))
        self.assertEqual(len(self.events()), 2)
        self.assertEqual([title for title, _ in self.sent], [service.OFFLINE_TITLE, service.ONLINE_TITLE])

    async def test_a_short_outage_between_two_looks_is_still_listed(self):
        await self.connected()
        connector.write_runtime_status("disconnected")
        began = self.now
        self.now += 3
        self.retry("lookup")
        self.now += 5
        await self.connected()
        ended = self.now
        self.now += 5
        await self.connected()
        self.restart()
        await self.connected()
        self.assertEqual(self.events(), [("online", ended, "The connector reached the relay again after 8 seconds."),
                                         ("offline", began, relayfailure.explain("lookup"))])
        self.assertEqual(self.sent, [])

    async def test_a_drop_fixed_by_the_first_retry_is_not_listed(self):
        await self.connected()
        connector.write_runtime_status("disconnected")
        await self.look()
        self.now += 2
        connector.write_runtime_status("connecting")
        await self.look()
        await self.connected()
        self.assertEqual(self.events(), [])

    async def test_a_changing_reason_or_a_restart_does_not_repeat_the_entry(self):
        self.retry("connect")
        await self.look()
        for kind in ("http_503", "lookup", "connect"):
            self.now += 40
            self.restart()
            self.retry(kind)
            await self.look()
        self.assertEqual(len(self.events()), 1)
        self.now += 70  # 190 s in all, across three connector restarts
        self.retry()
        await self.look()
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(len(self.events()), 1)

    async def test_status_from_before_a_long_stop_does_not_raise_the_alert(self):
        self.retry()
        self.now += 3600
        self.restart()
        connector.write_runtime_status("connecting")
        await self.look()
        self.assertEqual((self.sent, self.events()), ([], []))

    async def test_a_hung_connector_is_reported_without_a_reason(self):
        await self.connected()
        self.now += 200
        await self.look()
        self.now += 15
        self.retry("tls")
        await self.look()
        self.assertEqual([row[0] for row in self.events()], ["offline"])
        await self.connected()
        self.assertEqual([row[0] for row in self.events()], ["online", "offline"])

    async def test_unpairing_forgets_the_outage(self):
        self.retry()
        await self.look()
        (self.state / "connection.json").unlink()
        await self.look()
        (self.state / "connection.json").write_text('{"public_url": "https://sentinel"}')
        self.restart()
        (self.state / "status.json").unlink()
        connector.OUTAGE = connector.Outage()
        await self.connected()
        self.assertEqual([row[0] for row in self.events()], ["offline"])

    async def test_damaged_status_values_are_ignored(self):
        for damage in ({"failure": "sentinel"}, {"failure": ["tls"], "offline_since": "x"}, {"offline_since": None},
                       {"offline_since": True}, {"offline_since": -5}):
            with self.subTest(damage=damage):
                (self.state / "status.json").write_text(json.dumps(
                    {"connection": "disconnected", "updated_at": self.now, **damage}))
                connector.Outage().resume()
                await self.look()
                self.assertEqual((self.sent, self.events()), ([], []))
        for last in ([], "x", {"since": 1, "until": "x", "failure": "tls"}, {"since": 1, "until": 2, "failure": "sentinel"}):
            (self.state / "status.json").write_text(json.dumps(
                {"connection": "connected", "updated_at": self.now, "last_outage": last}))
            await self.look()
            self.assertEqual(self.events(), [])


class AttemptTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_socket_dropped_before_it_works_counts_as_a_failed_attempt(self):
        async def connect():
            if reached:
                connector.OUTAGE.up()

        async def sleep(delay):
            raise asyncio.CancelledError
        for reached, failure in ((False, "other"), (True, None)):
            with self.subTest(reached=reached), tempfile.TemporaryDirectory() as directory, \
                    patch.multiple(connector, connect=connect, OUTAGE=connector.Outage(), STATUS_PATH=Path(directory) / "status.json",
                                   asyncio=types.SimpleNamespace(sleep=sleep)), patch.object(connector.LOG, "warning"):
                with self.assertRaises(asyncio.CancelledError):
                    await connector.reconnect()
                self.assertEqual(connector.OUTAGE.failure, failure)


if __name__ == "__main__":
    unittest.main(verbosity=2)
