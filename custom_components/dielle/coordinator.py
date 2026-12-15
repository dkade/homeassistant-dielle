"""Data update coordinator: one poll cycle per device, shared by all entities."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DEFAULT_UPDATE_INTERVAL_S, DOMAIN
from .device_status import categorise_error, poll_device

logger = logging.getLogger(__package__)


class DielleCoordinator(DataUpdateCoordinator):
    """Read-only coordinator; never writes to the appliance."""

    def __init__(self, hass: HomeAssistant, entry) -> None:
        self.entry = entry
        super().__init__(
            hass,
            logger,
            name=f"{DOMAIN}_{entry.data.get('host')}",
            update_interval=timedelta(
                seconds=entry.options.get("update_interval", DEFAULT_UPDATE_INTERVAL_S)
            ),
        )
        self.last_error_category: str | None = None
        self.poll_count = 0

    async def _async_update_data(self):
        try:
            data = await poll_device(self.entry.data)
            self.poll_count += 1
            self.last_error_category = None
            return data
        except Exception as err:
            self.last_error_category = categorise_error(err)
            raise UpdateFailed(str(err)) from err

    async def async_close(self) -> None:
        return None
