"""Sensor entities: only allowlisted monitoring parameters."""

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


MAIN_SENSORS = [
    SensorSpec("temp_princ", "Room temperature", "temperature", UnitOfTemperature.CELSIUS, "measurement"),
    SensorSpec("temp_sec", "Secondary temperature", "temperature", UnitOfTemperature.CELSIUS, "measurement"),
]

CONDITION_SENSOR = SensorSpec("condition", "Operating condition", None, None, None)
STATE_SENSOR = SensorSpec("state", "Controller state", None, None, None)
ERROR_SENSOR = SensorSpec("error", "Alarm", None, None, None)


def _device_info(entry) -> DeviceInfo:
    device_id = entry.data.get(CONF_DEVICE_ID) or entry.data["host"]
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
        self._attr_translation_key = spec.key
        if spec.device_class == "temperature":
            self._attr_device_class = SensorDeviceClass.TEMPERATURE
            self._attr_native_unit_of_measurement = spec.unit
        if spec.state_class:
            self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_device_info = _device_info(entry)

    @property
    def native_value(self):
        data = self.coordinator.data or {}
        return data.get(self._spec.key)


class DielleConditionSensor(DielleSensor):
    """Human-readable operating condition derived by the app's own rule."""

    @property
    def native_value(self):
        data = self.coordinator.data or {}
        return data.get("condition")


class DielleStateSensor(DielleSensor):
    """Raw controller state machine name."""

    @property
    def native_value(self):
        data = self.coordinator.data or {}
        return data.get("state_name")


class DielleErrorSensor(DielleSensor):
    """Alarm/error description."""

    @property
    def native_value(self):
        data = self.coordinator.data or {}
        return data.get("error_name")


class DielleFilemapSensor(CoordinatorEntity, SensorEntity):
    """One filemap-driven monitoring parameter (allowlisted only)."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, cap):
        super().__init__(coordinator)
        self._cap = cap
        self._attr_unique_id = f"{entry.entry_id}_fm_{cap.code}"
        # explicit English name (strip the vendor's numeric prefix)
        self._attr_name = cap.label.split("_", 1)[1] if "_" in cap.label and cap.label.split("_", 1)[0].isdigit() else cap.label
        if cap.unit in ("C", "°C"):
            self._attr_device_class = SensorDeviceClass.TEMPERATURE
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
            self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_device_info = _device_info(entry)
        # secondary/diagnostic params start disabled
        self._attr_entity_registry_enabled_default = cap.kind in ("temperature", "state", "error")

    @property
    def native_value(self):
        data = self.coordinator.data or {}
        rec = (data.get("extras") or {}).get(self._cap.label)
        if not rec:
            return None
        fields = rec.get("fields", {}) if isinstance(rec, dict) else {}
        # extract the value from whichever record shape the register answers with
        for key in ("valore", "temperatura", "stato", "var_stato"):
            if key in fields:
                return fields[key]
        return None


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[SensorEntity] = [
        DielleSensor(coordinator, entry, MAIN_SENSORS[0]),
        DielleSensor(coordinator, entry, MAIN_SENSORS[1]),
        DielleConditionSensor(coordinator, entry, CONDITION_SENSOR),
        DielleStateSensor(coordinator, entry, STATE_SENSOR),
        DielleErrorSensor(coordinator, entry, ERROR_SENSOR),
    ]
    # filemap-driven entities (allowlisted read-only parameters only)
    filemap_json = entry.data.get("filemap_json")
    if filemap_json:
        try:
            from .pydielle.capabilities import capabilities_from_filemap
            from .pydielle.filemap import load_json

            fm = load_json(filemap_json, source="ha")
            entities.extend(
                DielleFilemapSensor(coordinator, entry, cap)
                for cap in capabilities_from_filemap(fm)
                if cap.kind not in ("state", "error", "main_values")
            )
        except Exception:  # noqa: BLE001 - a malformed user filemap must not break setup
            logger.warning("filemap entities skipped: invalid filemap")
    async_add_entities(entities)
