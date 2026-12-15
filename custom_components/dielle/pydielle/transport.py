"""Async TCP transport for the Dielle local protocol.

Framing: the protocol has no length prefix; frames are ASCII JSON arrays.
TCP is a byte stream, so we accumulate bytes until a balanced frame is seen
(bracket depth tracked outside string literals), bounded by
MAX_RESPONSE_BYTES. This corrects the official app's first-packet-is-the-
answer behaviour, which cannot handle TCP fragmentation.
"""

from __future__ import annotations

import asyncio

from .constants import (
    CONNECT_TIMEOUT_S,
    MAX_RESPONSE_BYTES,
    RESPONSE_TIMEOUT_S,
    SEND_DELAY_S,
)
from .exceptions import ConnectionError_, MalformedResponseError, ResponseTimeoutError


def _frame_complete(buffer: str) -> bool:
    """True when the buffer holds a complete JSON-array frame.

    Tracks bracket depth, ignoring brackets inside string literals.
    Evidence: request grammar is `["VERB",...]` — one outer array
    (research/docs/protocol.md §3/§4).
    """
    if not buffer.startswith('["'):
        return False
    depth = 0
    in_string = False
    i = 0
    while i < len(buffer):
        ch = buffer[i]
        if in_string:
            if ch == "\\":
                i += 1  # skip escaped char
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return True
        i += 1
    return False


class DielleConnection:
    """One request/response connection to a controller.

    Per protocol evidence (controllers.js:2044-2299): one exchange per
    connection; send a short delay after connect; close after the reply.
    """

    def __init__(
        self,
        host: str,
        port: int = 80,
        connect_timeout: float = CONNECT_TIMEOUT_S,
        response_timeout: float = RESPONSE_TIMEOUT_S,
        send_delay: float = SEND_DELAY_S,
        max_response_bytes: int = MAX_RESPONSE_BYTES,
    ):
        self.host = host
        self.port = port
        self.connect_timeout = connect_timeout
        self.response_timeout = response_timeout
        self.send_delay = send_delay
        self.max_response_bytes = max_response_bytes
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None

    async def connect(self) -> None:
        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port),
                timeout=self.connect_timeout,
            )
        except (TimeoutError, OSError) as err:
            raise ConnectionError_(f"cannot connect to {self.host}:{self.port}: {err}") from err

    async def request(self, payload: str) -> str:
        """Send one request and read one complete frame."""
        if self._reader is None or self._writer is None:
            raise ConnectionError_("connection not open; call connect() first")
        self._writer.write(payload.encode("ascii"))
        try:
            await self._writer.drain()
        except (ConnectionResetError, BrokenPipeError) as err:
            raise ConnectionError_(f"connection lost while sending: {err}") from err
        await asyncio.sleep(self.send_delay)
        return await self._read_frame()

    async def _read_frame(self) -> str:
        if self._reader is None:  # replace assert: -O strips asserts
            raise ConnectionError_("connection not open")
        buffer = ""
        try:
            while True:
                if len(buffer) >= self.max_response_bytes:
                    raise MalformedResponseError(
                        f"response exceeds {self.max_response_bytes} bytes without a complete frame"
                    )
                try:
                    chunk = await asyncio.wait_for(
                        self._reader.read(self.max_response_bytes - len(buffer)),
                        timeout=self.response_timeout,
                    )
                except TimeoutError as err:
                    raise ResponseTimeoutError(
                        f"no complete response within {self.response_timeout}s"
                    ) from err
                if not chunk:
                    raise ConnectionError_("connection closed before a complete response")
                buffer += chunk.decode("ascii", errors="replace")
                if _frame_complete(buffer):
                    return buffer
        except asyncio.IncompleteReadError as err:  # pragma: no cover - read() does not raise this
            raise ConnectionError_(f"incomplete read: {err}") from err

    async def close(self) -> None:
        if self._writer is not None:
            try:
                self._writer.close()
                await self._writer.wait_closed()
            except (ConnectionError, OSError):
                pass  # closing must never mask the original result
            finally:
                self._writer = None
                self._reader = None


class ConnectionPool:
    """Serialises requests per device and owns connection lifecycle.

    Protocol evidence suggests the controller serves one exchange at a time
    (upstream 4heatlite locks its client for the same reason); we enforce
    this per host.
    """

    def __init__(self, **conn_kwargs: object):
        self._conn_kwargs = conn_kwargs
        self._locks: dict[str, asyncio.Lock] = {}

    def _lock_for(self, host: str) -> asyncio.Lock:
        if host not in self._locks:
            self._locks[host] = asyncio.Lock()
        return self._locks[host]

    async def request(self, host: str, port: int, payload: str) -> str:
        async with self._lock_for(host):
            conn = DielleConnection(host=host, port=port, **self._conn_kwargs)  # type: ignore[arg-type]
            try:
                await conn.connect()
                return await conn.request(payload)
            finally:
                await conn.close()
