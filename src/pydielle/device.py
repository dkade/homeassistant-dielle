"""High-level client: connect, poll status, read parameters."""

from __future__ import annotations

import asyncio
import logging
import socket as _socket_module
from dataclasses import dataclass
from typing import Self

from .constants import (
    DEFAULT_TCP_PORT,
    RESPONSE_TIMEOUT_S,
    RETRY_DELAYS_S,
    UDP_BROADCAST_PORT,
    UDP_DISCOVERY_BROADCAST,
    UDP_DISCOVERY_TIMEOUT_S,
    UDP_REPLY_PORT,
)
from .exceptions import (
    ConnectionError_,
    DielleError,
    ResponseTimeoutError,
    UnsupportedProtocolError,
)
from .filemap import Filemap, load_json
from .models import DeviceCondition, DiscoveryReply, MainValues, TypedValue
from .protocols import ProtocolAdapter, decode_discovery, get_adapter
from .transport import ConnectionPool

logger = logging.getLogger("pydielle")


@dataclass
class DeviceStatus:
    """One polling cycle's snapshot."""

    main_values: MainValues | None
    values: list[TypedValue]
    condition: DeviceCondition | None
    family: str


class DielleClient:
    """High-level, read-only client for one controller.

    Usage:
        client = DielleClient("192.168.1.50")           # generic mode
        client = DielleClient("192.168.1.50", filemap=fm)
        async with client:
            status = await client.poll()
    """

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_TCP_PORT,
        filemap: Filemap | None = None,
        filemap_json: str | None = None,
        response_timeout: float = RESPONSE_TIMEOUT_S,
        retries: tuple[float, ...] = RETRY_DELAYS_S,
    ):
        self.host = host
        self.port = port
        if filemap_json is not None:
            filemap = load_json(filemap_json, source="caller")
        self.filemap = filemap
        self.adapter: ProtocolAdapter | None = (
            get_adapter(filemap.comunicazione) if filemap else None
        )
        self.response_timeout = response_timeout
        self.retries = retries
        self._pool = ConnectionPool(
            response_timeout=response_timeout,
        )

    # -- lifecycle ---------------------------------------------------------

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    async def close(self) -> None:
        return None  # connections are per-request; nothing persistent yet

    # -- identity ----------------------------------------------------------

    @property
    def family(self) -> str:
        if self.adapter is None:
            return "unknown"
        return self.adapter.family

    def probe_family(self) -> str:
        """Determine the protocol family from the filemap; without one,
        'unknown' (determining it live requires the Phase 003B validation)."""
        return self.family

    # -- polling -----------------------------------------------------------

    async def poll(self) -> DeviceStatus:
        """One status poll cycle. Retries with backoff on transient errors."""
        if self.adapter is None:
            raise UnsupportedProtocolError(
                "no protocol family known; provide a filemap or validate the device first"
            )
        last_err: DielleError | None = None
        for attempt, delay in enumerate((0.0, *self.retries)):
            if delay:
                await asyncio.sleep(delay)
            try:
                return await self._poll_once()
            except (ConnectionError_, ResponseTimeoutError) as err:
                last_err = err
                logger.warning(
                    "poll attempt %d for %s failed: %s", attempt + 1, self.host, err
                )
        assert last_err is not None
        raise last_err

    async def _poll_once(self) -> DeviceStatus:
        assert self.adapter is not None
        if isinstance(self.adapter, get_adapter_cls("2ways")):
            frame = await self._pool.request(
                self.host, self.port, self.adapter.build_read("0310")
            )
            mv = self.adapter.parse_main_values(frame)
            return DeviceStatus(
                main_values=mv,
                values=self.adapter.parse_reply(frame),
                condition=mv.condition,
                family=self.adapter.family,
            )
        # syevo batch: state, error, temperature codes from the filemap or
        # the upstream-corroborated defaults
        codes = self._syevo_codes()
        frame = await self._pool.request(self.host, self.port, codes)
        values = self.adapter.parse_reply(frame)
        mv = self.adapter.parse_main_values(frame)
        return DeviceStatus(
            main_values=mv,
            values=values,
            condition=mv.condition,
            family=self.adapter.family,
        )

    def _syevo_codes(self) -> str:
        """Build the syevo batch read.

        Without a filemap the upstream-corroborated defaults are used
        (zaubererty const.py ERROR_QUERY shape; app controllers.js:6068).
        """
        from .protocols.adapters import SyevoAdapter

        assert isinstance(self.adapter, SyevoAdapter)
        if self.filemap:
            log = self.filemap.comandi_log
            state = log[0].comando
            error = log[1].comando
            temp = (
                self.filemap.term_princ.get("lett_temperatura")
                if isinstance(self.filemap.term_princ.get("lett_temperatura"), str)
                else log[2].comando if len(log) > 2 else state
            )
            return self.adapter.build_batch_read(state, error, str(temp))
        else:
            state, error, temp = (
                SyevoAdapter.READ_STATE,
                SyevoAdapter.READ_ERROR,
                SyevoAdapter.READ_TEMP_PRINC,
            )
        return self.adapter.build_batch_read(state, error, str(temp))

    # -- parameter reads -----------------------------------------------------

    async def read_parameter(self, code: str) -> list[TypedValue]:
        """Read one parameter by its model code (read-only)."""
        if self.adapter is None:
            raise UnsupportedProtocolError("protocol family unknown")
        frame = await self._pool.request(self.host, self.port, self.adapter.build_read(code))
        return self.adapter.parse_reply(frame)

    async def read_capabilities(self) -> dict[str, list[TypedValue]]:
        """Read every allowlisted monitoring parameter from the filemap."""
        if self.filemap is None:
            raise UnsupportedProtocolError("capabilities require a filemap")
        from .capabilities import capabilities_from_filemap

        result: dict[str, list[TypedValue]] = {}
        for cap in capabilities_from_filemap(self.filemap):
            result[cap.label] = await self.read_parameter(cap.code)
        return result


def get_adapter_cls(family: str) -> type:
    from .protocols.adapters import TwoWaysAdapter

    if family == "2ways":
        return TwoWaysAdapter
    from .protocols.adapters import SyevoAdapter

    return SyevoAdapter


# -- discovery (UDP) ---------------------------------------------------------


async def discover(timeout: float = UDP_DISCOVERY_TIMEOUT_S) -> list[DiscoveryReply]:
    """Broadcast the CF4 discovery frame and collect replies.

    Mirrors controllers.js:2302-2391: send `["CF4","0"]` to broadcast:6666
    and listen on 5555. Binds on all interfaces; never sends outside the
    local broadcast domain.
    """

    loop = asyncio.get_running_loop()
    transport, protocol = await loop.create_datagram_endpoint(
        # 0.0.0.0 is required: the controller answers the broadcast on the
        # requesting interface; there is no way to know it in advance.
        DiscoveryProtocol, local_addr=("0.0.0.0", UDP_REPLY_PORT)
    )
    replies: list[DiscoveryReply] = []
    try:
        sock = transport.get_extra_info("socket")
        sock.setsockopt(_socket_module.SOL_SOCKET, _socket_module.SO_BROADCAST, 1)
        transport.sendto(
            UDP_DISCOVERY_BROADCAST.encode("ascii"), ("255.255.255.255", UDP_BROADCAST_PORT)
        )
        deadline = loop.time() + timeout
        while loop.time() < deadline:
            remaining = deadline - loop.time()
            if remaining <= 0:
                break
            try:
                data, addr = await asyncio.wait_for(
                    protocol.queue.get(), timeout=remaining
                )
            except TimeoutError:
                break
            try:
                reply = decode_discovery(data.decode("ascii", errors="replace"))
                if addr[0] != reply.ip:
                    replies.append(reply)
                else:  # trust the wire address when the frame disagrees
                    replies.append(DiscoveryReply(reply.device_id, addr[0], reply.raw_fields))
            except DielleError as err:
                logger.debug("undecodable discovery reply from %s: %s", addr, err)
    finally:
        transport.close()
    return replies


class DiscoveryProtocol(asyncio.DatagramProtocol):
    def __init__(self) -> None:
        import asyncio as _a

        self.queue: _a.Queue[tuple[bytes, tuple[str, int]]] = _a.Queue()

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self.queue.put_nowait((data, addr))


def parse_last_version_reply(text: str) -> Filemap:
    """Parse the reply of the (opt-in) LastVersion endpoint.

    The reply wraps the filemap as a JSON string under `JsonMap`
    (controllers.js:861-862). Parsing is offline: calling the endpoint is
    the caller's explicit decision, never automatic.
    """
    return load_json(text, source="last_version")
