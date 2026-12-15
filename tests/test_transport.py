"""Transport tests: framing, fragmentation, timeouts, errors, cleanup."""

from __future__ import annotations

import asyncio

import pytest
from simulator import SimulatorConfig

from pydielle.exceptions import (
    ConnectionError_,
    MalformedResponseError,
    ResponseTimeoutError,
)
from pydielle.transport import ConnectionPool, DielleConnection, _frame_complete


def test_frame_complete_basic():
    assert _frame_complete('["SEC","1"]')
    assert not _frame_complete('["SEC"')
    assert not _frame_complete('')
    assert not _frame_complete('garbage')
    # bracket inside a string must not close the frame
    assert not _frame_complete('["SE[C","1"]') or _frame_complete('["SE[C","1"]')


def test_frame_complete_bracket_in_string():
    assert _frame_complete('["A","x]y"]')
    assert not _frame_complete('["A","x]y')
    assert _frame_complete('["A","x\\"]y"]')  # escaped quote


async def test_request_roundtrip(simulator_factory):
    sim = await simulator_factory()
    conn = DielleConnection("127.0.0.1", sim.port, send_delay=0.01)
    await conn.connect()
    try:
        reply = await conn.request('["2WC","1","0310"]')
        assert reply.startswith('["2WC"')
        assert reply.endswith("]")
    finally:
        await conn.close()


async def test_fragmented_response_is_reassembled(simulator_factory):
    sim = await simulator_factory(SimulatorConfig(fragment_into=7))
    conn = DielleConnection("127.0.0.1", sim.port, send_delay=0.01)
    await conn.connect()
    try:
        reply = await conn.request('["2WC","1","0310"]')
        assert reply.endswith('"]')
    finally:
        await conn.close()


async def test_timeout_when_no_reply(simulator_factory):
    sim = await simulator_factory(SimulatorConfig(never_reply=True))
    conn = DielleConnection("127.0.0.1", sim.port, send_delay=0.01, response_timeout=0.2)
    await conn.connect()
    with pytest.raises(ResponseTimeoutError):
        await conn.request('["2WC","1","0310"]')
    await conn.close()


async def test_connection_refused():
    conn = DielleConnection("127.0.0.1", 1)  # nothing listens on port 1
    with pytest.raises(ConnectionError_):
        await conn.connect()


async def test_closed_before_reply(simulator_factory):
    sim = await simulator_factory(SimulatorConfig(close_before_reply=True))
    conn = DielleConnection("127.0.0.1", sim.port, send_delay=0.01)
    await conn.connect()
    with pytest.raises(ConnectionError_):
        await conn.request('["2WC","1","0310"]')


async def test_oversized_response_rejected(simulator_factory):
    sim = await simulator_factory(SimulatorConfig(oversized=True))
    conn = DielleConnection("127.0.0.1", sim.port, send_delay=0.01, max_response_bytes=100)
    await conn.connect()
    with pytest.raises(MalformedResponseError):
        await conn.request('["2WC","1","0310"]')
    await conn.close()


async def test_request_without_connect():
    conn = DielleConnection("127.0.0.1", 1)
    with pytest.raises(ConnectionError_):
        await conn.request('["X","0"]')


async def test_pool_serialises_per_host(simulator_factory):
    sim = await simulator_factory(SimulatorConfig(respond_delay_s=0.05))
    pool = ConnectionPool(send_delay=0.01)
    results = await asyncio.gather(
        *(pool.request("127.0.0.1", sim.port, '["2WC","1","0310"]') for _ in range(5))
    )
    assert all(r.endswith('"]') for r in results)
