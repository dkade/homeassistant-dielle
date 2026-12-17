"""Home Assistant integration tests (simulated controller, no real device)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip(
    "pytest_homeassistant_custom_component",
    reason="homeassistant test plugin not installed",
)


def test_manifest_valid():
    manifest = json.loads(Path("custom_components/dielle/manifest.json").read_text())
    assert manifest["domain"] == "dielle"
    assert manifest["config_flow"] is True
    assert manifest["requirements"] == []  # no pip deps: vendored library


def test_strings_match_translations():
    strings = json.loads(Path("custom_components/dielle/strings.json").read_text())
    en = json.loads(Path("custom_components/dielle/translations/en.json").read_text())
    assert strings == en


async def test_config_flow_validate_against_simulator(hass, simulator_factory, synthetic_filemap, socket_enabled):
    """The opt-in 'test connection now' path against the simulated controller."""
    from custom_components.dielle.config_flow import DielleConfigFlow

    sim = await simulator_factory()
    flow = DielleConfigFlow()
    flow.hass = hass
    error = await flow._validate({
        "host": "127.0.0.1",
        "port": sim.port,
        "filemap_json": json.dumps(synthetic_filemap),
        "connection_mode": "local",
    })
    assert error is None


async def test_config_flow_validate_unreachable(hass, synthetic_filemap, socket_enabled):
    from custom_components.dielle.config_flow import DielleConfigFlow

    flow = DielleConfigFlow()
    flow.hass = hass
    error = await flow._validate({
        "host": "127.0.0.1",
        "port": 1,  # nothing listens
        "filemap_json": json.dumps(synthetic_filemap),
        "connection_mode": "local",
    })
    assert error == "unreachable"


class FakeCoordinator:
    def __init__(self, data):
        self.data = data
        self.last_update_success = True

    def async_add_listener(self, *a):
        return lambda: None


async def test_sensor_values_from_coordinator_data(hass, entry_factory):
    from custom_components.dielle.sensor import (
        MAIN_SENSORS,
        DielleConditionSensor,
        DielleSensor,
    )

    entry = entry_factory()
    coordinator = FakeCoordinator(
        {
            "temp_princ": 24.0,
            "temp_sec": 21.5,
            "condition": "on",
            "state_name": "run",
            "error_name": "none",
        }
    )
    room = DielleSensor(coordinator, entry, MAIN_SENSORS[0])
    assert room.native_value == 24.0
    cond = DielleConditionSensor(coordinator, entry, MAIN_SENSORS[0])
    assert cond.native_value == "on"
    # missing data must produce None (unknown), never a fabricated zero
    empty = DielleSensor(FakeCoordinator({}), entry, MAIN_SENSORS[0])
    assert empty.native_value is None


async def test_alarm_binary_sensor(hass, entry_factory):
    from custom_components.dielle.binary_sensor import DielleAlarmSensor

    entry = entry_factory()
    on = DielleAlarmSensor(FakeCoordinator({"condition": "error"}), entry)
    assert on.is_on is True
    ok = DielleAlarmSensor(FakeCoordinator({"condition": "on"}), entry)
    assert ok.is_on is False
    unknown = DielleAlarmSensor(FakeCoordinator({}), entry)
    assert unknown.is_on is None


async def test_poll_device_with_simulator(simulator_factory, synthetic_filemap, socket_enabled):
    """Full poll_device path (the coordinator's update function)."""
    from custom_components.dielle.device_status import poll_device

    sim = await simulator_factory()
    data = await poll_device(
        {"host": "127.0.0.1", "port": sim.port, "filemap_json": json.dumps(synthetic_filemap)}
    )
    assert data["family"] == "2ways"
    assert data["condition"] == "on"
    assert data["state_name"] == "run"
    assert data["temp_princ"] == 240


async def test_coordinator_categorises_errors(hass):
    # import through the integration's vendored package (same module instances
    # the runtime code uses — the repo src/ copy is a separate module instance)
    from custom_components.dielle.device_status import categorise_error
    from custom_components.dielle.pydielle.exceptions import (
        ResponseTimeoutError,
        UnsupportedProtocolError,
    )

    assert categorise_error(UnsupportedProtocolError("x")) == "unsupported_family"
    assert categorise_error(ResponseTimeoutError("x")) == "timeout"
    assert categorise_error(RuntimeError("x")) == "unknown"


async def test_orphan_number_cleanup(hass):
    """v0.1.6 number stubs (combustion/heating) are removed from the registry."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.dielle import _async_cleanup_orphan_entities

    registry = er.async_get(hass)
    registry.async_get_or_create("number", "dielle", "e1_num_78_Potenza combustione")
    registry.async_get_or_create("number", "dielle", "e1_num_85_Potenza riscaldamento")

    class E:
        entry_id = "e1"

    await _async_cleanup_orphan_entities(hass, E())
    assert registry.async_get_entity_id("number", "dielle", "e1_num_78_Potenza combustione") is None
    assert registry.async_get_entity_id("number", "dielle", "e1_num_85_Potenza riscaldamento") is None


async def test_power_switch_optimistic_state():
    """After a toggle the switch shows the optimistic value until the device agrees."""
    import time

    from custom_components.dielle.switch import DiellePowerSwitch

    class C:
        data = {"condition": "off"}

        def async_add_listener(self, *a):
            return lambda: None

    class E:
        entry_id = "e1"
        data = {"device_id": "d"}

    sw = DiellePowerSwitch(C(), E())
    assert sw.is_on is False
    sw._pending = True
    sw._pending_until = time.monotonic() + 60
    assert sw.is_on is True
    sw._pending_until = time.monotonic() - 1  # expired: falls back to reported
    assert sw.is_on is False
