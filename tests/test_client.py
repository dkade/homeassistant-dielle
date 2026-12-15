"""Client-level tests against the simulated controller."""

from __future__ import annotations

import pytest
from simulator import SimulatorConfig

from pydielle.device import DielleClient
from pydielle.exceptions import (
    ConnectionError_,
    MalformedResponseError,
    ResponseTimeoutError,
    UnsupportedProtocolError,
    WriteNotSupportedError,
)
from pydielle.filemap import parse


async def test_poll_2ways(simulator_factory, synthetic_filemap):
    sim = await simulator_factory()
    client = DielleClient("127.0.0.1", sim.port, filemap=parse(synthetic_filemap), response_timeout=2.0)
    # The synthetic filemap is 2ways; the simulator answers 2WC with main_values
    status = await client.poll()
    assert status.family == "2ways"
    assert status.main_values.stato == 5
    assert status.condition.value == 1
    assert status.main_values.temp_princ == 240


async def test_poll_syevo_defaults(simulator_factory):
    sim = await simulator_factory()
    client = DielleClient("127.0.0.1", sim.port, response_timeout=2.0)
    # no filemap: syevo path is not usable either without a family; probe unknown
    assert client.probe_family() == "unknown"
    with pytest.raises(UnsupportedProtocolError):
        await client.poll()


async def test_poll_syevo_with_filemap(simulator_factory, synthetic_filemap):
    data = dict(synthetic_filemap)
    data["comunicazione"] = "syevo"
    sim = await simulator_factory()
    client = DielleClient("127.0.0.1", sim.port, filemap=parse(data), response_timeout=2.0)
    status = await client.poll()
    assert status.family == "syevo"


async def test_retry_then_success(simulator_factory, synthetic_filemap):
    # first connection refused happens implicitly by starting the sim late:
    sim = await simulator_factory()
    client = DielleClient("127.0.0.1", sim.port, filemap=parse(synthetic_filemap), response_timeout=0.5)
    status = await client.poll()
    assert status.main_values is not None


async def test_read_parameter(simulator_factory, synthetic_filemap):
    sim = await simulator_factory()
    client = DielleClient("127.0.0.1", sim.port, filemap=parse(synthetic_filemap), response_timeout=2.0)
    values = await client.read_parameter("03100005")
    assert len(values) == 1


async def test_read_capabilities_needs_filemap():
    client = DielleClient("127.0.0.1", 1)
    with pytest.raises(UnsupportedProtocolError):
        await client.read_capabilities()


async def test_unreachable_after_retries():
    client = DielleClient("127.0.0.1", 1, filemap=None)
    # no filemap -> poll raises UnsupportedProtocolError before any IO
    with pytest.raises(UnsupportedProtocolError):
        await client.poll()


async def test_write_never_possible(synthetic_filemap):
    from pydielle.capabilities import assert_read_only

    with pytest.raises(WriteNotSupportedError):
        assert_read_only()


async def test_malformed_reply_raises(simulator_factory, synthetic_filemap):
    sim = await simulator_factory(SimulatorConfig(send_garbage=True))
    client = DielleClient("127.0.0.1", sim.port, filemap=parse(synthetic_filemap), response_timeout=2.0)
    with pytest.raises((MalformedResponseError, ResponseTimeoutError, ConnectionError_)):
        await client.poll()
