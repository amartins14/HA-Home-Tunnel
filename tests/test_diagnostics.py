"""Integration diagnostics must not leak the host, token, caller IPs or device labels."""
import asyncio
import importlib
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "home_tunnel_diag_under_test"


def _redact(data, keys):
    if isinstance(data, dict):
        return {k: "**REDACTED**" if k in keys else _redact(v, keys) for k, v in data.items()}
    if isinstance(data, list):
        return [_redact(v, keys) for v in data]
    return data


def load():
    """Import diagnostics.py without Home Assistant, stubbing its one HA helper."""
    for name in ("homeassistant", "homeassistant.components", "homeassistant.components.diagnostics"):
        sys.modules.setdefault(name, types.ModuleType(name))
    sys.modules["homeassistant.components.diagnostics"].async_redact_data = _redact
    package = types.ModuleType(PACKAGE)
    package.__path__ = [str(ROOT / "custom_components" / "home_tunnel")]
    sys.modules[PACKAGE] = package
    sys.modules.pop(PACKAGE + ".diagnostics", None)
    return importlib.import_module(PACKAGE + ".diagnostics")


HOST = "ha-tunnel-app.internal"
TOKEN = "a" * 64
SECRETS = ["203.0.113.7", "198.51.100.9", "Safari - iPhone", "Pixel 9", HOST, TOKEN]


class DiagnosticsTests(unittest.TestCase):
    def test_sensitive_values_do_not_appear(self):
        diagnostics = load()
        data = {
            "status": "online",
            "requests_total": 42,
            "caller_ips": [{"ip": "203.0.113.7", "devices": ["Safari - iPhone"]}],
            "signins": [{"ip": "198.51.100.9", "device": "Pixel 9"}],
            "lockdown_candidates": [{"ip": "203.0.113.7", "denied": 3}],
            "country_denials": {"PT": 2},
            "recent_requests": [{"path": "/api/", "status": 200, "label": "Pixel 9"}],
        }
        coordinator = types.SimpleNamespace(data=data)
        entry = types.SimpleNamespace(entry_id="e1", data={"host": HOST, "port": 8100, "token": TOKEN})
        hass = types.SimpleNamespace(data={"home_tunnel": {"e1": coordinator}})
        result = asyncio.run(diagnostics.async_get_config_entry_diagnostics(hass, entry))
        text = repr(result)
        for secret in SECRETS:
            self.assertNotIn(secret, text)
        self.assertEqual(result["config"]["port"], 8100)
        self.assertEqual(result["metrics"]["status"], "online")
        self.assertEqual(result["metrics"]["requests_total"], 42)
        self.assertEqual(result["metrics"]["recent_requests"], [{"path": "/api/", "status": 200}])
        for key in ("caller_ips", "signins", "lockdown_candidates", "country_denials"):
            self.assertNotIn(key, result["metrics"])

    def test_non_dict_metrics_are_empty(self):
        self.assertEqual(load().redact_metrics(None), {})


if __name__ == "__main__":
    unittest.main()
