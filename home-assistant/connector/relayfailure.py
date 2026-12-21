"""Why the relay could not be reached, as one of a few fixed words.

The connector passes the word to the setup service through status.json, and both log it. It never
holds a host name, address, URL, token or exception text, so it is safe to log and show."""
import re
import socket
import ssl

import aiohttp

KIND = re.compile(r"\A(?:lookup|connect|tls|other|http_[1-5][0-9]{2})\Z")
LABELS = {"lookup": "name lookup", "connect": "connect", "tls": "TLS", "other": "other"}
EXPLANATIONS = {
    "lookup": "The relay's name could not be looked up (DNS).",
    "connect": "The app could not connect to the relay, or the connection was cut off.",
    "tls": "The relay's HTTPS certificate or encryption was not accepted (TLS).",
    "other": "The connection to the relay failed for another reason.",
}


def failure_kind(error):
    if isinstance(error, (aiohttp.ClientConnectorDNSError, socket.gaierror)):
        return "lookup"
    if isinstance(error, (aiohttp.ClientSSLError, aiohttp.ServerFingerprintMismatch, ssl.SSLError)):
        return "tls"
    if isinstance(error, aiohttp.ClientResponseError):
        # 101 means the upgrade itself was malformed, which is not an HTTP refusal.
        return http_failure(error.status) if error.status != 101 else "other"
    if isinstance(error, (aiohttp.ClientConnectionError, TimeoutError, ConnectionError)):
        return "connect"
    return "other"  # includes OSError from local files


def http_failure(status):
    return valid_kind(f"http_{status}") or "other"


def valid_kind(value):
    return value if isinstance(value, str) and KIND.fullmatch(value) else None


def label(kind):
    """For logs: "name lookup", "connect", "TLS", "HTTP 503" or "other"."""
    return LABELS.get(kind) or f"HTTP {kind[5:]}"


def explain(kind):
    """For the timeline and notifications."""
    return EXPLANATIONS.get(kind) or f"The relay's web server answered with HTTP {kind[5:]}."
