"""On/off switch: manufacturer-validated ordinary control (findings.md §13).

The frames 05040000 (ON) / 05050000 (OFF) were validated live against the
researcher's own Zefiro 70. No other writes are exposed.
"""

from __future__ import annotations

import logging

from homeassistant.components.switch import SwitchEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN

logger = logging.getLogger(__package__)


class DiellePowerSwitch(CoordinatorEntity, SwitchEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "power"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_power"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.data.get("device_id", entry.data.get("host", "dielle")))},
            "name": f"Dielle {entry.data.get('device_id', entry.data.get('host', 'Dielle'))}",
            "manufacturer": "Dielle",
        }

    @property
    def is_on(self) -> bool | None:
        data = self.coordinator.data or {}
        condition = data.get("condition")
        if condition is None:
            return None
        return condition == "on"

    async def async_turn_on(self, **kwargs) -> None:
        from .device_status import send_power

        await send_power(self._entry.data, True)
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs) -> None:
        from .device_status import send_power

        await send_power(self._entry.data, False)
        await self.coordinator.async_request_refresh()


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([DiellePowerSwitch(coordinator, entry)])
