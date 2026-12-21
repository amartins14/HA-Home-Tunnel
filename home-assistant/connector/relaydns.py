"""Name lookups for the relay, with the last address that worked kept as a fallback.

Home Assistant's own DNS can answer "no such name" or not answer at all for minutes while the relay
is fine. Every connection to the relay still tries a fresh lookup first; only when that fails or takes
too long does it go to the last address a lookup returned. Only the address is remembered: TLS still
checks the certificate against the relay's host name, so a stale address can't impersonate the relay.

The connector and the setup service are separate processes that share the remembered address through
one private file. Never log or show the host name, the address or exception text from here."""
import asyncio
import ipaddress
import json
import logging
import os
import socket
from pathlib import Path

import aiohttp
from aiohttp.abc import AbstractResolver

ADDRESS_PATH = Path("/data/state/relay-address.json")
LOOKUP_TIMEOUT = 3  # below every relay connect timeout (5 s at least), leaving time to connect
ADDRESS_LIMIT = 8
LOG = logging.getLogger("home-tunnel-relay-lookup")


async def lookup(host, port, family):
    return await aiohttp.ThreadedResolver().resolve(host, port, family)


def valid_addresses(value):
    if not isinstance(value, list) or not 0 < len(value) <= ADDRESS_LIMIT:
        return None
    try:
        return [str(ipaddress.ip_address(item)) for item in value if isinstance(item, str)] or None
    except ValueError:
        return None


class RelayResolver(AbstractResolver):
    def __init__(self):
        self.pending = {}      # (host, family) -> the lookup still running
        self.remembered = {}   # host -> addresses, in case the file can't be used
        self.failing = False

    async def resolve(self, host, port=0, family=socket.AF_UNSPEC):
        key = (host, family)
        task = self.pending.get(key)
        if task is None or task.done() or task.get_loop() is not asyncio.get_running_loop():
            task = self.pending[key] = asyncio.create_task(self.fresh(host, port, family))
            task.add_done_callback(lambda done: self.finished(key, done))
        # A blocked lookup can't be cancelled, only left behind. Waiting for the one already running
        # keeps repeated attempts from filling the thread pool; a late answer is still remembered.
        await asyncio.wait({task}, timeout=LOOKUP_TIMEOUT)
        if task.done() and not task.cancelled() and task.exception() is None:
            if self.failing:
                self.failing = False
                LOG.info("Relay name lookup works again")
            return [{**result, "port": port} for result in task.result()]
        results = self.fallback(host, port, family)
        if not self.failing:
            self.failing = True
            LOG.warning("Relay name lookup failed; %s", "using the last known address" if results else "no address is remembered yet")
        if not results:
            # aiohttp turns this into ClientConnectorDNSError, which callers can tell from a failed connection.
            raise socket.gaierror(socket.EAI_AGAIN, "relay name lookup failed")
        return results

    async def fresh(self, host, port, family):
        results = await lookup(host, port, family)
        if not results:
            raise OSError("empty answer")
        self.remember(host, [result["host"] for result in results])
        return results

    def finished(self, key, task):
        if self.pending.get(key) is task:
            del self.pending[key]
        if not task.cancelled():
            task.exception()  # mark as seen, so asyncio never logs it

    def fallback(self, host, port, family):
        results = []
        for address in self.load(host) or self.remembered.get(host) or []:
            kind = socket.AF_INET6 if ":" in address else socket.AF_INET
            if family in (socket.AF_UNSPEC, kind):
                results.append({"hostname": host, "host": address, "port": port, "family": kind, "proto": 0,
                                "flags": socket.AI_NUMERICHOST | socket.AI_NUMERICSERV})
        return results

    def load(self, host):
        """The saved addresses, only if they belong to this host (not to a relay paired earlier)."""
        try:
            if ADDRESS_PATH.stat().st_size > 4096:
                return None
            saved = json.loads(ADDRESS_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return valid_addresses(saved.get("addresses")) if isinstance(saved, dict) and saved.get("host") == host else None

    def remember(self, host, addresses):
        addresses = valid_addresses(list(dict.fromkeys(addresses))[:ADDRESS_LIMIT])
        if not addresses:
            return
        self.remembered = {host: addresses}
        # DNS may rotate the order; only a different set is worth a write.
        if set(self.load(host) or ()) == set(addresses):
            return
        temporary = ADDRESS_PATH.with_suffix(f".{os.getpid()}.tmp")  # two processes write this file
        try:
            temporary.write_text(json.dumps({"host": host, "addresses": addresses}, separators=(",", ":")), encoding="utf-8")
            os.chmod(temporary, 0o600)
            os.replace(temporary, ADDRESS_PATH)
        except OSError:
            LOG.warning("Could not save the relay's last known address")

    def forget(self):
        self.remembered = {}
        ADDRESS_PATH.unlink(missing_ok=True)

    async def close(self):
        """Nothing to release; the resolver outlives the sessions that use it."""


RESOLVER = RelayResolver()


def relay_connector(**options):
    """A connection pool for requests to the relay. No DNS cache: each new connection looks up afresh."""
    return aiohttp.TCPConnector(resolver=RESOLVER, use_dns_cache=False, **options)
