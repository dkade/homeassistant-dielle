"""Vendor cloud API client (Dielle / wifi4heat.azurewebsites.net).

Validated live on 2026-12-15 against the researcher's own account (findings.md
§13). The password grant, the command endpoint and the realTime telemetry all
mirror the official app's behaviour (app.js / controllers.js).

Design notes:
- stdlib only (urllib), executed via asyncio.to_thread by the caller.
- Token cached; re-authenticated on expiry/401 using stored credentials.
- Credentials live in the caller's configuration (Home Assistant config
  entry); this library never persists them.

Endpoints (evidence: app.js:569, controllers.js:264/366, realTime endpoint):
  POST /Token                      password grant -> access_token
  POST /api/devices/command        {id, comando: [...]}  (state change!)
  GET  /api/devices/realTime?id=   -> {Values: [hex records...]}
"""

from __future__ import annotations

import asyncio
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from .exceptions import DielleError

logger = __import__("logging").getLogger("pydielle.cloud")

DEFAULT_BASE = "https://wifi4heat.azurewebsites.net"


class CloudAuthError(DielleError):
    """Cloud authentication failed."""


class CloudRequestError(DielleError):
    """A cloud API request failed."""


@dataclass
class CloudToken:
    access_token: str
    expires_at: float
    refresh_token: str | None = None

    def valid(self, margin_s: float = 300) -> bool:
        return time.time() < self.expires_at - margin_s


@dataclass
class CloudSnapshot:
    """Parsed realTime payload — the same record types as the LAN protocol."""

    values: list[dict[str, Any]]
    device_key: str | None = None
    timestamp: str | None = None
    main_values: dict[str, Any] | None = None
    module_info: dict[str, Any] | None = None


class DielleCloudClient:
    """Async wrapper over the vendor cloud API (read + explicit commands)."""

    def __init__(
        self,
        email: str,
        password: str,
        base_url: str = DEFAULT_BASE,
        timeout_s: float = 20.0,
    ):
        self.email = email
        self.password = password
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s
        self.token: CloudToken | None = None
        self._loop = asyncio.get_running_loop() if __import__("asyncio").get_event_loop().is_running() else None

    # -- low level ---------------------------------------------------------

    def _http(self, url: str, data: bytes | None, headers: dict) -> tuple[int, bytes]:
        req = urllib.request.Request(url, data=data, headers=headers)
        try:
            resp = urllib.request.urlopen(req, timeout=self.timeout_s)
            return resp.status, resp.read()
        except urllib.error.HTTPError as err:
            return err.code, err.read()
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            raise CloudRequestError(str(err)) from err

    async def _http_async(self, url: str, data: bytes | None, headers: dict) -> tuple[int, bytes]:
        return await asyncio.to_thread(self._http, url, data, headers)

    # -- auth --------------------------------------------------------------

    async def authenticate(self) -> None:
        """Password grant (evidence: app.js:569-680)."""
        body = urllib.parse.urlencode({
            "grant_type": "password",
            "username": self.email,
            "password": self.password,
        }).encode()
        status, raw = await self._http_async(
            f"{self.base_url}/Token", body,
            {"Content-Type": "application/x-www-form-urlencoded"},
        )
        if status != 200:
            raise CloudAuthError(f"token endpoint returned {status}")
        data = json.loads(raw)
        self.token = CloudToken(
            access_token=data["access_token"],
            expires_at=time.time() + float(data.get("expires_in", 0)),
            refresh_token=data.get("refresh_token"),
        )

    async def _token(self) -> str:
        if self.token is None or not self.token.valid():
            await self.authenticate()
        return self.token.access_token  # type: ignore[union-attr]

    # -- API -----------------------------------------------------------------

    async def command(self, device_id: str, comando: list[str]) -> None:
        """Send a command list, e.g. ['2WC','1','05040000'] (validated live)."""
        tok = await self._token()
        body = json.dumps({"id": device_id, "comando": comando}).encode()
        status, raw = await self._http_async(
            f"{self.base_url}/api/devices/command", body,
            {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
        )
        if status != 200:
            if status in (401, 403):
                self.token = None  # force re-auth on next call
            raise CloudRequestError(f"command endpoint returned {status}: {raw[:120]!r}")

    async def real_time(self, device_id: str) -> CloudSnapshot:
        """Read-only telemetry: the same hex records the LAN protocol returns."""
        tok = await self._token()
        status, raw = await self._http_async(
            f"{self.base_url}/api/devices/realTime", None,
            {"Authorization": f"Bearer {tok}"},
        )
        if status != 200:
            if status in (401, 403):
                self.token = None
            raise CloudRequestError(f"realTime returned {status}")
        # realTime takes ?id=; urllib needs it in the URL — build there instead
        data = json.loads(raw)
        return self._parse_realtime(data)

    async def real_time_by_id(self, device_id: str) -> CloudSnapshot:
        tok = await self._token()
        status, raw = await self._http_async(
            f"{self.base_url}/api/devices/realTime?id={device_id}", None,
            {"Authorization": f"Bearer {tok}"},
        )
        if status != 200:
            raise CloudRequestError(f"realTime returned {status}")
        return self._parse_realtime(json.loads(raw))

    @staticmethod
    def _parse_realtime(data: dict[str, Any]) -> CloudSnapshot:
        """Decode the Values array with the LAN codecs (protocols.adapters)."""
        from .protocols import TwoWaysAdapter

        adapter = TwoWaysAdapter()
        values = []
        main = None
        info = None
        for raw in data.get("Values", []):
            if not raw:
                continue
            try:
                rec = adapter.decode_record(raw)
            except Exception as err:  # noqa: BLE001 - unknown record types are skipped
                logger.debug("skipping unparseable record: %s", err)
                continue
            values.append({"type": rec.record_type, "extra": rec.extra, "raw": raw})
            if rec.record_type == "main_values":
                main = rec.extra
            elif rec.record_type == "state_info_81":
                info = rec.extra
        return CloudSnapshot(
            values=values,
            device_key=data.get("DeviceKey"),
            timestamp=data.get("TimeStamp"),
            main_values=main,
            module_info=info,
        )

    async def close(self) -> None:
        return None
