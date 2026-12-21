"""How soon the connector tries again after losing the relay, and how often it may."""
import asyncio
import itertools
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "home-assistant" / "connector")]
import aiohttp
import connector
import service
from metrics import Metrics

RELAY_CONNECTS_PER_MINUTE = 10  # HaTunnel.Budget.Rate in relay/App_Code/HaTunnel.cs


class Stop(BaseException):
    """Ends the endless loops under test; not an Exception, so they can't swallow it."""


class Socket:
    """A relay socket that delivers the given frames, then ends or fails."""
    def __init__(self, frames, error=None):
        self.frames, self.error = frames, error

    async def __aiter__(self):
        for data in self.frames:
            yield types.SimpleNamespace(type=aiohttp.WSMsgType.TEXT, data=data)
        if self.error:
            raise self.error

    async def close(self):
        pass


class ReconnectTests(unittest.IsolatedAsyncioTestCase):
    async def run_reconnect(self, attempt, jitter=0.0, attempts=None):
        """Run the real reconnect() on a simulated clock. `attempt(number)` returns how long it took
        and whether to fail, or awaits a session itself. Returns each start time and each wait."""
        clock, starts, waits = [0.0], [], []

        async def connect():
            if len(starts) == attempts:
                raise Stop
            starts.append(clock[0])
            clock[0] += await attempt(len(starts) - 1, clock[0]) or 0

        async def sleep(delay):
            waits.append(delay)
            clock[0] += delay
        fake = types.SimpleNamespace(sleep=sleep)
        with patch.object(connector, "connect", connect), patch.object(connector, "asyncio", fake), \
                patch.object(connector.random, "uniform", lambda low, high: jitter), \
                patch.object(connector.LOG, "warning"):
            with self.assertRaises(Stop):
                await connector.reconnect()
        return starts, waits

    async def session(self, *frames, error=None):
        """A real Connector session, so the reset is tested where pongs are actually handled."""
        with patch.object(connector, "METRICS", Metrics()), patch.object(connector, "asyncio", asyncio):
            await connector.Connector(Socket(frames, error), None).run()

    async def test_any_session_with_a_pong_starts_again_at_two_seconds(self):
        pong = '{"type":"pong"}'

        async def attempt(number, now):
            if number == 3:
                await self.session(pong)
            elif number == 6:
                await self.session(pong, error=ConnectionResetError())
            elif number == 9:
                await self.session(pong, "not a protocol frame")
            else:
                raise OSError
        _, waits = await self.run_reconnect(attempt, attempts=11)
        self.assertEqual(waits, [2, 8, 8, 2, 8, 8, 2, 8, 8, 2, 8])

    async def test_sessions_without_a_pong_keep_backing_off(self):
        async def attempt(number, now):
            await self.session(error=ConnectionResetError() if number % 2 else None)
        _, waits = await self.run_reconnect(attempt, attempts=5)
        self.assertEqual(waits, [2, 8, 8, 8, 8])

    async def test_connected_within_ten_seconds_of_the_relay_returning(self):
        for outage in (1, 10, 52, 3600):
            for step in range(0, 100, 7):
                back = outage + step / 10

                async def attempt(number, now):
                    if now >= back:
                        raise Stop
                    raise OSError
                with self.subTest(back=back):
                    starts, waits = await self.run_reconnect(attempt, jitter=1.0)
                    self.assertLess(sum(waits) - back, 10)

    async def test_connects_stay_under_the_relays_limit(self):
        # Every repeating mix of failures (F), dropped sockets without a pong (D) and the shortest
        # session that can get one (P: the first ping is sent after HEARTBEAT_INTERVAL).
        for length in range(1, 5):
            for mix in itertools.product("FDP", repeat=length):
                async def attempt(number, now):
                    kind = mix[number % length]
                    if kind == "F":
                        raise OSError
                    if kind == "P":
                        connector.RETRY.reset()
                        return connector.HEARTBEAT_INTERVAL
                starts, _ = await self.run_reconnect(attempt, attempts=60)
                busiest = max(sum(start <= other < start + 60 for other in starts) for start in starts)
                with self.subTest(mix="".join(mix)):
                    self.assertLess(busiest, RELAY_CONNECTS_PER_MINUTE)


class SupervisorTests(unittest.IsolatedAsyncioTestCase):
    async def test_restart_delay_resets_after_a_stable_run(self):
        clock, waits, runs = [0.0], [], iter([1, 1, 1, 1, 1, 60, 1, 3600])

        async def start(*args, **kwargs):
            async def wait():
                clock[0] += next(runs)
            return types.SimpleNamespace(returncode=None, wait=wait)

        async def sleep(delay):
            waits.append(delay)
            if len(waits) == 8:
                raise Stop
        exists = types.SimpleNamespace(exists=lambda: True)
        fake = types.SimpleNamespace(sleep=sleep, create_subprocess_exec=start)
        with patch.multiple(service, CONNECTION=exists, TOKEN=exists, child=None, asyncio=fake,
                            read_json=lambda path: {"relay_url": "", "public_origin": ""},
                            ensure_metrics_token=lambda: "", forward_client_ip_option=lambda: False,
                            time=types.SimpleNamespace(monotonic=lambda: clock[0])), \
                patch.object(service.LOG, "info"), patch.object(service.LOG, "warning"):
            with self.assertRaises(Stop):
                await service.connector_supervisor()
        self.assertEqual(waits, [2, 4, 8, 16, 30, 2, 4, 2])


if __name__ == "__main__":
    unittest.main(verbosity=2)
