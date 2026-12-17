"""Number entities: the three ordinary user controls the vendor filemap marks
writable (read_only: 0) for the Zefiro 70 family.

  * desired room temperature (thermostat setpoint, 0312005A / 12005a)
  * combustion power level       (030E016C / 0e016c)
  * heating power level          (030E023F / 0e023f)

Write grammar (validated upstream on 4Heat modules and consistent with the
app's own cached records): one 2WC write frame = "05" + the last-read record
with its value field replaced:

    frame = "05" + record[:6] + hex(value, 4) + record[10:]

Example: record 12005a0014000a00280000000100000000 -> set 21 C:
         0512005a0015000a00280000000100000000

No other register is writable through the integration: this list is fixed.
"""

from __future__ import annotations

import logging
import time

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import UnitOfTemperature
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .optimistic import PENDING_TTL_S, schedule_refreshes

logger = logging.getLogger(__package__)

# explicit allowlist: label (filemap cod_comando) -> (display name, kind)
WRITABLE_LABELS: dict[str, tuple[str, str]] = {
    "98_Termostato Ambiente": ("Target room temperature", "temperature"),
}
# the power registers (0e/016c combustion, 0e/023f heating) use a menu of
# levels: 1..max-1 manual plus the max value as AUTO — exposed as select
# entities in select.py, not as numbers.


class DielleNumber(CoordinatorEntity, NumberEntity):
    _attr_has_entity_name = True
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, entry, label: str, name: str, kind: str) -> None:
        super().__init__(coordinator)
        self._label = label
        self._kind = kind
        self._attr_name = name
        self._attr_unique_id = f"{entry.entry_id}_num_{label}"
        if kind == "temperature":
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.data.get("device_id") or entry.data.get("host", "dielle"))},
            "name": f"Dielle {entry.data.get('device_id') or entry.data.get('host')}",
            "manufacturer": "Dielle",
        }
        self._pending: float | None = None
        self._pending_until = 0.0
        self._timers: list = []

    def _record(self) -> dict | None:
        data = self.coordinator.data or {}
        return (data.get("extras") or {}).get(self._label)

    @property
    def native_value(self) -> float | None:
        if self._pending is not None and time.monotonic() < self._pending_until:
            return self._pending
        rec = self._record()
        if not rec:
            return None
        fields = rec.get("fields", {})
        value = fields.get("valore")
        return float(value) if value is not None else None

    def _handle_coordinator_update(self) -> None:
        rec = self._record()
        if self._pending is not None and rec and rec.get("fields", {}).get("valore") == self._pending:
            self._pending = None
        super()._handle_coordinator_update()

    @property
    def native_min_value(self) -> float:
        rec = self._record()
        fields = (rec or {}).get("fields", {})
        return float(fields.get("min", 0))

    @property
    def native_max_value(self) -> float:
        rec = self._record()
        fields = (rec or {}).get("fields", {})
        return float(fields.get("max", 0))

    @property
    def native_step(self) -> float:
        rec = self._record()
        fields = (rec or {}).get("fields", {})
        return float(fields.get("step_incr") or 1)

    async def async_set_native_value(self, value: float) -> None:
        from .device_status import send_write

        rec = self._record()
        if not rec or not isinstance(rec.get("raw"), str) or len(rec["raw"]) < 12:
            raise ValueError("register record not available yet")
        from .pydielle.protocols import build_write_frame

        frame = build_write_frame(rec["raw"], round(value))
        logger.debug("writing %s -> %s (%s)", self._label, value, frame)
        self._pending = float(round(value))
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
    entities = [
        DielleNumber(coordinator, entry, label, name, kind)
        for label, (name, kind) in WRITABLE_LABELS.items()
    ]
    async_add_entities(entities)
