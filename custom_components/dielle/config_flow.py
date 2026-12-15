"""Config flow: UI-based setup with selectable connection mode.

Modes (user preference, findings.md §13):
- cloud: vendor API only — needs the Dielle account (email/password) and the
  device id; works even when the module's LAN server is closed.
- local: TCP:80 only — needs the LAN IP (+ optional filemap).
- auto (default): local first, cloud fallback.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol  # type: ignore[import-not-found]
from homeassistant import config_entries
from homeassistant.core import callback

from .const import (
    CONF_FAMILY,
    CONF_FILEMAP_JSON,
    DEFAULT_PORT,
    DEFAULT_UPDATE_INTERVAL_S,
    DOMAIN,
    ERROR_INVALID_FILEMAP,
    ERROR_MALFORMED,
    ERROR_TIMEOUT,
    ERROR_UNREACHABLE,
    ERROR_UNSUPPORTED_FAMILY,
)

FAMILY_OPTIONS = ["auto", "syevo", "2ways"]
MODE_OPTIONS = ["auto", "cloud", "local"]

_VALIDATION_ERRORS = {
    "timeout": ERROR_TIMEOUT,
    "malformed_response": ERROR_MALFORMED,
    "unsupported_family": ERROR_UNSUPPORTED_FAMILY,
    "invalid_filemap": ERROR_INVALID_FILEMAP,
    "unreachable": ERROR_UNREACHABLE,
}


def _base_schema(user_input: dict[str, Any] | None) -> vol.Schema:
    data = user_input or {}
    return vol.Schema(
        {
            vol.Required("connection_mode", default=data.get("connection_mode", "auto")): vol.In(MODE_OPTIONS),
            vol.Optional("host", description="Local LAN IP (local/auto modes)", default=data.get("host", "")): str,
            vol.Optional("port", default=data.get("port", DEFAULT_PORT)): int,
            vol.Required("device_id", default=data.get("device_id", "")): str,
            vol.Optional("email", description="Dielle account email (cloud/auto modes)", default=data.get("email", "")): str,
            vol.Optional("password", description="Dielle account password (cloud/auto modes)"): str,
            vol.Optional("filemap_json", description="Model filemap JSON (optional, local mode)"): str,
            vol.Optional("validate_now", default=False): bool,
        }
    )


class DielleConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the initial setup."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        if user_input is not None:
            mode = user_input["connection_mode"]
            host = (user_input.get("host") or "").strip()
            device_id = (user_input.get("device_id") or "").strip()
            email = (user_input.get("email") or "").strip()
            password = user_input.get("password") or ""
            filemap_json = (user_input.get("filemap_json") or "").strip() or None

            if mode in ("auto", "local") and not host:
                errors["base"] = "host_required"
            if mode in ("auto", "cloud") and (not device_id or not email or not password):
                errors["base"] = "cloud_required"

            if not errors and filemap_json:
                try:
                    from .pydielle.filemap import load_json

                    fm = load_json(filemap_json, source="config_flow")
                    if user_input.get(CONF_FAMILY, "auto") == "auto":
                        user_input[CONF_FAMILY] = fm.comunicazione
                except Exception:  # noqa: BLE001 - user input
                    errors["base"] = ERROR_INVALID_FILEMAP

            if not errors and device_id:
                await self.async_set_unique_id(f"dielle_{device_id}")
                self._abort_if_unique_id_configured()

            if not errors and user_input.get("validate_now"):
                error = await self._validate(user_input)
                if error:
                    errors["base"] = error

            if not errors:
                return self.async_create_entry(
                    title=f"Dielle {device_id or host}",
                    data={
                        "host": host,
                        "port": int(user_input.get("port", DEFAULT_PORT)),
                        "device_id": device_id,
                        "email": email,
                        "password": password,
                        "connection_mode": mode,
                        CONF_FILEMAP_JSON: filemap_json,
                    },
                    options={"update_interval": DEFAULT_UPDATE_INTERVAL_S},
                )

        return self.async_show_form(step_id="user", data_schema=_base_schema(user_input), errors=errors)

    async def _validate(self, user_input: dict[str, Any]) -> str | None:
        """Explicit, user-initiated connection validation."""
        from .device_status import categorise_error, poll_device

        cfg = {
            "host": (user_input.get("host") or "").strip(),
            "port": int(user_input.get("port", DEFAULT_PORT)),
            "device_id": (user_input.get("device_id") or "").strip(),
            "email": (user_input.get("email") or "").strip(),
            "password": user_input.get("password") or "",
            "filemap_json": (user_input.get("filemap_json") or "").strip() or None,
            "connection_mode": user_input["connection_mode"],
        }
        try:
            await poll_device(cfg)
        except Exception as err:  # noqa: BLE001
            return _VALIDATION_ERRORS.get(categorise_error(err), "unknown")
        return None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return DielleOptionsFlow(config_entry)


class DielleOptionsFlow(config_entries.OptionsFlow):
    """Reconfiguration: host change, mode change, polling interval."""

    def __init__(self, config_entry) -> None:
        try:
            self.config_entry = config_entry  # older HA
        except AttributeError:  # newer HA exposes it as a read-only property
            pass

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            data = {**self.config_entry.data}
            data["host"] = user_input["host"]
            data["connection_mode"] = user_input["connection_mode"]
            self.hass.config_entries.async_update_entry(self.config_entry, data=data)
            return self.async_create_entry(title="", data={"update_interval": user_input["update_interval"]})
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required("host", default=self.config_entry.data.get("host", "")): str,
                    vol.Required("connection_mode", default=self.config_entry.data.get("connection_mode", "auto")): vol.In(MODE_OPTIONS),
                    vol.Required(
                        "update_interval",
                        default=self.config_entry.options.get("update_interval", DEFAULT_UPDATE_INTERVAL_S),
                    ): vol.All(vol.Coerce(int), vol.Range(min=10, max=600)),
                }
            ),
        )
