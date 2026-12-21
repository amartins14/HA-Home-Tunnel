"""The integration can be added and loaded before the app is paired.

Home Assistant isn't installed here, so the few helpers the integration imports are stubbed.
"""
import asyncio
from dataclasses import dataclass
import importlib
import importlib.util
from pathlib import Path
import socket
import sys
import types
import unittest
from unittest import mock

import aiohttp

INTEGRATION = Path(__file__).resolve().parents[1] / "custom_components" / "home_tunnel"
PACKAGE = "home_tunnel_unpaired_under_test"
HOST = "ha-tunnel-app"
TOKEN = "a" * 64
METRICS = {"status": "online", "version": "9.9.9", "healthy": True, "public_reachable": True, "audit_healthy": True}
REFUSED = "refused"


class UpdateFailed(Exception):
    pass


class ConfigEntryNotReady(Exception):
    pass


class ConfigEntryAuthFailed(Exception):
    pass


class DataUpdateCoordinator:
    def __class_getitem__(cls, item):
        return cls

    def __init__(self, hass, **kwargs):
        self.data = None

    async def async_refresh(self):
        try:
            self.data = await self._async_update_data()
            self.last_update_success = True
        except UpdateFailed:
            self.last_update_success = False

    async def async_config_entry_first_refresh(self):
        await self.async_refresh()
        if not self.last_update_success:
            raise ConfigEntryNotReady


class CoordinatorEntity:
    def __init__(self, coordinator):
        self.coordinator = coordinator


class ConfigFlow:
    def __init_subclass__(cls, **kwargs):
        pass

    async def async_set_unique_id(self, unique_id):
        self.unique_id = unique_id

    def _abort_if_unique_id_configured(self):
        pass

    def async_create_entry(self, **kwargs):
        return {"type": "create_entry", **kwargs}

    def async_show_form(self, **kwargs):
        return {"type": "form", **kwargs}

    def _get_reconfigure_entry(self):
        return self.entry

    def async_update_reload_and_abort(self, entry, data_updates):
        return {"type": "abort", "data_updates": data_updates}


def module(name, **attributes):
    result = types.ModuleType(name)
    result.__dict__.update(attributes)
    return result


def anything(*args, **kwargs):
    return mock.MagicMock()


def stubs():
    selector = module("selector", **{name: anything for name in (
        "TextSelector", "TextSelectorConfig", "NumberSelector", "NumberSelectorConfig")},
        TextSelectorType=mock.MagicMock(), NumberSelectorMode=mock.MagicMock())
    modules = {
        "probatio": module("probatio", Schema=anything, Required=lambda key, **kw: key,
                           Optional=lambda key, **kw: key, Secret=lambda key: key),
        "voluptuous": module("voluptuous", Required=lambda key: key, Optional=lambda key: key,
                             In=anything, All=anything, Length=anything, Any=anything),
        "homeassistant.config_entries": module(
            "config_entries", ConfigFlow=ConfigFlow, ConfigFlowResult=dict, ConfigEntry=object,
            ConfigEntryState=mock.MagicMock()),
        "homeassistant.const": module("const", Platform=mock.MagicMock(), UnitOfTime=mock.MagicMock()),
        "homeassistant.exceptions": module("exceptions", ConfigEntryAuthFailed=ConfigEntryAuthFailed),
        "homeassistant.core": module("core", HomeAssistant=object, callback=lambda function: function),
        "homeassistant.helpers.selector": selector,
        "homeassistant.helpers.typing": module("typing", ConfigType=dict),
        "homeassistant.helpers.config_validation": module("cv", config_entry_only_config_schema=anything),
        "homeassistant.helpers.aiohttp_client": module("aiohttp_client", async_get_clientsession=lambda hass: hass.session),
        "homeassistant.helpers.update_coordinator": module(
            "update_coordinator", DataUpdateCoordinator=DataUpdateCoordinator,
            CoordinatorEntity=CoordinatorEntity, UpdateFailed=UpdateFailed),
        "homeassistant.components.frontend": module("frontend", async_remove_panel=anything),
        "homeassistant.components.panel_custom": module("panel_custom", async_register_panel=mock.AsyncMock()),
        "homeassistant.components.http": module("http", StaticPathConfig=anything),
        "homeassistant.components.websocket_api": module(
            "websocket_api", ActiveConnection=object, async_register_command=anything,
            websocket_command=lambda schema: lambda function: function,
            require_admin=lambda function: function, async_response=lambda function: function),
        "homeassistant.components.sensor": module(
            "sensor", SensorEntity=object, SensorEntityDescription=Description),
        "homeassistant.components.binary_sensor": module(
            "binary_sensor", BinarySensorEntity=object, BinarySensorEntityDescription=Description),
        "homeassistant.components.diagnostics": module("diagnostics", async_redact_data=lambda data, keys: {
            key: "**REDACTED**" if key in keys else value for key, value in data.items()}),
    }
    for name in ("homeassistant", "homeassistant.components", "homeassistant.helpers"):
        modules[name] = module(name, __path__=[])
    for name, value in list(modules.items()):
        parent, _, child = name.rpartition(".")
        if parent:
            setattr(modules[parent], child, value)
    return modules


@dataclass(frozen=True, kw_only=True)
class Description:
    key: str
    name: str = None
    icon: str = None
    device_class: str = None
    native_unit_of_measurement: str = None


def load():
    """Import the whole integration against the stubs, leaving sys.modules as it was."""
    with mock.patch.dict(sys.modules, stubs()):
        spec = importlib.util.spec_from_file_location(
            PACKAGE, INTEGRATION / "__init__.py", submodule_search_locations=[str(INTEGRATION)])
        package = importlib.util.module_from_spec(spec)
        sys.modules[PACKAGE] = package
        spec.loader.exec_module(package)
        parts = {name: importlib.import_module(f"{PACKAGE}.{name}")
                 for name in ("config_flow", "coordinator", "sensor", "binary_sensor", "diagnostics")}
    return types.SimpleNamespace(init=package, **parts)


HT = load()


def refused():
    return aiohttp.ClientConnectorError(mock.MagicMock(), OSError("Connection refused"))


class Response:
    def __init__(self, status, body):
        self.status, self.body = status, body

    async def __aenter__(self):
        if isinstance(self.body, BaseException):
            raise self.body
        return self

    async def __aexit__(self, *exc):
        return False

    def raise_for_status(self):
        if self.status >= 400:
            raise aiohttp.ClientError(f"HTTP {self.status}")

    async def json(self):
        return self.body


class App:
    """A fake session standing in for the app's two ports."""

    def __init__(self, metrics=REFUSED, status=REFUSED):
        self.ports = {8100: metrics, 8099: status}
        self.calls = []

    def get(self, url, headers, timeout):
        port = int(url.split("/")[2].rsplit(":", 1)[1])
        self.calls.append((url, headers["Authorization"]))
        answer = self.ports.get(port, REFUSED)
        if answer == REFUSED:
            return Response(0, refused())
        if isinstance(answer, BaseException):
            return Response(0, answer)
        return Response(*answer)


def unpaired():
    return App(status=(200, {"paired": False}))


def paired_and_running():
    return App(metrics=(200, dict(METRICS)), status=(200, {"paired": True}))


# Every case where setup must fail, with the error the forms show for it.
FAILURES = {
    "paired, connector down": (lambda: App(status=(200, {"paired": True})), "cannot_connect"),
    "unreachable": (App, "cannot_connect"),
    "status times out": (lambda: App(status=asyncio.TimeoutError()), "cannot_connect"),
    "status broken": (lambda: App(status=(500, {})), "cannot_connect"),
    "status without paired": (lambda: App(status=(200, {})), "cannot_connect"),
    "status not an object": (lambda: App(status=(200, [])), "cannot_connect"),
    "status not JSON": (lambda: App(status=(200, ValueError("bad JSON"))), "cannot_connect"),
    "unpaired, wrong token": (lambda: App(status=(403, {})), "invalid_token"),
    "paired, wrong token": (lambda: App(metrics=(401, {})), "invalid_token"),
    # 8100 answered, so the app's state is not asked for.
    "metrics broken": (lambda: App(metrics=(500, {}), status=(200, {"paired": False})), "cannot_connect"),
    "metrics times out": (lambda: App(metrics=asyncio.TimeoutError(), status=(200, {"paired": False})), "cannot_connect"),
}


def hass_for(app):
    hass = types.SimpleNamespace(session=app, data={})
    hass.config_entries = types.SimpleNamespace(async_forward_entry_setups=mock.AsyncMock())
    return hass


def entry_for(port=8100):
    return types.SimpleNamespace(entry_id="e1", data={"host": HOST, "port": port, "token": TOKEN})


def flow_for(app):
    flow = HT.config_flow.HomeTunnelConfigFlow()
    flow.hass = hass_for(app)
    flow.entry = entry_for()
    return flow


def add(app, port=8100):
    return asyncio.run(flow_for(app).async_step_user({"host": HOST, "port": port, "token": TOKEN}))


def reconfigure(app):
    return asyncio.run(flow_for(app).async_step_reconfigure({"token": "b" * 64}))


class SetupFormTests(unittest.TestCase):
    def test_unpaired_app_is_added_and_reconfigured(self):
        app = unpaired()
        self.assertEqual(add(app)["type"], "create_entry")
        self.assertEqual(app.calls[-1], (f"http://{HOST}:8099/api/status", f"Bearer {TOKEN}"))
        self.assertEqual(reconfigure(unpaired())["data_updates"], {"token": "b" * 64})

    def test_paired_app_is_added_without_asking_port_8099(self):
        app = paired_and_running()
        self.assertEqual(add(app)["type"], "create_entry")
        self.assertEqual(reconfigure(app)["type"], "abort")
        self.assertTrue(all(":8100/metrics" in url for url, _ in app.calls))

    def test_failures_create_nothing(self):
        for name, (app, error) in FAILURES.items():
            for step in (add, reconfigure):
                with self.subTest(name, step=step.__name__):
                    result = step(app())
                    self.assertEqual(result["type"], "form")
                    self.assertEqual(list(result["errors"].values()), [error])

    def test_only_the_default_metrics_port_is_explained_by_pairing(self):
        app = unpaired()
        self.assertEqual(add(app, port=8101)["errors"], {"base": "cannot_connect"})
        self.assertEqual(len(app.calls), 1)


class EntrySetupTests(unittest.TestCase):
    def setup_entry(self, app, port=8100):
        hass, entry = hass_for(app), entry_for(port)
        panel = HT.init.panel_custom.async_register_panel
        panel.reset_mock()
        asyncio.run(HT.init.async_setup_entry(hass, entry))
        panel.assert_awaited_once()
        return hass, entry, hass.data["home_tunnel"][entry.entry_id]

    def entities(self, hass, entry):
        found = {}

        async def run():
            for platform in (HT.sensor, HT.binary_sensor):
                await platform.async_setup_entry(
                    hass, entry, lambda new: found.update({e.entity_description.key: e for e in new}))

        asyncio.run(run())
        return found

    def test_unpaired_loads_with_nothing_made_up_then_picks_up_metrics(self):
        app = unpaired()
        hass, entry, coordinator = self.setup_entry(app)
        self.assertEqual(coordinator.data, {"status": "not_paired"})
        entities = self.entities(hass, entry)
        for key, entity in entities.items():
            with self.subTest(key):
                if hasattr(type(entity), "is_on"):
                    self.assertIsNone(entity.is_on)
                else:
                    self.assertEqual(entity.native_value, "not_paired" if key == "status" else None)
                    self.assertTrue(all(value is None for value in entity.extra_state_attributes.values()))
        diagnostics = asyncio.run(HT.diagnostics.async_get_config_entry_diagnostics(hass, entry))
        self.assertEqual(diagnostics["metrics"], {"status": "not_paired"})

        # Paired, but the connector hasn't started listening yet.
        app.ports[8099] = (200, {"paired": True})
        asyncio.run(coordinator.async_refresh())
        self.assertFalse(coordinator.last_update_success)

        app.ports[8100] = (200, dict(METRICS))
        asyncio.run(coordinator.async_refresh())
        self.assertTrue(coordinator.last_update_success)
        self.assertEqual(entities["status"].native_value, "online")
        self.assertEqual(entities["connector_version"].native_value, "9.9.9")
        self.assertIs(entities["healthy"].is_on, True)

    def test_paired_loads_with_metrics(self):
        _, _, coordinator = self.setup_entry(paired_and_running())
        self.assertEqual(coordinator.data["status"], "online")

    def test_failures_are_retried_and_wrong_tokens_ask_for_a_new_one(self):
        for name, (app, error) in FAILURES.items():
            with self.subTest(name):
                expected = ConfigEntryAuthFailed if error == "invalid_token" else ConfigEntryNotReady
                with self.assertRaises(expected):
                    asyncio.run(HT.init.async_setup_entry(hass_for(app()), entry_for()))

    def test_custom_metrics_port_is_retried(self):
        with self.assertRaises(ConfigEntryNotReady):
            asyncio.run(HT.init.async_setup_entry(hass_for(unpaired()), entry_for(8101)))


class RealConnectionTests(unittest.TestCase):
    def test_a_closed_port_raises_the_error_the_fallback_relies_on(self):
        with socket.socket() as closed:
            closed.bind(("127.0.0.1", 0))  # Bound but not listening, so connections are refused.
            port = closed.getsockname()[1]

            async def connect():
                async with aiohttp.ClientSession() as session:
                    async with session.get(f"http://127.0.0.1:{port}/metrics", timeout=aiohttp.ClientTimeout(total=10)):
                        pass

            with self.assertRaises(aiohttp.ClientConnectorError):
                asyncio.run(connect())


if __name__ == "__main__":
    unittest.main()
