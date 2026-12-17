"""Sensor entities.

Core sensors: room temperature, state/condition, alarm, plus (optional) the
secondary temperature.
Model sensors: every non-excluded flag_server register of the model filemap
(the bundled Zefiro 70 profile by default), each with the vendor label and
unit. One cloud poll returns all of them (positional batch); local mode
reads them individually.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfTemperature
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_DEVICE_ID, DOMAIN

logger = logging.getLogger(__package__)


@dataclass(frozen=True)
class SensorSpec:
    key: str
    name: str
    device_class: str | None
    unit: str | None
    state_class: str | None
    enabled_default: bool = True


MAIN_SENSORS = [
    SensorSpec("temp_princ", "Room temperature", "temperature", UnitOfTemperature.CELSIUS, "measurement"),
    SensorSpec(
        "temp_sec", "Secondary temperature", "temperature", UnitOfTemperature.CELSIUS,
        "measurement", enabled_default=False,
    ),
]

CONDITION_SENSOR = SensorSpec("condition", "Operating condition", None, None, None)
STATE_SENSOR = SensorSpec("state", "Controller state", None, None, None)
ERROR_SENSOR = SensorSpec("error", "Alarm", None, None, None)


def _device_info(entry) -> DeviceInfo:
    device_id = entry.data.get(CONF_DEVICE_ID) or entry.data.get("host", "dielle")
    return DeviceInfo(
        identifiers={(DOMAIN, device_id)},
        name=f"Dielle {device_id}",
        manufacturer="Dielle",
        model="4Heat controller",
    )


class DielleSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, spec: SensorSpec):
        super().__init__(coordinator)
        self._spec = spec
        self._attr_unique_id = f"{entry.entry_id}_{spec.key}"
        self._attr_name = spec.name
        if spec.device_class == "temperature":
            self._attr_device_class = SensorDeviceClass.TEMPERATURE
            self._attr_native_unit_of_measurement = spec.unit
        if spec.state_class:
            self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_entity_registry_enabled_default = spec.enabled_default
        self._attr_device_info = _device_info(entry)

    @property
    def native_value(self):
        data = self.coordinator.data or {}
        return data.get(self._spec.key)


class DielleConditionSensor(DielleSensor):
    @property
    def native_value(self):
        return (self.coordinator.data or {}).get("condition")


class DielleStateSensor(DielleSensor):
    @property
    def native_value(self):
        return (self.coordinator.data or {}).get("state_name")


class DielleErrorSensor(DielleSensor):
    @property
    def native_value(self):
        return (self.coordinator.data or {}).get("error_name")


def _pretty_label(label: str) -> str:
    """'76_Temperatura Fumi' -> 'Temperatura Fumi'."""
    if "_" in label and label.split("_", 1)[0].isdigit():
        return label.split("_", 1)[1]
    return label


def _extract_value(fields: dict):
    """Pull the value out of a decoded record (whatever its type)."""
    for key in ("valore", "temperatura", "stato", "var_stato", "liv_pot"):
        if key in fields and fields[key] is not None:
            return fields[key]
    return None


class DielleFilemapSensor(CoordinatorEntity, SensorEntity):
    """One filemap register as a sensor (vendor label + unit)."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, cap):
        super().__init__(coordinator)
        self._cap = cap
        self._attr_unique_id = f"{entry.entry_id}_fm_{cap.code}"
        self._attr_name = cap.name or _pretty_label(cap.label)
        unit = cap.unit
        if unit in ("°C", "C"):
            self._attr_device_class = SensorDeviceClass.TEMPERATURE
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif unit == "%":
            self._attr_native_unit_of_measurement = "%"
        elif unit and unit not in ("Nr", "N°", "Nr."):
            self._attr_native_unit_of_measurement = unit
        if cap.kind in ("counter",):
            self._attr_state_class = SensorStateClass.TOTAL_INCREASING
        elif cap.kind in ("parameter", "power", "fan", "flow") and unit in ("%", None):
            self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_device_info = _device_info(entry)
        # every vendor-defined monitoring register is visible by default
        self._attr_entity_registry_enabled_default = True

    @property
    def native_value(self):
        data = self.coordinator.data or {}
        rec = (data.get("extras") or {}).get(self._cap.label)
        if not rec:
            return None
        fields = rec.get("fields", {}) if isinstance(rec, dict) else {}
        return _extract_value(fields)


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[SensorEntity] = [
        DielleSensor(coordinator, entry, MAIN_SENSORS[0]),
        DielleSensor(coordinator, entry, MAIN_SENSORS[1]),
        DielleConditionSensor(coordinator, entry, CONDITION_SENSOR),
        DielleStateSensor(coordinator, entry, STATE_SENSOR),
        DielleErrorSensor(coordinator, entry, ERROR_SENSOR),
    ]
    # model sensors: user-provided filemap, else the bundled Zefiro 70 profile
    try:
        from .device_status import get_filemap_text
        from .pydielle.capabilities import capabilities_from_filemap
        from .pydielle.filemap import load_json

        fm = load_json(get_filemap_text(entry.data), source="ha")
        # registers already exposed as core sensors are skipped to avoid
        # duplicates (e.g. the filemap "Room temperature" register duplicates
        # the 0310 main-block room temperature sensor)
        core_names = {"room temperature"}
        entities.extend(
            DielleFilemapSensor(coordinator, entry, cap)
            for cap in capabilities_from_filemap(fm)
            if cap.kind not in ("state", "error", "main_values")
            and (cap.name or "").lower() not in core_names
        )
    except Exception as err:  # noqa: BLE001 - a malformed filemap must not break setup
        logger.warning("filemap entities skipped: %s", err)
    async_add_entities(entities)
