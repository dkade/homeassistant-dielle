"""Dielle integration: local-only monitoring for Dielle / 4Heat controllers.

The pydielle library is bundled under this package (vendored at build time
from src/pydielle; see tools/sync_library.py) so no pip install is needed.
"""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN, PLATFORMS

logger = logging.getLogger(__package__)


STALE_NUMBER_UNIQUE_IDS = (
    "_num_78_Potenza combustione",
    "_num_85_Potenza riscaldamento",
)


async def _async_cleanup_orphan_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove registry stubs left by the v0.1.6 number entities.

    v0.1.6 exposed combustion/heating power as number entities; v0.1.7
    replaced them with selects (1..5, Auto). Home Assistant keeps the old
    number entities as unavailable stubs — remove them once.
    """
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    for suffix in STALE_NUMBER_UNIQUE_IDS:
        entity_id = registry.async_get_entity_id("number", DOMAIN, f"{entry.entry_id}{suffix}")
        if entity_id is not None:
            registry.async_remove(entity_id)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    from .coordinator import DielleCoordinator

    await _async_cleanup_orphan_entities(hass, entry)
    hass.data.setdefault(DOMAIN, {})
    coordinator = DielleCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    hass.data[DOMAIN][entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_reload_on_change))
    return True


async def async_reload_on_change(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.async_close()
    return unload_ok
