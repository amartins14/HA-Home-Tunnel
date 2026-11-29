"""Constants for Home Tunnel."""
from datetime import timedelta

DOMAIN = "home_tunnel"
CONF_HOST = "host"
CONF_PORT = "port"
CONF_TOKEN = "token"
DEFAULT_PORT = 8100
UPDATE_INTERVAL = timedelta(seconds=15)
TIMEOUT_SECONDS = 5

# The setup/management API lives in service.py on 8099 (ingress-only by default; the
# integration reaches it with the same metrics token once the add-on accepts it there).
DEFAULT_API_PORT = 8099
API_TIMEOUT_SECONDS = 10

# Admin panel served from the integration's own frontend folder.
VERSION = "0.2.0"
STATIC_URL = "/home_tunnel_static"
PANEL_URL = "home-tunnel"
PANEL_TITLE = "Home Tunnel"
PANEL_ICON = "mdi:lan-connect"

# The exact add-on /api calls the panel is allowed to make, as (method, path).
# Keeping this explicit stops the admin-only panel from being turned into an open
# proxy to arbitrary paths on the add-on.
ALLOWED_API_CALLS = frozenset({
    ("GET", "status"),
    ("GET", "telemetry"),
    ("GET", "geolocation"),
    ("GET", "blocks"),
    ("GET", "history"),
    ("GET", "timeline"),
    ("GET", "notify/targets"),
    ("POST", "settings"),
    ("POST", "claim-code"),
    ("POST", "pair"),
    ("POST", "enable"),
    ("POST", "disable"),
    ("POST", "unpair"),
    ("POST", "rotate-key"),
    ("POST", "blocks"),
    ("POST", "blocks/remove"),
    ("POST", "caller-ips/clear"),
    ("POST", "notify/test"),
})
