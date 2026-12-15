"""Binary sensor: alarm presence."""

from __future__ import annotations

import logging

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN

logger = logging.getLogger(__package__)


class DielleAlarmSensor(CoordinatorEntity, BinarySensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "alarm"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_alarm"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.data.get("device_id", entry.data["host"]))},
            "name": f"Dielle {entry.data.get('device_id', entry.data['host'])}",
            "manufacturer": "Dielle",
        }

    @property
    def is_on(self) -> bool | None:
        data = self.coordinator.data or {}
        condition = data.get("condition")
        if condition is None:
            return None
        return condition == "error"


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([DielleAlarmSensor(coordinator, entry)])
