"""Diagnostics: redacted integration state."""

from __future__ import annotations

from typing import Any

from .const import DOMAIN
from .coordinator import DielleCoordinator


async def async_get_config_entry_diagnostics(hass, entry) -> dict[str, Any]:
    coordinator: DielleCoordinator = hass.data[DOMAIN][entry.entry_id]
    data = coordinator.data or {}
    return {
        "entry": {
            "host": entry.data.get("host"),
            "protocol_family": entry.data.get("protocol_family") or "auto",
            "has_filemap": bool(entry.data.get("filemap_json")),
        },
        "library": {"pydielle_version": _pydielle_version()},
        "statistics": {
            "poll_count": coordinator.poll_count,
            "last_error_category": coordinator.last_error_category,
            "last_update_success": coordinator.last_update_success,
        },
        "last_snapshot": {
            key: data.get(key)
            for key in ("family", "condition", "state_name", "error_name")
        },
        # device id and filemap contents are deliberately redacted
    }


def _pydielle_version() -> str:
    try:
        from . import pydielle

        return pydielle.__version__
    except Exception:  # noqa: BLE001
        return "unknown"
