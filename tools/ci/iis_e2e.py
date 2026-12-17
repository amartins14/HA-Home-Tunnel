"""End-to-end check of the IIS relay on a clean Windows host (used by .github/workflows/iis-check.yml).

Phases, run in order by the workflow:
  pair   --site DIR --url URL                 make a setup code, put its hash in web.config, pair and finalize
  check  --url URL --expect-version X.Y.Z      the paired key still works, a connector can attach and a public
                                               request is forwarded through it, and the relay refuses what it should
The connector key from `pair` is kept in a private state file between phases, never printed.
"""
import argparse
import asyncio
import base64
import hashlib
import json
import os
import re
import secrets
import sys
import tempfile
import time
from pathlib import Path

import aiohttp

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "home-assistant" / "connector"))
import service  # noqa: E402  (the app's own pairing code)

STATE_DIR = Path(os.environ.get("RUNNER_TEMP", tempfile.gettempdir())) / "home-tunnel-iis-check"
STATE_FILE = STATE_DIR / "state.json"
BODY = b"hello from the stand-in Home Assistant"


def fail(message):
    print(f"FAIL: {message}")
    sys.exit(1)


def ok(message):
    print(f"ok: {message}")


async def wait_for_relay(url, attempts=40):
    """The site restarts after web.config or App_Code changes; wait until _pair.ashx answers again."""
    async with aiohttp.ClientSession() as session:
        for _ in range(attempts):
            try:
                async with session.post(f"{url}/_pair.ashx?action=version", json={}) as response:
                    if response.status in (403, 200):
                        return
            except aiohttp.ClientError:
                pass
            await asyncio.sleep(3)
    fail("relay did not come up")


async def pair(site, url):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    service.PAIRING = STATE_DIR / "pairing.json"
    origin, relay_url = service.public_urls(url)
    code = secrets.token_hex(32)
    code_hash = hashlib.sha256(code.encode("ascii")).hexdigest()
    config = Path(site) / "web.config"
    text = config.read_text(encoding="utf-8")
    updated, count = re.subn(r'<add key="HaTunnelBootstrapCodeHash" value="[^"]*" />',
                             f'<add key="HaTunnelBootstrapCodeHash" value="{code_hash}" />', text)
    if count != 1:
        fail("web.config has no HaTunnelBootstrapCodeHash setting")
    config.write_text(updated, encoding="utf-8")
    ok("setup code hash written to web.config")
    await wait_for_relay(url)

    pairing = {"setup_code": code, "code_hash": code_hash, "origin": origin, "public_url": origin,
               "relay_url": relay_url, "started": True, "expires_at": time.time() + 3600}
    token = await service.secure_pairing(pairing)
    ok("challenge-response pairing completed and the relay proved it knows the code")
    status, _ = await service.relay_request({"public_url": origin}, "finalize", token=token)
    if status != 200:
        fail(f"finalize returned HTTP {status}")
    ok("pairing finalized")

    # The setup code is single-use: pairing again with it must be refused.
    again = dict(pairing, client_nonce=None, server_nonce=None)
    try:
        await service.secure_pairing(again)
        fail("the relay accepted the setup code a second time")
    except (service.PairRejected, aiohttp.ClientError, ValueError):
        ok("a second pairing with the same code is refused")
    STATE_FILE.write_text(json.dumps({"token": token, "origin": origin}), encoding="utf-8")


async def stand_in_connector(url, token, ready):
    """Attach to _connect.ashx like the real connector and answer forwarded requests with BODY."""
    async with aiohttp.ClientSession() as session:
        async with session.ws_connect(service.public_urls(url)[1], headers={"Authorization": f"Bearer {token}"}) as ws:
            async def keepalive():
                while True:
                    await ws.send_json({"type": "ping"})
                    await ws.send_json({"type": "connector_ready"})
                    ready.set()
                    await asyncio.sleep(5)
            beat = asyncio.create_task(keepalive())
            try:
                async for frame in ws:
                    if frame.type != aiohttp.WSMsgType.TEXT:
                        continue
                    message = json.loads(frame.data)
                    if message.get("type") == "http":
                        await ws.send_json({"type": "http_response", "id": message["id"], "status": 200,
                                            "headers": {"Content-Type": "text/plain"},
                                            "body": base64.b64encode(BODY).decode()})
            finally:
                beat.cancel()


async def check(url, expected):
    state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    token = state["token"]
    await wait_for_relay(url)
    async with aiohttp.ClientSession() as session:
        async with session.post(f"{url}/_pair.ashx?action=version", json={}) as response:
            if response.status != 403:
                fail(f"version without the key returned HTTP {response.status}, expected 403")
        ok("the relay refuses management calls without the connector key")
        status, body = await service.relay_request({"public_url": url}, "version", token=token)
        if status != 200:
            fail(f"version with the paired key returned HTTP {status}: pairing did not survive")
        if body.get("version") != expected:
            fail(f"relay reports version {body.get('version')}, expected {expected}")
        ok(f"pairing is intact and the relay reports {expected}")

        ready = asyncio.Event()
        connector = asyncio.create_task(stand_in_connector(url, token, ready))
        try:
            await asyncio.wait_for(ready.wait(), 30)
            await asyncio.sleep(2)
            status, _ = await service.relay_request({"public_url": url}, "enable", token=token)
            if status != 200:
                fail(f"enable forwarding returned HTTP {status}")
            async with session.get(f"{url}/iis-check") as response:
                data = await response.read()
                if response.status != 200 or data != BODY:
                    fail(f"public request through the relay returned HTTP {response.status}")
            ok("a public request reached the connector and its answer came back")
            status, _ = await service.relay_request({"public_url": url}, "disable", token=token)
            if status != 200:
                fail(f"disable forwarding returned HTTP {status}")
            async with session.get(f"{url}/iis-check") as response:
                if response.status == 200:
                    fail("the relay forwarded a request while forwarding was off")
            ok(f"with forwarding off the relay refuses public requests (HTTP {response.status})")
        finally:
            connector.cancel()
            try:
                await connector
            except (asyncio.CancelledError, aiohttp.ClientError):
                pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("pair", "check"))
    parser.add_argument("--url", required=True)
    parser.add_argument("--site")
    parser.add_argument("--expect-version")
    args = parser.parse_args()
    if args.phase == "pair":
        asyncio.run(pair(args.site, args.url))
    else:
        asyncio.run(check(args.url, args.expect_version))


if __name__ == "__main__":
    main()
