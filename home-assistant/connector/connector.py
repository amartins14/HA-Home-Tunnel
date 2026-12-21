import asyncio
import base64
import logging
import json
import os
import random
import re
import secrets
import signal
import ssl
import time
import zlib
from collections import deque
from pathlib import Path
import aiohttp
from yarl import URL
from aiohttp import web
from metrics import Metrics, application
from audit import AuditLog
import countryguard
import relaydns
from relayfailure import failure_kind, http_failure, label, valid_kind
from policy import LOCAL, REMOTE, ORIGIN, MAX_HTTP, MAX_RESPONSE, HTTP_CHUNK, MAX_WS, MAX_FRAME, RESPONSE_HEADERS, OPTIONS, ProtocolError, local_url, parse, payload, token_from_file

TOKEN_PATH = Path(os.environ.get("HOME_TUNNEL_TOKEN_FILE", "/data/state/tunnel-token.txt"))
METRICS_TOKEN_PATH = Path(os.environ.get("HOME_TUNNEL_METRICS_TOKEN_FILE", "/secrets/metrics-token.txt"))
TLS = ssl.create_default_context()
LOG = logging.getLogger("amdeploy-tunnel")
MAX_HTTP_JOBS, MAX_WEBSOCKETS = 8, 8
METRICS = Metrics()
GUARD = countryguard.CountryGuard()
COUNTRY_REFRESH_INTERVAL = 10
AUDIT = None
STATUS_PATH = Path("/data/state/status.json")
PUBLIC_CHECK_INTERVAL = 30
PUBLIC_CHECK_TIMEOUT = 15
PUBLIC_CHECK_FAILURES = 2
PUBLIC_CHECK_START_DELAY = 15
HEARTBEAT_INTERVAL = 5
PONG_TIMEOUT = 45
SEND_TIMEOUT = 10
MAX_NOTICES = 1024
# Messages from browsers waiting for Home Assistant. The first limit is above MAX_WS's ceiling, and tiny
# messages count as LOCAL_MIN_COST so that a flood of empty ones is bounded too.
LOCAL_QUEUE_LIMIT, LOCAL_QUEUE_TOTAL, LOCAL_MIN_COST = 16 * 1024 * 1024, 32 * 1024 * 1024, 256
LOCAL_SEND_TIMEOUT, LOCAL_CLOSE_TIMEOUT = 10, 5
MAX_CLOSING = 8  # sockets that may still be closing, on top of MAX_WEBSOCKETS open ones
MAX_SESSIONS = 32  # every WebSocket task, including ones already cancelled that haven't ended yet
RELAY_CONNECT_TIMEOUT = 5  # leaves time for the last address that worked
RETRY_FIRST, RETRY_MAX = 2, 8

class Retry:
    """How long to wait before connecting again: 2 s, then 8 s until a session gets a relay pong.

    8 s (plus up to 1 s of jitter) brings the tunnel back within about 10 s of the relay, however long
    it was gone. The relay refuses an address after 10 connects in a minute, so there is no step in
    between: a session needs 5 s to get its first pong, which keeps connects at least 7 s apart in any
    mix of failures and short sessions, apart from the first retry after a start."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.delay = RETRY_FIRST

    def next(self):
        delay, self.delay = self.delay, RETRY_MAX
        return delay


RETRY = Retry()
OUTAGE_RESUME = 90  # seconds; older status is from before the app was stopped, not from this outage


class Outage:
    """How long the tunnel has been down and why, passed to the setup service in status.json.

    The service looks every 15 s or so, so the last finished outage is reported too: a short one would
    be missed otherwise. Only an attempt that failed gives an outage a failure kind; a connection that
    drops and is back at the first retry has none. Times are measured on the monotonic clock, so a
    clock correction after a start can't look like a long outage."""
    def __init__(self):
        self.began, self.failure = time.monotonic(), None  # began is None while connected
        self.last = None
        self.reached = False  # whether the current attempt got a working connection

    def resume(self):
        """Carry on with the outage a restarted connector process was in."""
        try:
            saved = json.loads(STATUS_PATH.read_text(encoding="utf-8"))
            now, updated = time.time(), float(saved["updated_at"])
            if not 0 <= now - updated <= OUTAGE_RESUME:
                return
            since = updated
            if saved["connection"] != "connected":
                since = min(updated, float(saved.get("offline_since", updated)))
                self.failure = valid_kind(saved.get("failure"))
            self.began = time.monotonic() - (now - since)
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            pass

    def down(self):
        if self.began is None:
            self.began, self.failure = time.monotonic(), None

    def failed(self, kind):
        self.down()
        self.failure = kind

    def up(self):
        self.reached = True
        if self.began is not None and self.failure:
            self.last = {"since": self.since(), "until": time.time(), "failure": self.failure}
        self.began = self.failure = None

    def since(self):
        return time.time() - (time.monotonic() - self.began)

    def status(self):
        if self.began is None:
            return {"last_outage": self.last} if self.last else {}
        return {"offline_since": self.since(), **({"failure": self.failure} if self.failure else {})}


OUTAGE = Outage()


def write_runtime_status(connection, forwarding_enabled=False, error=None):
    if connection == "connected":
        OUTAGE.up()
    else:
        OUTAGE.down()
    try:
        value = {"connection": connection, "forwarding_enabled": bool(forwarding_enabled), "updated_at": time.time(),
                 **OUTAGE.status()}
        if error:
            value["error"] = error
        temporary = STATUS_PATH.with_suffix(".tmp")
        temporary.write_text(json.dumps(value, separators=(",", ":")), encoding="utf-8")
        os.chmod(temporary, 0o600)
        os.replace(temporary, STATUS_PATH)
    except OSError:
        LOG.warning("Could not update local connection status")

def runtime_status():
    capabilities = next(line.split()[1] for line in Path('/proc/self/status').read_text().splitlines() if line.startswith('CapEff:'))
    mounts = [line.split(' - ')[0].split() for line in Path('/proc/self/mountinfo').read_text().splitlines()]
    key_stat = TOKEN_PATH.stat()
    return {
        'non_root': os.getuid() == 10001,
        'no_capabilities': int(capabilities, 16) == 0,
        'no_ha_config': not any(Path(path).exists() for path in ('/homeassistant', '/config', '/host')),
        'no_supervisor_token': not any(os.environ.get(name) for name in ('SUPERVISOR_TOKEN', 'HASSIO_TOKEN', 'HOME_TUNNEL_SUPERVISOR_TOKEN')),
        'no_docker_socket': not Path('/var/run/docker.sock').exists(),
        'secrets_readonly': any(fields[4] == '/secrets' and 'ro' in fields[5].split(',') for fields in mounts),
        'key_private': key_stat.st_uid == 10001 and key_stat.st_mode & 0o777 == 0o600,
    }

def verify_runtime(status):
    if not status or not all(status.values()):
        raise ProtocolError('runtime isolation check failed')

VERSION_PATH = "/_pair.ashx?action=version"


def traces(target):
    trace = aiohttp.TraceConfig()
    async def start(session, context, params):
        value = params.url
        if target == "local":
            if value.origin() != URL(LOCAL).origin() or value.user or value.password:
                raise ProtocolError("destination rejected")
        elif target == "probe":
            if (value.origin() != URL(ORIGIN).origin() or value.user or value.password
                    or value.path != "/" or value.fragment
                    or not re.fullmatch(r"amdeploy_probe=[0-9a-f]{32}", value.raw_query_string)):
                raise ProtocolError("public check destination rejected")
        elif target == "version":
            if str(value) != ORIGIN + VERSION_PATH:
                raise ProtocolError("relay destination rejected")
        elif str(value) != REMOTE:
            raise ProtocolError("relay destination rejected")
    async def redirect(session, context, params):
        raise ProtocolError("redirect rejected")
    trace.on_request_start.append(start)
    trace.on_request_redirect.append(redirect)
    return trace

async def bounded_read(content, maximum):
    body = bytearray()
    async for block in content.iter_chunked(65536):
        if len(body) + len(block) > maximum:
            raise ProtocolError("response too large")
        body.extend(block)
    return bytes(body)

def forward_client_ip():
    """Whether the `forward_client_ip` option is on. The service passes it in the environment, since
    this process can't read the app's options file; OPTIONS covers runs outside the app."""
    return os.environ.get("HOME_TUNNEL_FORWARD_CLIENT_IP") == "1" or OPTIONS.get("forward_client_ip") is True


def forwarded(message):
    """The request's headers plus the visitor's address as X-Forwarded-For, so Home Assistant sees who
    is calling instead of this app (for "Local network only" users, login bans and its logs). The
    relay takes the address from the socket, never from a header; visitors can't send X-Forwarded-For
    themselves (it isn't in policy.HEADERS). Off unless the `forward_client_ip` option is on: Home
    Assistant answers 400 to any request carrying the header until this app is in its trusted_proxies."""
    headers = dict(message["headers"])
    if forward_client_ip() and message.get("client_ip"):
        headers["X-Forwarded-For"] = message["client_ip"]
    return headers


LOGIN_FLOW_PATH = re.compile(r"/auth/login_flow(?:/([0-9A-Za-z_-]{8,64}))?(?:\?.*)?")
LOGIN_OBSERVE_MAX = 16 * 1024


def observe_login(message, step, status, body):
    """Notice Home Assistant's login screen finishing, so a sign-in alert means a new login rather
    than a known app reconnecting from a new network. Reads only the public client id from the
    flow's first request and the "type" of HA's answers; never usernames, passwords, codes or the
    authorization code HA returns."""
    if status != 200 or len(body) > LOGIN_OBSERVE_MAX:
        return
    try:
        answer = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        return
    if not isinstance(answer, dict):
        return
    try:
        if step.group(1) is None:
            request = json.loads(payload(message["body"], LOGIN_OBSERVE_MAX) or b"{}")
            client_id = request.get("client_id") if isinstance(request, dict) else None
            METRICS.login_flow_started(answer.get("flow_id"), client_id)
            if answer.get("type") != "create_entry":
                return
        elif answer.get("type") != "create_entry":
            return
        METRICS.login_completed(step.group(1) or answer.get("flow_id"), message.get("client_ip", "unknown"),
                                message["headers"].get("user-agent"))
    except Exception:
        LOG.warning("Could not record a Home Assistant login")


async def refresh_country_guard():
    """Keep the country guard's policy and database current. The database parse is heavy, so it runs
    in a thread; the per-request check itself (GUARD.denied) stays a pure in-memory lookup."""
    while True:
        GUARD.reload_policy()
        await asyncio.to_thread(GUARD.reload_db)
        await asyncio.sleep(COUNTRY_REFRESH_INTERVAL)


class Frame:
    """One message waiting to be written to the relay."""
    __slots__ = ("message", "written", "done")

    def __init__(self, message, done=None):
        self.message, self.done = message, done
        # True once the message was handed to the transport. The relay then gets it whole, even if
        # whoever sent it stopped waiting.
        self.written = False

    def finish(self, error=None):
        if self.done is not None and not self.done.done():
            if error is None:
                self.done.set_result(None)
            else:
                self.done.set_exception(error)


class LocalSocket:
    """One browser's WebSocket to Home Assistant, with the messages waiting for it in order.

    `job` is its websocket() task, which owns `sender`, the only task that sends to the socket."""
    def __init__(self, connection_id, socket, job):
        self.id, self.socket, self.job = connection_id, socket, job
        self.sender = None
        self.waiting = deque()  # (kind, data, cost); None means close. The first one may be being sent.
        self.queued = 0
        self.wake = asyncio.Event()
        self.deadline = None  # timer that runs once the browser closed the socket
        self.ended = False  # given up: nothing more is delivered

    def put(self, item):
        self.waiting.append(item)
        self.queued += item[2] if item else 0
        self.wake.set()

    def sent(self):
        if self.waiting:  # empty when the session was dropped during the send
            self.queued -= self.waiting.popleft()[2]

    def drop(self):
        self.waiting.clear()
        self.queued = 0

    def abort(self):
        """Cut the connection if it was given up or Home Assistant isn't reading. Closing a transport
        waits for its unsent data, so a stuck one would stay open for as long as the other end likes."""
        transport = getattr(getattr(self.socket, "_writer", None), "transport", None)
        if transport is not None and (self.ended or transport.get_write_buffer_size()):
            transport.abort()


async def relay_accepts_key(addresses):
    """Whether the relay at these addresses knows this connector's key."""
    try:
        token = token_from_file(TOKEN_PATH)
        async with aiohttp.ClientSession(
            connector=relaydns.relay_connector(relaydns.Route(addresses), force_close=True, limit=1),
            timeout=aiohttp.ClientTimeout(total=PUBLIC_CHECK_TIMEOUT, connect=5),
            cookie_jar=aiohttp.DummyCookieJar(), trust_env=False, trace_configs=[traces("version")],
        ) as session:
            async with session.post(ORIGIN + VERSION_PATH, json={}, headers={"Authorization": f"Bearer {token}"},
                                    ssl=TLS, allow_redirects=False) as response:
                body = await bounded_read(response.content, 65536)
                answer = json.loads(body) if response.status == 200 else None
                return isinstance(answer, dict) and "version" in answer
    except (aiohttp.ClientError, TimeoutError, OSError, ValueError):
        return False


class Connector:
    def __init__(self, tunnel, local, on_answer=None):
        self.tunnel, self.local = tunnel, local
        self.on_answer = on_answer  # called once, at the relay's first pong
        self.sockets, self.jobs = {}, {}  # sockets: the open LocalSocket of each id
        self.closing = {}  # id -> LocalSocket (None if it never connected), oldest first, until its job ends
        # One task writes to the relay: notices (heartbeats, refusals, aborts, closes) before data.
        self.notices, self.data = deque(), deque()
        self.writer = None
        self.writing = self.stopped = False
        self.http_acks = {}
        self.last_pong = time.monotonic()
        self.started = self.last_pong
        self.frames_in = self.frames_out = self.bytes_in = self.bytes_out = 0
        self.probe_path = None
        self.probe_seen = False
        self.probe_returned = False  # whether the last probe came back through this tunnel
        self.other_server = False
        self.check_failure = None

    def queue(self, message):
        """Queue page data. Pass the frame to sent() to wait for it."""
        frame = Frame(message, asyncio.get_running_loop().create_future())
        if self.stopped:
            frame.finish(ConnectionError("tunnel closed"))
        else:
            self.data.append(frame)
            self.start_writer()
        return frame

    async def sent(self, frame):
        """Wait until the frame is written. After SEND_TIMEOUT only this frame is given up: it leaves
        the queue, or if it was already being written it still reaches the relay (frame.written)."""
        try:
            async with asyncio.timeout(SEND_TIMEOUT):
                await frame.done
        finally:
            if not frame.written and frame in self.data:
                self.data.remove(frame)

    async def send(self, message):
        await self.sent(self.queue(message))

    def post(self, message):
        """Queue a small notice ahead of page data, without waiting for it."""
        if not self.stopped:
            self.notices.append(Frame(message))
            self.start_writer()

    def post_once(self, message):
        """Like post(), unless the same notice is still waiting."""
        if not any(frame.message == message for frame in self.notices):
            self.post(message)

    def refuse(self, message, status):
        """Turn a request away without holding up the receive loop."""
        if len(self.notices) >= MAX_NOTICES:
            LOG.warning("Relay is not reading; refusal dropped")  # the relay times the request out itself
            return
        self.post({"type": "http_response", "id": message["id"], "status": status, "headers": {}, "body": ""}
                  if message["type"] == "http" else {"type": "ws_close", "id": message["id"]})

    def start_writer(self):
        if not self.writing:
            self.writing = True
            self.writer = asyncio.Task(self.write(), loop=asyncio.get_running_loop(), eager_start=True)

    async def write(self):
        """Write queued frames until none are left. Only this task writes messages to the tunnel, and
        only the end of the tunnel cancels it: aiohttp shares one drain waiter per connection, so
        cancelling one blocked send would also cancel every later one."""
        frame = None
        try:
            while self.notices or self.data:
                frame = (self.notices or self.data).popleft()
                frame.written = True
                try:
                    await self.tunnel.send_json(frame.message)
                except (ConnectionError, aiohttp.ClientError):
                    raise
                except Exception as error:
                    LOG.warning("Relay frame not sent (%s)", type(error).__name__)
                    frame.written = False
                    frame.finish(error)
                    continue
                self.frames_out += 1
                if frame.message["type"] == "ws_data":
                    self.bytes_out += len(payload(frame.message["data"], MAX_WS))
                frame.finish()
            self.writing = False
        except BaseException as error:
            # The transport is broken, or the tunnel is ending.
            frame.finish(ConnectionError("tunnel closed"))
            closing = self.stopped
            self.stop_sending()
            if not closing:
                LOG.warning("Tunnel transport failed (%s)", type(error).__name__)
                await self.tunnel.close()
            if isinstance(error, asyncio.CancelledError):
                raise

    def stop_sending(self):
        """Fail everything still queued and accept nothing more."""
        self.stopped = True
        for frame in self.data:
            frame.finish(ConnectionError("tunnel closed"))
        self.data.clear()
        self.notices.clear()

    async def http(self, message):
        start = end = None
        try:
            headers = forwarded(message)
            if message["method"] in {"GET", "HEAD"} and message["path"].startswith(("/local/", "/static/", "/frontend_")):
                headers["Accept-Encoding"] = "gzip"
            login_step = LOGIN_FLOW_PATH.fullmatch(message["path"]) if message["method"] == "POST" else None
            if login_step:
                headers["Accept-Encoding"] = "identity"  # small JSON; keeps it readable for observe_login
            # A live stream (an MJPEG camera, server-sent events) carries no Content-Length and never
            # ends. The session's overall timeout would cut it off, so this request is bounded by an
            # idle read timeout only; it still has to connect within a fixed window.
            timeout = aiohttp.ClientTimeout(total=None, connect=10, sock_connect=10, sock_read=30)
            async with self.local.request(message["method"], URL(local_url(message["path"]), encoded=True), headers=headers, data=payload(message["body"], MAX_HTTP), allow_redirects=False, auto_decompress=False, timeout=timeout) as response:
                encoding = response.headers.get("Content-Encoding", "identity").lower()
                content_type = response.headers.get("Content-Type", "").lower()
                has_length = "Content-Length" in response.headers
                length = int(response.headers.get("Content-Length", "0"))
                if response.status in {301, 302, 303, 307, 308} or encoding not in {"identity", "gzip"} or length > MAX_RESPONSE:
                    raise ProtocolError("upstream response rejected")
                # A body with no Content-Length and a streaming content type (an MJPEG camera, SSE) is
                # relayed chunk by chunk as it arrives and is never capped at MAX_RESPONSE, so a live
                # stream plays for as long as the viewer keeps it open instead of being buffered until
                # it fails. Compressed or over-size bodies still stream through the same bounded path.
                live_stream = not has_length and (content_type.startswith("multipart/x-mixed-replace") or content_type.startswith("text/event-stream"))
                if encoding == "gzip" or length > MAX_HTTP or live_stream:
                    start = self.queue({"type":"http_start", "id":message["id"], "status":response.status, "headers":{k:v for k,v in response.headers.items() if k.lower() in RESPONSE_HEADERS}})
                    await self.sent(start)
                    total = decoded = sequence = 0
                    inflater = zlib.decompressobj(16 + zlib.MAX_WBITS) if encoding == "gzip" and message["method"] != "HEAD" and response.status not in {204,304} else None
                    async for block in response.content.iter_chunked(HTTP_CHUNK):
                        total += len(block)
                        if not live_stream and total > MAX_RESPONSE: raise ProtocolError("response too large")
                        if inflater:
                            remaining = block
                            while remaining:
                                decoded += len(inflater.decompress(remaining, min(1024*1024, MAX_RESPONSE-decoded+1)))
                                if decoded > MAX_RESPONSE: raise ProtocolError("decoded response too large")
                                remaining = inflater.unconsumed_tail
                            if inflater.unused_data: raise ProtocolError("trailing gzip data")
                        event = asyncio.Event(); self.http_acks[message["id"]] = (sequence,event)
                        await self.send({"type":"http_chunk", "id":message["id"], "sequence":sequence, "body":base64.b64encode(block).decode()})
                        async with asyncio.timeout(10): await event.wait()
                        sequence += 1
                    if inflater and not inflater.eof: raise ProtocolError("incomplete gzip response")
                    end = self.queue({"type":"http_end", "id":message["id"], "sequence":sequence})
                    await self.sent(end)
                    return
                body = await bounded_read(response.content, MAX_HTTP)
                if login_step:
                    observe_login(message, login_step, response.status, body)
                reply = {"type": "http_response", "id": message["id"], "status": response.status, "headers": {key: value for key, value in response.headers.items() if key.lower() in RESPONSE_HEADERS}, "body": base64.b64encode(body).decode()}
        except Exception:
            LOG.warning("HTTP relay failed")
            # The relay drops the tunnel on an abort for a response that hasn't started or has ended.
            if start is None or not start.written:
                self.refuse(message, 502)
            elif end is None or not end.written:
                self.post({"type":"http_abort", "id":message["id"]})
            return
        finally:
            self.http_acks.pop(message["id"], None)
        frame = self.queue(reply)
        try:
            await self.sent(frame)
        except Exception:
            LOG.warning("HTTP reply not sent in time")
            if not frame.written:
                self.refuse(message, 502)

    @property
    def local_queued(self):
        return sum(session.queued for session in self.sessions())

    def sessions(self):
        return [*self.sockets.values(), *(session for session in self.closing.values() if session)]

    def enqueue(self, session, kind, data):
        """Queue a browser's message for Home Assistant, without waiting. A socket with nothing waiting
        always gets its message accepted; when the shared limit is reached, the one with the most
        waiting ends, so a slow socket can't use up the space of one that keeps up."""
        cost = max(len(data), LOCAL_MIN_COST)
        if session.queued and session.queued + cost > LOCAL_QUEUE_LIMIT:
            LOG.warning("Browser socket queue full; closing only its session")
            self.end(session)
            return
        while self.local_queued + cost > LOCAL_QUEUE_TOTAL:
            holders = [other for other in self.sessions() if other.queued]
            if not holders:
                break
            largest = max(holders, key=lambda other: other.queued + (cost if other is session else 0))
            LOG.warning("Browser socket queues full; closing only the largest session")
            self.end(largest)
            if largest is session:
                return
        session.put((kind, data, cost))

    async def deliver(self, session):
        """The only sender of one Home Assistant socket: its messages in order, then the close."""
        try:
            while True:
                while not session.waiting:
                    session.wake.clear()
                    await session.wake.wait()
                if session.waiting[0] is None:
                    await session.socket.close()  # bounded by session.deadline
                    return
                kind, data, _ = session.waiting[0]
                async with asyncio.timeout(LOCAL_SEND_TIMEOUT):
                    if kind == "binary":
                        await session.socket.send_bytes(data)
                    else:
                        await session.socket.send_str(data.decode())
                session.sent()  # it stays counted until here
                await asyncio.sleep(0)  # a send that needn't wait doesn't yield; a long queue has to
        except Exception:
            LOG.info("Browser socket unavailable; closing only its session")
            self.end(session)

    def end(self, session):
        """Give up on one session: drop its queue at once and have its job cut the connection."""
        if not session.ended:
            session.ended = True
            session.drop()
            self.retire(session.id, session)
            session.job.cancel()

    def retire(self, connection_id, session):
        """Stop counting a session as open. It ignores later frames and has a bounded time to close."""
        self.sockets.pop(connection_id, None)
        if connection_id not in self.closing:
            self.closing[connection_id] = session
            closing = [other for other in self.closing.values() if other and not other.ended]
            if len(closing) > MAX_CLOSING:
                self.end(closing[0])

    def close_socket(self, connection_id):
        """The browser closed its socket: deliver what it sent before that, then close."""
        session = self.sockets.get(connection_id)
        if session:
            session.put(None)
            session.deadline = asyncio.get_running_loop().call_later(LOCAL_SEND_TIMEOUT, self.end, session)
            self.retire(connection_id, session)
        elif connection_id not in self.closing and self.jobs.get(connection_id, ("",))[0] == "ws_open":
            self.retire(connection_id, None)  # still connecting
            self.jobs[connection_id][1].cancel()

    async def finish(self, session):
        """Close a session's socket. However this ends, no sender, queued bytes or connection is left."""
        try:
            if session.deadline and not session.ended and not self.stopped:
                await asyncio.wait([session.sender])
        finally:
            self.retire(session.id, session)
            if session.deadline:
                session.deadline.cancel()
            session.drop()
            session.sender.cancel()
            session.abort()
            try:
                await asyncio.wait([session.sender])
                # After an abort this only releases the connection, which needs no waiting.
                async with asyncio.timeout(0 if session.ended else LOCAL_CLOSE_TIMEOUT):
                    await session.socket.close()
            except Exception:
                LOG.info("Browser socket did not close in time")
            finally:
                session.abort()

    async def websocket(self, message):
        connection_id = message["id"]
        session = None
        # The relay sends the browser's address with every socket; its User-Agent says what device it is.
        if "client_ip" in message:
            METRICS.observe_device(message["client_ip"], message["headers"].get("user-agent"))
        try:
            async with asyncio.timeout(10):
                socket = await self.local.ws_connect(URL(local_url(message["path"]), encoded=True), headers=forwarded(message), max_msg_size=MAX_WS, heartbeat=30, compress=0, timeout=aiohttp.ClientWSTimeout(ws_receive=90, ws_close=5))
            auth_observed = False
            session = LocalSocket(connection_id, socket, asyncio.current_task())
            session.sender = asyncio.create_task(self.deliver(session))
            self.sockets[connection_id] = session
            await self.send({"type": "ws_ready", "id": connection_id})
            async for frame in socket:
                if frame.type in (aiohttp.WSMsgType.TEXT, aiohttp.WSMsgType.BINARY):
                    data = frame.data.encode() if isinstance(frame.data, str) else frame.data
                    if len(data) > MAX_WS:
                        raise ProtocolError("WebSocket response too large")
                    # Display HA's existing authentication result, never inspect credentials.
                    if not auth_observed and frame.type == aiohttp.WSMsgType.TEXT and len(data) < 4096:
                        try:
                            result = json.loads(frame.data)
                        except (ValueError, TypeError):
                            result = None
                        if isinstance(result, dict) and result.get("type") == "auth_ok":
                            auth_observed = True
                            METRICS.authenticated(connection_id, message.get("client_ip", "unknown"))
                    if session.deadline:
                        continue  # the browser is gone; keep reading so that Home Assistant can too
                    await self.send({"type": "ws_data", "id": connection_id, "kind": "text" if frame.type == aiohttp.WSMsgType.TEXT else "binary", "data": base64.b64encode(data).decode()})
                elif frame.type == aiohttp.WSMsgType.ERROR:
                    raise ProtocolError("WebSocket failed")
        except Exception:
            LOG.warning("WebSocket relay closed")
        finally:
            METRICS.closed(connection_id)
            self.post({"type": "ws_close", "id": connection_id})
            if session:
                await self.finish(session)

    def spawn(self, message, coroutine):
        request_id = message["id"]
        if request_id in self.jobs:
            coroutine.close()
            raise ProtocolError("duplicate request id")
        task = asyncio.create_task(coroutine)
        self.jobs[request_id] = (message["type"], task)
        def done(task):
            self.jobs.pop(request_id, None)
            self.closing.pop(request_id, None)
            # One request's failure is never a reason to drop the tunnel for everyone.
            if not task.cancelled() and task.exception():
                LOG.warning("Relay task ended (%s)", type(task.exception()).__name__)
        task.add_done_callback(done)

    async def dispatch(self, raw):
        message = parse(raw)
        now = time.monotonic()
        kind = message["type"]
        if kind == "http_ack":
            pending = self.http_acks.get(message["id"])
            if pending and pending[0] == message["sequence"]: pending[1].set()
            return
        self.frames_in += 1
        if kind == "ws_data":
            self.bytes_in += len(payload(message["data"], MAX_WS))
        if kind == "telemetry":
            write_runtime_status("connected", message["stats"].get("forwarding_enabled") == 1)
            for event in message["events"]:
                LOG.info("HTTP %s", json.dumps(event, separators=(",", ":")))
            stats = {**message["stats"], "connector_uptime_seconds": int(now-self.started), "local_http_jobs": sum(kind == "http" for kind, _ in self.jobs.values()),
                "local_websockets": len(self.sockets), "tunnel_frames_in": self.frames_in, "tunnel_frames_out": self.frames_out,
                "websocket_bytes_to_ha": self.bytes_in, "websocket_bytes_from_ha": self.bytes_out}
            LOG.info("STATS %s", json.dumps(stats, separators=(",", ":")))
            if AUDIT is not None:
                try:
                    for event in message["events"]:
                        AUDIT.write({"time": time.time(), "event": "request", **event})
                    AUDIT.write({"time": time.time(), "event": "health", "stats": stats})
                    METRICS.audit_ok = True
                except (OSError, ValueError):
                    METRICS.audit_ok = False
                    raise ProtocolError("audit storage unavailable")
            METRICS.update(message, stats)
            return
        if kind in {"http", "ws_open"}:
            probe = kind == "http" and message["method"] == "GET" and message["path"] == self.probe_path
            if probe:
                self.probe_seen = True
            # Country rules are enforced here, per request: deny a blocked country instead of
            # forwarding to Home Assistant, without ever creating a per-address block. Never the probe.
            if not probe:
                code = GUARD.denied(message.get("client_ip"))
                if code:
                    METRICS.country_denied(message.get("client_ip"), code, message.get("path"))
                    self.refuse(message, 403)
                    return
            jobs = [job_id for job_id, (job_kind, _) in self.jobs.items() if job_kind == kind]
            if kind == "http":
                full = len(jobs) >= MAX_HTTP_JOBS
            else:  # a reloaded page opens its sockets while the old ones may still be closing
                full = sum(job_id not in self.closing for job_id in jobs) >= MAX_WEBSOCKETS or len(jobs) >= MAX_SESSIONS
            if full:
                self.refuse(message, 503)
                return
            self.spawn(message, self.http(message) if kind == "http" else self.websocket(message))
        elif kind == "pong":
            self.last_pong = now
            RETRY.reset()  # the relay answered, so however this session ends, retry soon
            if self.on_answer:
                self.on_answer()
                self.on_answer = None
        elif kind == "ws_close":
            self.close_socket(message["id"])
        elif kind == "ws_data":
            # parse() has validated the data, so malformed protocol still fails closed. From here on a
            # problem only concerns this one socket, and the receive loop never waits for it.
            session = self.sockets.get(message["id"])
            if session:
                self.enqueue(session, message["kind"], payload(message["data"], MAX_WS))

    async def heartbeat(self):
        while True:
            await asyncio.sleep(HEARTBEAT_INTERVAL)
            if not METRICS.audit_ok or time.monotonic() - self.last_pong > PONG_TIMEOUT:
                await self.tunnel.close()
                return
            # Never wait for these: a relay that is slow to read is not a dead one, and the check
            # above has to keep running to tell the two apart.
            self.post_once({"type": "ping"})
            # Renew relay readiness after live telemetry and audit storage are healthy.
            if METRICS.forwarding_ready():
                self.post_once({"type": "connector_ready"})

    async def check_public(self, session):
        # A fresh request must return through THIS transport. A 200 from another
        # IIS worker (or a cache) cannot validate a stranded WebSocket connection.
        self.probe_path = "/?amdeploy_probe=" + secrets.token_hex(16)
        self.probe_seen = False
        self.check_failure = None
        try:
            async with session.get(ORIGIN + self.probe_path, ssl=TLS, allow_redirects=False,
                                   headers={"Cache-Control": "no-cache, no-store", "Accept-Encoding": "identity"}) as response:
                await bounded_read(response.content, 65536)
                if response.status != 200:
                    self.check_failure = http_failure(response.status)
                elif not self.probe_seen:
                    self.check_failure = "other"  # something else answered for this address
                return self.check_failure is None
        except aiohttp.ClientConnectorDNSError:
            # No fresh lookup and no remembered address: the check never left the house, so it says
            # nothing about this tunnel. Dropping it would lose a connection we could not remake.
            self.check_failure = "lookup"
            return None
        except (aiohttp.ClientError, TimeoutError, ProtocolError) as error:
            self.check_failure = failure_kind(error)
            return False
        finally:
            self.probe_returned = self.probe_seen
            self.probe_path = None
            self.probe_seen = False

    async def check_routes(self):
        """The public check at the looked-up address and, if another server answered there, at the last
        address that worked. An outdated DNS answer says nothing about this tunnel, so it stays up as
        long as the check comes back through it there. The exception is a relay that moved: when the
        looked-up one accepts our key, visitors go there and so must the tunnel."""
        first = healthy = None
        for route in relaydns.routes(URL(ORIGIN).raw_host):
            first = first or route
            # Never reuse the transport's HTTP connection or cached DNS: the
            # check must exercise the hosting instance receiving new visitors.
            async with aiohttp.ClientSession(
                connector=relaydns.relay_connector(route, force_close=True, limit=1),
                timeout=aiohttp.ClientTimeout(total=PUBLIC_CHECK_TIMEOUT, connect=5),
                cookie_jar=aiohttp.DummyCookieJar(), trust_env=False,
                trace_configs=[traces("probe")], auto_decompress=False,
            ) as session:
                healthy = await self.check_public(session)
            if healthy is not False or self.probe_returned:
                break
        other_server = bool(healthy) and route is not first
        if other_server and await relay_accepts_key(first.addresses):
            self.check_failure = "other"
            return False
        if other_server != self.other_server:
            self.other_server = other_server
            if other_server:
                LOG.warning("The relay's name leads to another server; keeping the tunnel, which still works")
            else:
                LOG.info("The relay's name no longer leads to another server")
        return healthy

    async def watch_public(self):
        try:
            await asyncio.sleep(PUBLIC_CHECK_START_DELAY)
            while True:
                if METRICS.forwarding_ready():
                    healthy = await self.check_routes()
                    if healthy is None:
                        LOG.warning("Public tunnel check skipped (name lookup failed)")
                    else:
                        METRICS.public_checked(healthy)
                    if healthy is False:
                        LOG.warning("Public tunnel check failed (%s, %s/%s)", label(self.check_failure), METRICS.public_check_failures, PUBLIC_CHECK_FAILURES)
                    if METRICS.public_check_failures >= PUBLIC_CHECK_FAILURES:
                        METRICS.automatic_reconnects += 1
                        if AUDIT is not None:
                            AUDIT.write({"time": time.time(), "event": "public_path_reconnect"})
                        LOG.warning("Public tunnel unavailable; reconnecting transport")
                        await self.tunnel.close()
                        return
                await asyncio.sleep(PUBLIC_CHECK_INTERVAL)
        except Exception as error:
            # An unexpected checker/audit failure must not leave a permanently
            # unverified connection running. Never log URLs or exception text.
            LOG.warning("Public tunnel checker unavailable (%s); reconnecting", type(error).__name__)
            await self.tunnel.close()

    async def run(self):
        heartbeat = asyncio.create_task(self.heartbeat())
        public_check = asyncio.create_task(self.watch_public())
        country = asyncio.create_task(refresh_country_guard())
        try:
            async for frame in self.tunnel:
                if frame.type != aiohttp.WSMsgType.TEXT:
                    raise ProtocolError("invalid transport frame")
                await self.dispatch(frame.data)
        finally:
            heartbeat.cancel()
            public_check.cancel()
            country.cancel()
            self.stop_sending()
            pending = [task for _, task in list(self.jobs.values())]
            if self.writer is not None:
                pending.append(self.writer)
            for task in pending:
                task.cancel()
            await asyncio.gather(heartbeat, public_check, country, *pending, return_exceptions=True)
            self.sockets.clear()

async def connect():
    if AUDIT is None:
        raise ProtocolError("audit storage not initialized")
    try:
        AUDIT.write({"time": time.time(), "event": "connection_check"})
        METRICS.audit_ok = True
    except (OSError, ValueError):
        METRICS.audit_ok = False
        raise ProtocolError("audit storage unavailable")
    token = token_from_file(TOKEN_PATH)
    write_runtime_status("connecting")
    METRICS.updated = None
    METRICS.public_verified_at = None
    METRICS.public_check_failures = 0
    failure = None
    for number, route in enumerate(relaydns.routes(URL(REMOTE).raw_host)):
        if number:
            LOG.warning("No relay accepted the connector at the looked-up address (%s); trying the last one that worked",
                        label(failure_kind(failure)) if failure else "no answer")
        answered, failure = await session(route, token)
        if answered:
            break
    if failure:
        raise failure

async def session(route, token):
    """One tunnel session. Returns whether the relay ever answered, and the error that ended it, if any."""
    answered = False
    timeout = aiohttp.ClientTimeout(total=45, connect=10, sock_read=30)
    try:
        async with aiohttp.ClientSession(timeout=timeout, cookie_jar=aiohttp.DummyCookieJar(), trust_env=False, trace_configs=[traces("local")], skip_auto_headers={"Accept-Encoding"}) as local:
            async with aiohttp.ClientSession(connector=relaydns.relay_connector(route), timeout=aiohttp.ClientTimeout(total=30, connect=10, sock_connect=RELAY_CONNECT_TIMEOUT), cookie_jar=aiohttp.DummyCookieJar(), trust_env=False, trace_configs=[traces("remote")]) as remote:
                async with remote.ws_connect(REMOTE, headers={"Authorization": f"Bearer {token}"}, ssl=TLS, heartbeat=20, max_msg_size=MAX_FRAME, compress=0, timeout=aiohttp.ClientWSTimeout(ws_receive=90, ws_close=5)) as tunnel:
                    peer = tunnel.get_extra_info("peername")

                    def on_answer():
                        nonlocal answered
                        answered = True
                        if peer:
                            relaydns.RESOLVER.remember(URL(REMOTE).raw_host, [peer[0]])
                    LOG.info("Tunnel connected")
                    METRICS.connected = True
                    try:
                        await Connector(tunnel, local, on_answer).run()
                    finally:
                        METRICS.connected = False
                        METRICS.sessions.clear()
                        write_runtime_status("disconnected")
    except Exception as error:
        return answered, error
    return answered, None

async def main():
    global AUDIT
    AUDIT = AuditLog()
    runner = None
    try:
        metrics_token = os.environ.get("HOME_TUNNEL_METRICS_TOKEN", "") or token_from_file(METRICS_TOKEN_PATH)
        if not re.fullmatch(r"[0-9a-f]{64}", metrics_token):
            raise ProtocolError("missing or invalid metrics token")
    except (OSError, ProtocolError):
        LOG.warning("Metrics endpoint disabled; configure a private metrics token to enable dashboard telemetry")
    else:
        runner = web.AppRunner(application(METRICS, metrics_token), access_log=None)
        await runner.setup()
        await web.TCPSite(runner, "0.0.0.0", 8100).start()
        LOG.info("Read-only metrics endpoint ready on the app network")
    OUTAGE.resume()
    try:
        await reconnect()
    finally:
        if runner is not None:
            await runner.cleanup()
        AUDIT.close()

async def reconnect():
    RETRY.reset()
    while True:
        OUTAGE.reached, failure = False, "other"
        try:
            await connect()
            LOG.warning("Tunnel closed; reconnecting")
        except Exception as error:
            failure = failure_kind(error)
            LOG.warning("Tunnel unavailable (%s, %s); retrying", label(failure), type(error).__name__)
        if not OUTAGE.reached:
            OUTAGE.failed(failure)
            write_runtime_status("disconnected")
        await asyncio.sleep(RETRY.next() + random.uniform(0, 1))

async def run_until_stopped():
    """Handle HA's Stop signal even when Python is the container's PID 1."""
    loop = asyncio.get_running_loop()
    task = asyncio.current_task()
    loop.add_signal_handler(signal.SIGTERM, task.cancel)
    try:
        await main()
    except asyncio.CancelledError:
        LOG.info("Tunnel stopped; connections and readiness closed")
    finally:
        loop.remove_signal_handler(signal.SIGTERM)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    try:
        checks = runtime_status()
        verify_runtime(checks)
    except Exception as error:
        if 'checks' in globals():
            LOG.error('Runtime check results: %s', checks)
        else:
            LOG.error('Runtime check could not complete: %s', type(error).__name__)
        LOG.error('Runtime isolation verification failed; connector will not start')
        raise SystemExit(1)
    LOG.info('Runtime isolation verified: non-root, no capabilities or HA config mounts, private connector key')
    asyncio.run(run_until_stopped())
