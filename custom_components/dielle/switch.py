"""On/off switch: manufacturer-validated ordinary control (findings.md §13).

The frames 05040000 (ON) / 05050000 (OFF) were validated live against the
researcher's own Zefiro 70. No other writes are exposed.

Cloud telemetry (realTime) refreshes roughly once a minute and the stove
takes tens of seconds to change state, so right after sending a command the
coordinator still reports the old state. The switch therefore holds an
optimistic pending state for a short while and schedules extra refreshes,
instead of snapping back to the stale value.
"""

from __future__ import annotations

import logging
import time

from homeassistant.components.switch import SwitchEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .optimistic import PENDING_TTL_S, schedule_refreshes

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
        self._pending: bool | None = None
        self._pending_until = 0.0
        self._timers: list = []

    # -- state ---------------------------------------------------------------

    @property
    def _reported(self) -> bool | None:
        condition = (self.coordinator.data or {}).get("condition")
        if condition is None:
            return None
        return condition == "on"

    @property
    def is_on(self) -> bool | None:
        if self._pending is not None and time.monotonic() < self._pending_until:
            return self._pending
        return self._reported

    def _handle_coordinator_update(self) -> None:
        # the device caught up with the optimistic value: stop overriding
        if self._pending is not None and self._reported == self._pending:
            self._pending = None
        super()._handle_coordinator_update()

    # -- commands ------------------------------------------------------------

    async def async_turn_on(self, **kwargs) -> None:
        await self._set_power(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self._set_power(False)

    async def _set_power(self, value: bool) -> None:
        from .device_status import send_power

        self._pending = value
        self._pending_until = time.monotonic() + PENDING_TTL_S
        self.async_write_ha_state()
        try:
            await send_power(self._entry.data, value)
        except Exception:
            self._pending = None
            self.async_write_ha_state()
            raise
        self._schedule_refreshes()

    def _schedule_refreshes(self) -> None:
        schedule_refreshes(self.hass, self.coordinator, self._timers)

    async def async_will_remove_from_hass(self) -> None:
        for cancel in self._timers:
            cancel()
        self._timers.clear()
        await super().async_will_remove_from_hass()


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([DiellePowerSwitch(coordinator, entry)])
