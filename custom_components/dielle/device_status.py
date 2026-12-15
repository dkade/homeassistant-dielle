"""Polling helper: local TCP and/or vendor cloud API, selectable per entry.

Local path: pydielle TCP client (2ways/syevo adapters).
Cloud path: pydielle.cloud (password grant + realTime telemetry; validated
live 2026-12-15). The realTime payload is a POSITIONAL batch: record i
corresponds to the i-th flag_server register of the model filemap (the same
batch semantics the official app uses — services.js:1040). One poll returns
every parameter.
"""

from __future__ import annotations

import asyncio
from typing import Any

from .pydielle.cloud import DielleCloudClient
from .pydielle.device import DielleClient
from .pydielle.exceptions import (
    ConnectionError_ as LibConnectionError,
    DielleError,
    FilemapValidationError,
    MalformedResponseError,
    ResponseTimeoutError,
    UnsupportedProtocolError,
)

from .const import CONF_DEVICE_ID

ERROR_MAP: list[tuple[type[Exception], str]] = [
    (UnsupportedProtocolError, "unsupported_family"),
    (FilemapValidationError, "invalid_filemap"),
    (ResponseTimeoutError, "timeout"),
    (MalformedResponseError, "malformed_response"),
    (LibConnectionError, "unreachable"),
]

BUNDLED_FILEMAP_PATH = "filemaps/zefiro70.json"


def categorise_error(err: Exception) -> str:
    for exc_type, category in ERROR_MAP:
        if isinstance(err, exc_type):
            return category
    return "unknown"


def load_bundled_filemap(source: str = "bundled"):
    """Load the bundled Zefiro 70 model profile (filemaps/zefiro70.json)."""
    from .pydielle.filemap import load_json

    path = Path(__file__).parent / BUNDLED_FILEMAP_PATH
    return load_json(path.read_text(), source=source)


from pathlib import Path  # noqa: E402  (used above; kept next to the loader)


def load_local_client(config: dict[str, Any]) -> DielleClient | None:
    if not config.get("host"):
        return None
    filemap_json = config.get("filemap_json")
    if not filemap_json:
        # default to the bundled model profile when the user gave none
        try:
            filemap_json = (Path(__file__).parent / BUNDLED_FILEMAP_PATH).read_text()
        except OSError:
            filemap_json = None
    return DielleClient(
        host=config["host"],
        port=int(config.get("port", 80)),
        filemap_json=filemap_json,
        response_timeout=5.0,
    )


def load_cloud_client(config: dict[str, Any]) -> DielleCloudClient | None:
    if not (config.get("email") and config.get("password") and config.get(CONF_DEVICE_ID)):
        return None
    return DielleCloudClient(config["email"], config["password"])


def _main_block(mv: dict[str, Any]) -> dict[str, Any]:
    stato = mv.get("stato")
    errore = mv.get("errore")
    from .pydielle.models import ERROR_NAMES, STATE_NAMES, classify

    out: dict[str, Any] = {
        "stato": stato,
        "errore": errore,
        "temp_princ": mv.get("temp_princ"),
        # temp_sec == 0 means "no secondary sensor" on air stoves
        "temp_sec": mv.get("temp_sec") or None,
    }
    if stato is not None and errore is not None:
        out["condition"] = classify(stato, errore).name.lower()
        out["state_name"] = STATE_NAMES.get(stato, f"unknown_{stato}")
        out["error_name"] = ERROR_NAMES.get(errore, f"unknown_{errore}")
    return out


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
        base = {
            "source": "local",
            "family": status.family,
            "extras": extras,
            "info81": None,
        }
        if status.main_values:
            base.update(_main_block({
                "stato": status.main_values.stato,
                "errore": status.main_values.errore,
                "temp_princ": status.main_values.temp_princ,
                "temp_sec": status.main_values.temp_sec,
            }))
        return base


async def poll_cloud(config: dict[str, Any]) -> dict[str, Any]:
    client = load_cloud_client(config)
    if client is None:
        raise LibConnectionError("cloud mode requires email, password and device id")
    snap = await client.real_time_by_id(config[CONF_DEVICE_ID])
    base: dict[str, Any] = {
        "source": "cloud",
        "family": "2ways",
        "extras": {},
        "info81": snap.module_info,
    }
    if snap.main_values:
        base.update(_main_block(snap.main_values))

    # positional batch: record i <-> the i-th flag_server register of the
    # filemap (services.js:1040; confirmed against the device's realTime
    # payload: Values[0]=0310, Values[1]=030C81, Values[2]=0312FFFF, ...)
    try:
        fm = load_bundled_filemap()
    except DielleError:
        fm = None
    server_codes = fm.server_codes if fm else []
    for idx, rec in enumerate(snap.values or []):
        if idx >= len(server_codes):
            break
        entry = server_codes[idx]
        label = entry.cod_comando or entry.comando
        if label in ("519_MAINVALUES", "80_Stato", "79_Errore", "518_INFO81"):
            continue  # already exposed as core entities
        base["extras"][label] = {"type": rec.get("type"), "fields": rec.get("extra", {})}
    return base


async def poll_device(config: dict[str, Any]) -> dict[str, Any]:
    """Poll according to the configured mode.

    - cloud: vendor API only.
    - local: TCP only.
    - auto: try local with a short timeout, fall back to cloud.
    """
    mode = config.get("connection_mode", "auto")
    if mode == "cloud":
        return await poll_cloud(config)
    if mode == "local":
        return await poll_local(config)
    try:
        local_cfg = dict(config)
        return await asyncio.wait_for(poll_local(local_cfg), timeout=8)
    except (DielleError, asyncio.TimeoutError):
        return await poll_cloud(config)


async def send_power(config: dict[str, Any], turn_on: bool) -> None:
    """Manufacturer-validated on/off frames (Zefiro 70 live test, findings.md §13).

    State-changing: only called from the switch entity, never by polling code.
    """
    frame = "05040000" if turn_on else "05050000"
    mode = config.get("connection_mode", "auto")
    comando = ["2WC", "1", frame]
    if mode == "cloud":
        client = load_cloud_client(config)
        if client is None:
            raise LibConnectionError("cloud mode requires credentials")
        await client.command(config[CONF_DEVICE_ID], comando)
        return
    if mode == "local":
        client = load_local_client(config)
        if client is None:
            raise LibConnectionError("no local host configured")
        from .pydielle.protocols import get_adapter

        client.adapter = get_adapter("2ways")
        async with client:
            await client._pool.request(client.host, client.port, f'["2WC","1","{frame}"]')
        return
    # auto: cloud is authoritative for commands (the local server may be
    # closed after any cloud interaction — findings.md §12)
    client = load_cloud_client(config)
    if client is None:
        raise LibConnectionError("auto mode power control requires cloud credentials")
    await client.command(config[CONF_DEVICE_ID], comando)
