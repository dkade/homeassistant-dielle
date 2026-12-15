"""Simulated Dielle/4Heat TCP controller for tests.

Binds to loopback only. Every fixture is synthetic or derived from public
upstream documentation; no physical-device observations are embedded here.

Run standalone: python -m tools.simulator --host 127.0.0.1 --port 8080
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class SimulatorConfig:
    """Scripted behaviour of the fake controller."""

    # main_values hex record: temp_sec 215 (21.5C), stato 5 (run), errore 0,
    # temp_princ 240 (24.0C), pos_punto 1 — synthetic, byte layout per services.js:2368-2377
    main_values_hex: str = "10" + "00d7" + "0000" + "05" + "00" + "000000" + "00f0" + "000000000000" + "01"
    state_raw: str = "1" + "000030" + "00005" + "0"  # syevo fixed-format synthetic
    error_raw: str = "3" + "00000000000" + "0" + "00000000"  # syevo
    temp_raw: str = "5" + "000000000" + "0" + "00000500"  # syevo, /100
    respond_delay_s: float = 0.0
    fragment_into: int = 0  # 0 = single write; >0 = split into N chunks
    close_before_reply: bool = False
    send_garbage: bool = False
    send_unknown_verb: bool = False
    oversized: bool = False
    never_reply: bool = False
    extra_handler: Callable[[bytes], bytes | None] | None = None


class SimulatorProtocol(asyncio.Protocol):
    def __init__(self, config: SimulatorConfig, on_rx):
        self.config = config
        self.on_rx = on_rx
        self.buffer = b""

    def connection_made(self, transport: asyncio.Transport) -> None:
        self.transport = transport

    def data_received(self, data: bytes) -> None:
        self.buffer += data
        self.on_rx(data)
        if b"]" not in data:
            return  # wait for a complete request frame
        request = self.buffer
        self.buffer = b""
        asyncio.get_running_loop().create_task(self._respond(request))

    async def _respond(self, request: bytes) -> None:
        cfg = self.config
        if cfg.respond_delay_s:
            await asyncio.sleep(cfg.respond_delay_s)
        verb = _request_verb(request)
        if cfg.close_before_reply:
            self.transport.close()
            return
        if cfg.never_reply:
            return
        if cfg.extra_handler is not None:
            custom = cfg.extra_handler(request)
            if custom is not None:
                reply = custom
        elif cfg.send_garbage:
            reply = b"this is not json at all"
        elif cfg.send_unknown_verb:
            reply = b'["ZZZ","9","what"]'
        elif cfg.oversized:
            reply = b'["2WC","1","' + b"0" * (cfg_len(cfg)) + b'"]'
        elif verb == "2WC":
            reply = f'["2WC","1","{cfg.main_values_hex}"]'.encode()
        elif verb == "SEC":
            reply = f'["SEC","{cfg.state_raw}","{cfg.error_raw}","{cfg.temp_raw}"]'.encode()
        elif verb == "SEL":
            reply = b'["SEL","0","0001020304"]'
        elif verb == "CF4":
            reply = b'["CF4","2","idZefiro","x","127.0.0.1"]'
        else:
            reply = b'["ERR","1","unknown"]'
        if cfg.fragment_into > 1:
            step = max(1, len(reply) // cfg.fragment_into)
            for i in range(0, len(reply), step):
                self.transport.write(reply[i : i + step])
        else:
            self.transport.write(reply)


def cfg_len(cfg: SimulatorConfig) -> int:
    return 20000


def _request_verb(request: bytes) -> str:
    text = request.decode("ascii", errors="replace").strip()
    if text.startswith('["'):
        return text.split('"')[1]
    return ""


class Simulator:
    """Asyncio TCP server wrapping SimulatorProtocol. Loopback only."""

    def __init__(self, host: str = "127.0.0.1", port: int = 0, config: SimulatorConfig | None = None):
        assert host in ("127.0.0.1", "localhost"), "simulator must bind to loopback"
        self.host = host
        self.port = port
        self.config = config or SimulatorConfig()
        self.received: list[bytes] = []
        self._server: asyncio.Server | None = None

    async def start(self) -> None:
        self._server = await asyncio.start_server(
            lambda r, w: self._handle(r, w), self.host, self.port
        )
        self.port = self._server.sockets[0].getsockname()[1]

    def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        protocol = SimulatorProtocol(self.config, self.received.append)
        protocol.transport = writer
        protocol.connection_made(writer)
        # feed data as it arrives
        async def pump() -> None:
            try:
                while data := await reader.read(4096):
                    protocol.data_received(data)
            except (ConnectionResetError, BrokenPipeError):
                pass

        asyncio.get_running_loop().create_task(pump())

    async def stop(self) -> None:
        if self._server:
            self._server.close()
            await self._server.wait_closed()
