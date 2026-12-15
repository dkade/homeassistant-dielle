"""Live-validated fixtures and behaviour (Zefiro 70, sanitised).

Frames below are SANITISED PHYSICAL-DEVICE OBSERVATIONS captured 2026-12-15
with the owner's explicit authorisation (read-only requests only). They
contain no identifiers, credentials or personal data — the IP is excluded,
the frames themselves carry none.
"""

from __future__ import annotations

import pytest

from pydielle.device import DielleClient
from pydielle.exceptions import MalformedResponseError
from pydielle.protocols import TwoWaysAdapter, get_adapter

# --- sanitised physical-device observations (2026-12-15) --------------------

FRAME_MAIN = '["2WC","1","10000100000000021335001008000000080820"]'
FRAME_MAIN_LATER = '["2WC","1","10000100000000021336001008000000080800"]'
FRAME_EXHAUST = '["2WC","1","12ffff0012000000000100000000000000"]'
FRAME_MODULE_INFO = '["2WC","1","0c8101300001100000010000001500"]'
FRAME_UNSUPPORTED_REGISTER = '["2WC","1",]'
FRAME_ERR_UNSUPPORTED_VERB = '["ERR","1","5"]'


class TestLiveValidatedZefiro70:
    """Behaviour confirmed against the physical Zefiro 70 (2ways family)."""

    def test_main_block_decodes(self):
        rec = TwoWaysAdapter.decode_record(FRAME_MAIN.split('","')[2].rstrip('"]'))
        assert rec.record_type == "main_values"
        assert rec.extra["stato"] == 0  # OFF
        assert rec.extra["errore"] == 0  # none
        assert rec.extra["temp_princ"] == 16  # 16 °C room (whole-degree stove)
        assert rec.extra["temp_sec"] == 0

    def test_main_block_counter_increments(self):
        """Bytes 8-9 changed 0x1335 -> 0x1336 between reads ~1 min apart:
        an incrementing counter (likely operating minutes), not a temperature.
        Semantic label is UNCONFIRMED."""
        a = TwoWaysAdapter.decode_record(FRAME_MAIN.split('","')[2].rstrip('"]'))
        b = TwoWaysAdapter.decode_record(FRAME_MAIN_LATER.split('","')[2].rstrip('"]'))
        assert b.extra != a.extra  # counter ticked

    def test_exhaust_record(self):
        adapter = TwoWaysAdapter()
        values = adapter.parse_reply(FRAME_EXHAUST)
        assert len(values) == 1
        rec = values[0]
        assert rec.record_type == "testout"
        assert rec.extra["valore"] == 18  # 18 °C exhaust (stove off, cooling)
        assert rec.extra["id"] == 0xFFFF

    def test_module_info(self):
        adapter = TwoWaysAdapter()
        values = adapter.parse_reply(FRAME_MODULE_INFO)
        rec = values[0]
        assert rec.record_type == "state_info_81"
        assert rec.extra["liv_pot"] == "0"  # power level '0' (off)
        assert rec.extra["stato_crono"] == 1  # chrono enabled
        assert rec.extra["termostato"] == 21  # setpoint stored on the panel
        assert rec.extra["ind_RS485"] == 16

    def test_unsupported_register_is_skipped_not_error(self):
        adapter = TwoWaysAdapter()
        assert adapter.parse_reply(FRAME_UNSUPPORTED_REGISTER) == []

    def test_wrong_family_command_raises(self):
        adapter = TwoWaysAdapter()
        with pytest.raises(MalformedResponseError):
            adapter.parse_reply(FRAME_ERR_UNSUPPORTED_VERB)


class TestZefiroProfile:
    """Register profile discovered live: minimal set, no 0e/12 config regs."""

    SUPPORTED = {"0310", "0312ffff", "030c81"}
    ABSENT = {"12005a", "0e016c", "0e02a2", "0e023f", "0e038c", "0e0171"}

    def test_adapter_selection(self):
        assert get_adapter("2ways").family == "2ways"


async def test_live_client_poll_against_replayed_frames():
    """Feed the REAL frames through the simulator and poll end-to-end."""
    from simulator import Simulator, SimulatorConfig

    def handler(request: bytes):
        text = request.decode("ascii", errors="replace")
        if "0310" in text:
            return FRAME_MAIN.encode()
        if "0312ffff" in text:
            return FRAME_EXHAUST.encode()
        if "0c81" in text:
            return FRAME_MODULE_INFO.encode()
        return b'["2WC","1",]'

    sim = Simulator(config=SimulatorConfig(respond_delay_s=0.0, extra_handler=handler))
    await sim.start()
    try:
        from pydielle.filemap import parse

        fm = parse({"comunicazione": "2ways", "comandi_log": [{"comando": "0310", "flag_server": True}]})
        client = DielleClient("127.0.0.1", sim.port, filemap=fm, response_timeout=2.0)
        async with client:
            status = await client.poll()
            assert status.family == "2ways"
            assert status.main_values.stato == 0
            assert status.main_values.temp_princ == 16
            values = await client.read_parameter("0312ffff")
            assert values[0].extra["valore"] == 18
            values = await client.read_parameter("030c81")
            assert values[0].extra["termostato"] == 21
    finally:
        if sim._server:
            sim._server.close()
