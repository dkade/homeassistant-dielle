"""Constants for the Dielle integration."""

from __future__ import annotations

DOMAIN = "dielle"
PLATFORMS = ["sensor", "binary_sensor", "switch", "number", "select"]

CONF_FAMILY = "protocol_family"
CONF_FILEMAP_JSON = "filemap_json"
CONF_DEVICE_ID = "device_id"

# connection mode (user preference; evidence: findings.md §13 — the module's
# LAN port can stay closed after cloud commands, so both paths are supported)
CONF_MODE = "connection_mode"
CONF_EMAIL = "email"
CONF_PASSWORD = "password"
MODE_CLOUD = "cloud"
MODE_LOCAL = "local"
MODE_AUTO = "auto"
DEFAULT_MODE = MODE_AUTO

DEFAULT_UPDATE_INTERVAL_S = 30
MIN_UPDATE_INTERVAL_S = 10
DEFAULT_PORT = 80

ERROR_UNREACHABLE = "unreachable"
ERROR_INVALID_FILEMAP = "invalid_filemap"
ERROR_UNSUPPORTED_FAMILY = "unsupported_family"
ERROR_TIMEOUT = "timeout"
ERROR_MALFORMED = "malformed_response"
