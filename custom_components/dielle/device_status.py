"""Polling helper: local TCP and/or vendor cloud API, selectable per entry.

Local path: pydielle TCP client (2ways/syevo adapters).
Cloud path: pydielle.cloud (password grant + realTime telemetry; validated
live 2026-12-15). Cloud mode also sends commands; local commands use the
manufacturer's on/off frames validated against the Zefiro 70.
"""

from __future__ import annotations

import asyncio
from typing import Any

from .const import CONF_DEVICE_ID, MODE_CLOUD, MODE_LOCAL
from .pydielle.cloud import DielleCloudClient
from .pydielle.device import DielleClient
from .pydielle.exceptions import ConnectionError_ as LibConnectionError
from .pydielle.exceptions import (
    DielleError,
    FilemapValidationError,
    MalformedResponseError,
    ResponseTimeoutError,
    UnsupportedProtocolError,
)

ERROR_MAP: list[tuple[type[Exception], str]] = [
    (UnsupportedProtocolError, "unsupported_family"),
    (FilemapValidationError, "invalid_filemap"),
    (ResponseTimeoutError, "timeout"),
    (MalformedResponseError, "malformed_response"),
    (LibConnectionError, "unreachable"),
]


def categorise_error(err: Exception) -> str:
    for exc_type, category in ERROR_MAP:
        if isinstance(err, exc_type):
            return category
    return "unknown"


def load_local_client(config: dict[str, Any]) -> DielleClient | None:
    if not config.get("host"):
        return None
    return DielleClient(
        host=config["host"],
        port=int(config.get("port", 80)),
        filemap_json=config.get("filemap_json"),
        response_timeout=5.0,
    )


def load_cloud_client(config: dict[str, Any]) -> DielleCloudClient | None:
    if not (config.get("email") and config.get("password") and config.get(CONF_DEVICE_ID)):
        return None
    return DielleCloudClient(config["email"], config["password"])


async def poll_local(config: dict[str, Any]) -> dict[str, Any]:
    client = load_local_client(config)
    if client is None:
        raise LibConnectionError("no local host configured")
    async with client:
        status = await client.poll()
        extras: dict[str, Any] = {}
        if client.filemap is not None:
            try:
                caps = await client.read_capabilities()
                extras = {
                    label: [v.value if v.value is not None else v.raw for v in values]
                    for label, values in caps.items()
                }
            except DielleError:
                pass
        return {
            "source": "local",
            "family": status.family,
            "stato": status.main_values.stato if status.main_values else None,
            "errore": status.main_values.errore if status.main_values else None,
            "temp_princ": status.main_values.temp_princ if status.main_values else None,
            "temp_sec": status.main_values.temp_sec if status.main_values else None,
            "condition": status.condition.name.lower() if status.condition else None,
            "state_name": status.main_values.state_name if status.main_values else None,
            "error_name": status.main_values.error_name if status.main_values else None,
            "extras": extras,
        }


async def poll_cloud(config: dict[str, Any]) -> dict[str, Any]:
    client = load_cloud_client(config)
    if client is None:
        raise LibConnectionError("cloud mode requires email, password and device id")
    snap = await client.real_time_by_id(config[CONF_DEVICE_ID])
    mv = snap.main_values or {}
    info = snap.module_info or {}
    stato = mv.get("stato")
    errore = mv.get("errore")
    from .pydielle.models import ERROR_NAMES, STATE_NAMES, classify

    condition = None
    if stato is not None and errore is not None:
        condition = classify(stato, errore).name.lower()
    return {
        "source": "cloud",
        "family": "2ways",
        "stato": stato,
        "errore": errore,
        "temp_princ": mv.get("temp_princ"),
        "temp_sec": mv.get("temp_sec"),
        "condition": condition,
        "state_name": STATE_NAMES.get(stato or -1, f"unknown_{stato}"),
        "error_name": ERROR_NAMES.get(errore or -1, f"unknown_{errore}"),
        "extras": {},
        "info81": info,
    }


async def poll_device(config: dict[str, Any]) -> dict[str, Any]:
    """Poll according to the configured mode.

    - cloud: vendor API only.
    - local: TCP only.
    - auto: try local with a short timeout, fall back to cloud.
    """
    mode = config.get("connection_mode", "auto")
    if mode == MODE_CLOUD:
        return await poll_cloud(config)
    if mode == MODE_LOCAL:
        return await poll_local(config)
    # auto: local first (cheap, offline), cloud as fallback
    try:
        local_cfg = dict(config)
        return await asyncio.wait_for(poll_local(local_cfg), timeout=8)
    except (TimeoutError, DielleError):
        return await poll_cloud(config)


async def send_power(config: dict[str, Any], turn_on: bool) -> None:
    """Manufacturer-validated on/off frames (Zefiro 70 live test, findings.md §13).

    State-changing: only called from the switch entity, never by polling code.
    """
    frame = "05040000" if turn_on else "05050000"
    mode = config.get("connection_mode", "auto")
    comando = ["2WC", "1", frame]
    if mode == MODE_CLOUD:
        client = load_cloud_client(config)
        if client is None:
            raise LibConnectionError("cloud mode requires credentials")
        await client.command(config[CONF_DEVICE_ID], comando)
        return
    if mode == MODE_LOCAL:
        client = load_local_client(config)
        if client is None:
            raise LibConnectionError("no local host configured")
        from .pydielle.protocols import get_adapter

        client.adapter = get_adapter("2ways")
        async with client:
            await client._pool.request(client.host, client.port, f'["2WC","1","{frame}"]')
        return
    # auto: cloud is authoritative for commands (local server may be closed
    # after any cloud interaction — findings.md §12)
    client = load_cloud_client(config)
    if client is None:
        raise LibConnectionError("auto mode power control requires cloud credentials")
    await client.command(config[CONF_DEVICE_ID], comando)
