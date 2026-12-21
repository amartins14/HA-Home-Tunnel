"""Redacted diagnostics for Home Tunnel."""
from homeassistant.components.diagnostics import async_redact_data

from .const import CONF_HOST, CONF_TOKEN, DOMAIN

TO_REDACT = {CONF_TOKEN, CONF_HOST}

# Top-level metrics that identify callers; dropped entirely.
SENSITIVE_METRICS = {
    "caller_ips",
    "signins",
    "lockdown_candidates",
    "country_denials",
}

# Keys removed at any depth of what remains (IP addresses and device labels).
SENSITIVE_KEYS = {
    "ip",
    "ips",
    "ip_address",
    "client_ip",
    "caller_ip",
    "caller_ips",
    "address",
    "device",
    "devices",
    "device_label",
    "device_labels",
    "label",
    "labels",
    "host",
}


def _scrub(value):
    if isinstance(value, dict):
        return {
            key: _scrub(item)
            for key, item in value.items()
            if not (isinstance(key, str) and key.lower() in SENSITIVE_KEYS)
        }
    if isinstance(value, (list, tuple)):
        return [_scrub(item) for item in value]
    return value


def redact_metrics(data):
    """Return metrics without caller IPs, sign-ins, lockdown, country or device data."""
    if not isinstance(data, dict):
        return {}
    kept = {key: value for key, value in data.items() if key not in SENSITIVE_METRICS}
    return _scrub(kept)


async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    return {
        "config": async_redact_data(dict(entry.data), TO_REDACT),
        "metrics": redact_metrics(coordinator.data),
    }
