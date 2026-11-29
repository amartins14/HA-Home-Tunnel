"""Admin-only WebSocket proxy from the panel to the add-on's setup /api.

The panel never reaches the add-on directly. It sends `home_tunnel/api` with a
method and an allow-listed path; this runs in HA core, is admin-only, and forwards
the call over the token link the integration already holds.
"""
from __future__ import annotations

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ApiError, HomeTunnelApi
from .const import CONF_HOST, CONF_TOKEN, DEFAULT_API_PORT, DOMAIN


@callback
def async_register_commands(hass: HomeAssistant) -> None:
    """Register home_tunnel/... commands. Safe to call once per HA run."""
    websocket_api.async_register_command(hass, ws_api)


@callback
def _loaded_entry(hass: HomeAssistant):
    """The single set-up Home Tunnel entry, or None."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry
    return None


@websocket_api.websocket_command(
    {
        vol.Required("type"): "home_tunnel/api",
        vol.Required("method"): vol.In(("GET", "POST")),
        vol.Required("path"): vol.All(str, vol.Length(min=1, max=64)),
        vol.Optional("body"): dict,
        vol.Optional("query"): {str: vol.Any(str, int)},
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_api(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Proxy one allow-listed /api call to the add-on and return its JSON."""
    entry = _loaded_entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "Home Tunnel is not set up")
        return
    api = HomeTunnelApi(
        async_get_clientsession(hass),
        entry.data[CONF_HOST],
        DEFAULT_API_PORT,
        entry.data[CONF_TOKEN],
    )
    try:
        result = await api.call(msg["method"], msg["path"], msg.get("body"), msg.get("query"))
    except ApiError as err:
        connection.send_error(msg["id"], "api_error", str(err))
        return
    connection.send_result(msg["id"], {"data": result})
