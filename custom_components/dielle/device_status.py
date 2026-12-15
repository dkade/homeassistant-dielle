"""Polling helper that runs pydielle in the executor (stdlib asyncio inside).

pydielle is pure asyncio; HA event loop can host it directly, but the
coordinator keeps it executor-based to be independent of HA's loop policy.
"""

from __future__ import annotations

import asyncio
from typing import Any

from pydielle.device import DielleClient
from pydielle.exceptions import ConnectionError_ as LibConnectionError
from pydielle.exceptions import (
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


def load_client(config: dict[str, Any]) -> DielleClient:
    filemap_json = config.get("filemap_json")
    return DielleClient(
        host=config["host"],
        port=int(config.get("port", 80)),
        filemap_json=filemap_json,
        response_timeout=5.0,
    )


async def poll_device(config: dict[str, Any]) -> dict[str, Any]:
    """One poll cycle; returns a plain dict for the coordinator."""

    async def _run() -> dict[str, Any]:
        client = load_client(config)
        async with client:
            status = await client.poll()
            extras: dict[str, Any] = {}
            if client.filemap is not None:
                for cap_code, values in (await _safe_capabilities(client)).items():
                    extras[cap_code] = [
                        v.value if v.value is not None else v.raw for v in values
                    ]
            return {
                "host": client.host,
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

    return await asyncio.wait_for(_run(), timeout=15)


async def _safe_capabilities(client: DielleClient) -> dict[str, list]:
    try:
        return await client.read_capabilities()
    except DielleError as err:
        # capability reads are best-effort; main values are the core data
        _ = err
        return {}
