"""A rejected metrics token starts reauthentication, and only a working replacement is saved."""
import asyncio
import importlib
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

import aiohttp

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "home_tunnel_reauth_under_test"


class ConfigEntryAuthFailed(Exception):
    pass


class UpdateFailed(Exception):
    pass


class DataUpdateCoordinator:
    def __class_getitem__(cls, item):
        return cls

    def __init__(self, hass, *, config_entry, **kwargs):
        self.config_entry = config_entry


class ConfigFlow:
    """The few ConfigFlow helpers the token steps use."""

    def __init_subclass__(cls, domain=None, **kwargs):
        super().__init_subclass__(**kwargs)

    def _get_reauth_entry(self):
        return self.entry

    def async_show_form(self, *, step_id, data_schema, errors):
        return {"type": "form", "step_id": step_id, "errors": errors}

    def async_update_reload_and_abort(self, entry, *, data_updates):
        # Home Assistant updates the entry and schedules its reload here.
        self.updates.append((entry, data_updates))
        return {"type": "abort", "reason": "reauth_successful"}


def module(name, **attributes):
    stub = types.ModuleType(name)
    stub.__dict__.update(attributes)
    return stub


def load():
    """Import the coordinator and config flow without Home Assistant installed."""
    anything = lambda *args, **kwargs: None
    config_entries = module("homeassistant.config_entries", ConfigFlow=ConfigFlow, ConfigFlowResult=dict)
    selector = module(
        "homeassistant.helpers.selector",
        TextSelector=anything, TextSelectorConfig=anything,
        TextSelectorType=types.SimpleNamespace(PASSWORD="password"),
    )
    stubs = {
        "homeassistant": module("homeassistant", config_entries=config_entries),
        "homeassistant.config_entries": config_entries,
        "homeassistant.core": module("homeassistant.core", HomeAssistant=object),
        "homeassistant.exceptions": module("homeassistant.exceptions", ConfigEntryAuthFailed=ConfigEntryAuthFailed),
        "homeassistant.helpers": module("homeassistant.helpers", selector=selector),
        "homeassistant.helpers.selector": selector,
        "homeassistant.helpers.aiohttp_client": module(
            "homeassistant.helpers.aiohttp_client", async_get_clientsession=lambda hass: hass.session),
        "homeassistant.helpers.update_coordinator": module(
            "homeassistant.helpers.update_coordinator",
            DataUpdateCoordinator=DataUpdateCoordinator, UpdateFailed=UpdateFailed),
        "probatio": module("probatio", Schema=anything, Required=anything, Secret=anything),
        PACKAGE: module(PACKAGE, __path__=[str(ROOT / "custom_components" / "home_tunnel")]),
    }
    # patch.dict removes the stubs again, so other test files see a clean sys.modules.
    with mock.patch.dict(sys.modules, stubs):
        return (importlib.import_module(PACKAGE + ".coordinator"),
                importlib.import_module(PACKAGE + ".config_flow"))


coordinator_module, config_flow_module = load()

OLD, NEW = "a" * 64, "b" * 64
DATA = {"host": "ha-tunnel-app", "port": 8100, "token": OLD}


class Response:
    def __init__(self, status):
        self.status = status

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def raise_for_status(self):
        if self.status >= 400:
            raise aiohttp.ClientResponseError(None, (), status=self.status)

    async def json(self):
        return {"status": "online", "version": "1"}


class Session:
    def __init__(self, status):
        self.status = status
        self.requests = []

    def get(self, url, *, headers, timeout):
        self.requests.append((url, headers["Authorization"]))
        if self.status is None:
            raise aiohttp.ClientConnectionError()
        return Response(self.status)


def poll(status):
    entry = types.SimpleNamespace(data=DATA)
    coordinator = coordinator_module.HomeTunnelCoordinator(types.SimpleNamespace(session=Session(status)), entry)
    assert coordinator.config_entry is entry
    return asyncio.run(coordinator._async_update_data())


def reauth(status, user_input):
    flow = config_flow_module.HomeTunnelConfigFlow()
    flow.hass = types.SimpleNamespace(session=Session(status))
    flow.entry = types.SimpleNamespace(data=DATA)
    flow.updates = []
    step = flow.async_step_reauth(DATA) if user_input is None else flow.async_step_reauth_confirm(user_input)
    return flow, asyncio.run(step)


class CoordinatorTests(unittest.TestCase):
    def test_rejected_token_starts_reauthentication(self):
        for status in (401, 403):
            with self.subTest(status=status), self.assertRaises(ConfigEntryAuthFailed):
                poll(status)

    def test_other_failures_are_update_failures(self):
        for status in (404, 500, None):
            with self.subTest(status=status), self.assertRaises(UpdateFailed):
                poll(status)

    def test_success_returns_metrics(self):
        self.assertEqual(poll(200)["status"], "online")


class ReauthFlowTests(unittest.TestCase):
    def test_reauth_asks_for_a_token(self):
        flow, result = reauth(200, None)
        self.assertEqual(result, {"type": "form", "step_id": "reauth_confirm", "errors": {}})
        self.assertEqual(flow.hass.session.requests, [])

    def test_accepted_token_is_checked_then_saved(self):
        flow, result = reauth(200, {"token": NEW})
        self.assertEqual(result["reason"], "reauth_successful")
        self.assertEqual(flow.hass.session.requests,
                         [("http://ha-tunnel-app:8100/metrics", f"Bearer {NEW}")])
        self.assertEqual(flow.updates, [(flow.entry, {"token": NEW})])

    def test_failed_token_is_not_saved(self):
        cases = (
            (401, NEW, {"token": "invalid_token"}),
            (403, NEW, {"token": "invalid_token"}),
            (500, NEW, {"base": "cannot_connect"}),
            (None, NEW, {"base": "cannot_connect"}),
            (200, "not-a-token", {"token": "invalid_token"}),
        )
        for status, token, errors in cases:
            with self.subTest(status=status, token=token):
                flow, result = reauth(status, {"token": token})
                self.assertEqual(result, {"type": "form", "step_id": "reauth_confirm", "errors": errors})
                self.assertEqual(flow.updates, [])


if __name__ == "__main__":
    unittest.main()
