"""Protocol adapter tests: codecs transcribed from app source."""

from __future__ import annotations

import pytest

from pydielle.exceptions import MalformedResponseError
from pydielle.models import MainValues, classify
from pydielle.protocols import (
    SyevoAdapter,
    TwoWaysAdapter,
    decode_discovery,
    get_adapter,
    split_frame,
)


class TestSplitFrame:
    def test_valid(self):
        assert split_frame('["SEC","1","X"]') == ["SEC", "1", "X"]

    def test_rejects_non_json(self):
        with pytest.raises(MalformedResponseError):
            split_frame("garbage")

    def test_rejects_non_string_array(self):
        with pytest.raises(MalformedResponseError):
            split_frame("[1,2,3]")


class TestTwoWaysCodec:
    # char layout (JS substr positions, services.js:2368-2377):
    #   type(0-1) fill(2-5) temp_sec(6-9) stato(10-11) errore(12-13)
    #   fill(14-19) temp_princ(20-23) [fill(24-35) pos_punto(36-37)]
    MV_FULL = "10" + "0000" + "00d7" + "05" + "00" + "000000" + "00f0" + "000000000000" + "01"
    MV_SHORT = "10" + "0000" + "00d7" + "05" + "00" + "000000" + "00f0"

    def test_main_values_decode(self):
        rec = TwoWaysAdapter.decode_record(self.MV_FULL)
        assert rec.record_type == "main_values"
        assert rec.extra["temp_sec"] == 215
        assert rec.extra["stato"] == 5
        assert rec.extra["errore"] == 0
        assert rec.extra["temp_princ"] == 240
        assert rec.extra["pos_punto"] == 1

    def test_main_values_short(self):
        rec = TwoWaysAdapter.decode_record(self.MV_SHORT)
        assert rec.extra["temp_princ"] == 240
        assert "pos_punto" not in rec.extra

    def test_signed_16(self):
        # 0xFF81 = -127 → the Auto sentinel (controllers.js:6242)
        hexrec = "10" + "0000" + "ff81" + "05" + "00" + "000000" + "ff81"
        rec = TwoWaysAdapter.decode_record(hexrec)
        assert rec.extra["temp_sec"] == -127
        mv = MainValues(temp_sec=-127, stato=5, errore=0, temp_princ=-127)
        assert mv.temp_princ_is_auto

    def test_negative_temperature(self):
        # 0xFFF9 = -7
        hexrec = "10" + "0000" + "fff9" + "07" + "02" + "000000" + "fff9"
        rec = TwoWaysAdapter.decode_record(hexrec)
        assert rec.extra["temp_sec"] == -7

    def test_th_state(self):
        rec = TwoWaysAdapter.decode_record("03" + "0a" + "00" + "09" + "02" + "0c")
        assert rec.record_type == "th_state"
        assert rec.extra["stato"] == 9
        assert rec.extra["cod_err"] == 12

    def test_unknown_type_returns_lazy(self):
        rec = TwoWaysAdapter.decode_record("ffabcd")
        assert rec.record_type == "type_255"

    def test_rejects_garbage(self):
        with pytest.raises(MalformedResponseError):
            TwoWaysAdapter.decode_record("zz")

    def test_parse_reply_ignores_header_fields(self):
        adapter = TwoWaysAdapter()
        values = adapter.parse_reply(f'["2WC","1","{self.MV_FULL}"]')
        assert len(values) == 1
        assert values[0].record_type == "main_values"

    def test_main_values_reply(self):
        adapter = TwoWaysAdapter()
        mv = adapter.parse_main_values(f'["2WC","1","{self.MV_FULL}"]')
        assert isinstance(mv, MainValues)
        assert mv.condition.value == 1  # ON (stato 5)
        assert mv.state_name == "run"

    def test_main_values_wrong_verb(self):
        with pytest.raises(MalformedResponseError):
            TwoWaysAdapter().parse_main_values('["SEC","x","y"]')

    def test_main_values_missing_record(self):
        with pytest.raises(MalformedResponseError):
            TwoWaysAdapter().parse_main_values('["2WC","1","030a0009020c"]')


class TestSyevoCodec:
    """18-char fixed-format strings; character positions per services.js:413-478."""

    def test_kind_1_text(self):
        # text runs from the first non-zero character after col 6
        v = SyevoAdapter._decode_field("1" + "1" + "0" * 10 + "J30255")
        assert v.value == "J30255"

    def test_kind_2_integer(self):
        # value from col 13 (18-char string)
        v = SyevoAdapter._decode_field("1" + "2" + "0" * 11 + "00042")
        assert v.value == 42

    def test_kind_3_signed(self):
        # sign char at col 12 ('1' = negative), value from col 13
        v = SyevoAdapter._decode_field("1" + "3" + "0000000000" + "1" + "00025")
        assert v.value == -25

    def test_kind_5_scaled(self):
        # sign at col 10, value from col 11, /100
        v = SyevoAdapter._decode_field("1" + "5" + "00000000" + "0" + "0000750")
        assert v.value == 7.5

    def test_kind_9_signed(self):
        v = SyevoAdapter._decode_field("1" + "9" + "00000000" + "1" + "0000750")
        assert v.value == -750

    def test_all_zeros_is_zero(self):
        v = SyevoAdapter._decode_field("1" + "2" + "0" * 16)
        assert v.value == 0

    def test_batch_read_shape(self):
        a = SyevoAdapter()
        assert a.build_batch_read("S", "E", "T") == '["SEC","3","S","E","T"]'


class TestDiscovery:
    def test_decode_cf4(self):
        reply = decode_discovery('["CF4","2","idZefiro","x","192.168.1.50"]')
        assert reply.device_id == "idZefiro"
        assert reply.ip == "192.168.1.50"

    def test_rejects_short(self):
        with pytest.raises(MalformedResponseError):
            decode_discovery('["CF4","2"]')

    def test_rejects_wrong_verb(self):
        with pytest.raises(MalformedResponseError):
            decode_discovery('["SEC","2","a","b","c"]')


class TestClassification:
    def test_off(self):
        assert classify(0, 0).name == "OFF"
        assert classify(7, 0).name == "OFF"

    def test_error(self):
        assert classify(0, 5).name == "ERROR"
        assert classify(9, 1).name == "ERROR"

    def test_on(self):
        assert classify(5, 0).name == "ON"
        assert classify(2, 0).name == "ON"


class TestAdapterFactory:
    def test_known(self):
        assert get_adapter("syevo").family == "syevo"
        assert get_adapter("2ways").family == "2ways"

    def test_unknown(self):
        from pydielle.exceptions import UnsupportedProtocolError

        with pytest.raises(UnsupportedProtocolError):
            get_adapter("misterways")


class TestWriteFrame:
    """Write frame grammar (device-validated 2026-12-15: setpoint 20->21)."""

    def test_setpoint(self):
        from pydielle.protocols import build_write_frame

        rec = "12005a0014000a00280000000100000000"
        assert build_write_frame(rec, 21) == "0512005a0015000a00280000000100000000"

    def test_combustion_power(self):
        from pydielle.protocols import build_write_frame

        rec = "0e016c00060001000600000001016c0007"
        assert build_write_frame(rec, 5) == "050e016c00050001000600000001016c0007"

    def test_short_record_rejected(self):
        from pydielle.protocols import build_write_frame

        with pytest.raises(MalformedResponseError):
            build_write_frame("1200", 20)
