"""Thin client for the add-on's setup/management API (service.py, port 8099).

The panel's websocket commands proxy through here. Port 8099 accepts only the
bearer metrics token that the coordinator already uses for /metrics; the add-on has
no ingress and trusts no network peer without that token. Only the calls in
ALLOWED_API_CALLS are permitted, so the admin-only panel can't be turned into an
open proxy.
"""
from __future__ import annotations

import asyncio
import json as jsonlib

import aiohttp

from .const import ALLOWED_API_CALLS, API_TIMEOUT_SECONDS


class ApiError(Exception):
    """A proxied /api call failed. `status` mirrors the add-on's HTTP status."""

    def __init__(self, message: str, status: int = 502) -> None:
        super().__init__(message)
        self.status = status


class HomeTunnelApi:
    """Call the add-on's /api over the token-authed link the integration holds."""

    def __init__(self, session: aiohttp.ClientSession, host: str, port: int, token: str) -> None:
        self._session = session
        self._base = f"http://{host}:{port}/api"
        self._token = token

    async def call(self, method: str, path: str, body=None, query: dict | None = None):
        method = method.upper()
        if (method, path) not in ALLOWED_API_CALLS:
            raise ApiError(f"Call not allowed: {method} {path}", status=403)
        url = f"{self._base}/{path}"
        headers = {"Authorization": f"Bearer {self._token}"}
        kwargs: dict = {"headers": headers, "timeout": aiohttp.ClientTimeout(total=API_TIMEOUT_SECONDS)}
        if query:
            kwargs["params"] = query
        if method == "POST":
            kwargs["json"] = body if body is not None else {}
        try:
            async with self._session.request(method, url, **kwargs) as response:
                text = await response.text()
                if response.status >= 400:
                    # The add-on sends "NNN: message"; show just the message.
                    message = text.split(": ", 1)[-1].strip() or f"Request failed ({response.status})"
                    raise ApiError(message, status=response.status)
                if not text:
                    return {}
                try:
                    return jsonlib.loads(text)
                except ValueError as err:
                    raise ApiError("Add-on returned invalid JSON") from err
        except ApiError:
            raise
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise ApiError("Home Tunnel add-on is unreachable") from err
