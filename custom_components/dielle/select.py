"""Select entities: the two power-level menus (combustion, heating).

Evidence (real filemap records + upstream 4heatlite `_level_limits`):
  record min=1, max=6  ->  manual levels 1..5, and the max value (6) is AUTO.
The controller/app shows "1..5, AUTO", not 1..6 numbers, so these are
selects. Write frame = 05 + record[:6] + value(4 hex) + record[10:]
(validated live on the Zefiro 70, findings.md §13).
"""

from __future__ import annotations

import logging
import time

from homeassistant.components.select import SelectEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .optimistic import PENDING_TTL_S, schedule_refreshes

logger = logging.getLogger(__package__)

# explicit allowlist: filemap label -> display name
POWER_SELECTS: dict[str, str] = {
    "78_Potenza combustione": "Combustion power",
    "85_Potenza riscaldamento": "Heating power",
}


class DiellePowerSelect(CoordinatorEntity, SelectEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, label: str, name: str) -> None:
        super().__init__(coordinator)
        self._label = label
        self._attr_name = name
        self._attr_unique_id = f"{entry.entry_id}_sel_{label}"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.data.get("device_id") or entry.data.get("host", "dielle"))},
            "name": f"Dielle {entry.data.get('device_id') or entry.data.get('host')}",
            "manufacturer": "Dielle",
        }
        self._pending: str | None = None
        self._pending_until = 0.0
        self._timers: list = []

    def _record(self) -> dict | None:
        data = self.coordinator.data or {}
        return (data.get("extras") or {}).get(self._label)

    def _limits(self) -> tuple[int, int]:
        rec = self._record() or {}
        fields = rec.get("fields", {})
        return int(fields.get("min", 1)), int(fields.get("max", 6))

    @property
    def options(self) -> list[str]:
        low, high = self._limits()
        manual = [str(v) for v in range(low, high)]  # 1..max-1
        return [*manual, "Auto"]

    def _reported(self) -> str | None:
        rec = self._record()
        if not rec:
            return None
        value = rec.get("fields", {}).get("valore")
        if value is None:
            return None
        _low, high = self._limits()
        if int(value) >= high:
            return "Auto"
        return str(int(value))

    @property
    def current_option(self) -> str | None:
        if self._pending is not None and time.monotonic() < self._pending_until:
            return self._pending
        return self._reported()

    def _handle_coordinator_update(self) -> None:
        if self._pending is not None and self._reported() == self._pending:
            self._pending = None
        super()._handle_coordinator_update()

    async def async_select_option(self, option: str) -> None:
        from .device_status import send_write
        from .pydielle.protocols import build_write_frame

        rec = self._record()
        if not rec or not isinstance(rec.get("raw"), str):
            raise ValueError("register record not available yet")
        _low, high = self._limits()
        value = high if option == "Auto" else int(option)
        frame = build_write_frame(rec["raw"], value)
        logger.debug("writing %s -> %s (%s)", self._label, option, frame)
        self._pending = option
        self._pending_until = time.monotonic() + PENDING_TTL_S
        self.async_write_ha_state()
        try:
            await send_write(self.coordinator.entry.data, frame)
        except Exception:
            self._pending = None
            self.async_write_ha_state()
            raise
        schedule_refreshes(self.hass, self.coordinator, self._timers)

    async def async_will_remove_from_hass(self) -> None:
        for cancel in self._timers:
            cancel()
        self._timers.clear()
        await super().async_will_remove_from_hass()


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [DiellePowerSelect(coordinator, entry, label, name) for label, name in POWER_SELECTS.items()]
    )
