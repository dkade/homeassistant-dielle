"""Config flow: UI-based setup, local only."""

from __future__ import annotations

from typing import Any

import voluptuous as vol  # type: ignore[import-not-found]
from homeassistant import config_entries
from homeassistant.core import callback

from .const import (
    CONF_DEVICE_ID,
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

_VALIDATION_ERRORS = {
    "timeout": ERROR_TIMEOUT,
    "malformed_response": ERROR_MALFORMED,
    "unsupported_family": ERROR_UNSUPPORTED_FAMILY,
    "invalid_filemap": ERROR_INVALID_FILEMAP,
    "unreachable": ERROR_UNREACHABLE,
}


class DielleConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the initial setup."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input["host"].strip()
            filemap_json = (user_input.get(CONF_FILEMAP_JSON) or "").strip() or None
            family = user_input.get(CONF_FAMILY, "auto")

            # validate offline inputs first
            if filemap_json:
                try:
                    from pydielle.filemap import load_json

                    fm = load_json(filemap_json, source="config_flow")
                    if family == "auto":
                        family = fm.comunicazione
                    device_id = user_input.get(CONF_DEVICE_ID) or fm.codice_prod or host
                except Exception:  # noqa: BLE001 - user input
                    errors["base"] = ERROR_INVALID_FILEMAP
            else:
                device_id = user_input.get(CONF_DEVICE_ID) or host

            if not errors:
                # unique id: stable per user-declared device id
                await self.async_set_unique_id(f"dielle_{device_id}")
                self._abort_if_unique_id_configured()

                # connection validation is opt-in (checkbox in the form)
                if user_input.get("validate_now"):
                    error = await self._validate(host, int(user_input.get("port", DEFAULT_PORT)), filemap_json, family)
                    if error:
                        errors["base"] = error

            if not errors:
                return self.async_create_entry(
                    title=f"Dielle {device_id}",
                    data={
                        "host": host,
                        "port": int(user_input.get("port", DEFAULT_PORT)),
                        CONF_DEVICE_ID: device_id,
                        CONF_FAMILY: family if family != "auto" else "",
                        CONF_FILEMAP_JSON: filemap_json,
                    },
                    options={"update_interval": DEFAULT_UPDATE_INTERVAL_S},
                )

        schema = vol.Schema(
            {
                vol.Required("host"): str,
                vol.Optional("port", default=DEFAULT_PORT): int,
                vol.Optional(CONF_DEVICE_ID, description="Stable device id (used for unique_id)"): str,
                vol.Optional(CONF_FAMILY, default="auto"): vol.In(FAMILY_OPTIONS),
                vol.Optional(CONF_FILEMAP_JSON): str,
                vol.Optional("validate_now", default=False): bool,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def _validate(self, host: str, port: int, filemap_json: str | None, family: str) -> str | None:
        """Explicit, user-initiated connection validation (one poll)."""
        from .device_status import categorise_error, load_client

        client = load_client(
            {"host": host, "port": port, "filemap_json": filemap_json}
        )
        if family and family != "auto" and client.adapter is None:
            from pydielle.protocols import get_adapter

            try:
                client.adapter = get_adapter(family)
            except Exception:  # noqa: BLE001
                return ERROR_UNSUPPORTED_FAMILY
        try:
            async with client:
                await client.poll()
        except Exception as err:  # noqa: BLE001
            category = categorise_error(err)
            return _VALIDATION_ERRORS.get(category, "unknown")
        return None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return DielleOptionsFlow(config_entry)


class DielleOptionsFlow(config_entries.OptionsFlow):
    """Reconfiguration: host change (IP moves) and polling interval."""

    def __init__(self, config_entry) -> None:
        self.config_entry = config_entry

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            data = {**self.config_entry.data, "host": user_input["host"]}
            self.hass.config_entries.async_update_entry(self.config_entry, data=data)
            return self.async_create_entry(title="", data={"update_interval": user_input["update_interval"]})
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required("host", default=self.config_entry.data["host"]): str,
                    vol.Required(
                        "update_interval",
                        default=self.config_entry.options.get("update_interval", DEFAULT_UPDATE_INTERVAL_S),
                    ): vol.All(vol.Coerce(int), vol.Range(min=10, max=600)),
                }
            ),
        )
