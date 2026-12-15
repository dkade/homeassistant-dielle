"""Additional coverage: capabilities reads, rare record types, discovery."""

from __future__ import annotations

from pydielle.device import DielleClient, discover
from pydielle.filemap import parse
from pydielle.models import DiscoveryReply
from pydielle.protocols import TwoWaysAdapter, decode_discovery


async def test_read_capabilities_against_simulator(simulator_factory, synthetic_filemap):
    sim = await simulator_factory()
    client = DielleClient("127.0.0.1", sim.port, filemap=parse(synthetic_filemap), response_timeout=2.0)
    result = await client.read_capabilities()
    # state + error + 2 allowlisted monitoring params (Mistero excluded, unblock excluded)
    assert set(result) == {
        "80_Stato", "79_Errore", "76_Temperatura fumi", "6_Temperatura ambiente",
    }


def test_state_info_ascii():
    # id 0x80 followed by ASCII "OK" (0x4f 0x4b) — synthetic
    rec = TwoWaysAdapter.decode_record("0c80" + "4f4b")
    assert rec.record_type == "state_info"
    assert rec.value == "OK"


def test_state_info_81():
    # JS: stato_crono substr(4), liv_pot substr(6), lingua 8, ricetta 10,
    # RS485 12, fill 14-23, termostato substr(24,4), pos_punto substr(30,2)?
    # -> adapter reads pos_punto via byte(14) = chars 28-29 (len>28 branch)
    hexrec = "0c81" + "01" + "35" + "00" + "01" + "05" + "000000" + "0000" + "0010" + "02"
    rec = TwoWaysAdapter.decode_record(hexrec)
    assert rec.record_type == "state_info_81"
    assert rec.extra["termostato"] == 16
    assert rec.extra["pos_punto"] == 2


def test_par_value():
    # id u16 at chars 2-5, valore s16 at chars 6-9, min 10-13, max 14-17,
    # read_only byte 9 (chars 18-19), pos_punto chars 20-21, step 22-25, IDPAR 26-29
    hexrec = "0e" + "0200" + "0090" + "0032" + "0190" + "00" + "01" + "000a" + "0200"
    rec = TwoWaysAdapter.decode_record(hexrec)
    assert rec.record_type == "par_value"
    assert rec.extra["id"] == 512
    assert rec.extra["valore"] == 144
    assert rec.extra["pos_punto"] == 1


def test_th_all_2():
    # JS: valore substr(10,4), min 14, max 18, fill 22-25, temperatura 26,
    # pos_punto substr(30,2) -> adapter byte(15) = chars 30-31
    hexrec = "22" + "0a" + "00" + "01" + "05" + "00f0" + "0032" + "012c" + "0000" + "00f0" + "01"
    rec = TwoWaysAdapter.decode_record(hexrec)
    assert rec.record_type == "th_all_2"
    assert rec.extra["valore"] == 240
    assert rec.extra["min"] == 50
    assert rec.extra["max"] == 300


def test_pw_all():
    rec = TwoWaysAdapter.decode_record("06" + "0a" + "05" + "01" + "07" + "00")
    assert rec.record_type == "pw_all"
    assert rec.extra["valore"] == 5


def test_crono_enb_and_stat_syst():
    a = TwoWaysAdapter.decode_record("08" + "0a" + "01" + "02")
    assert a.record_type == "crono_enb"
    b = TwoWaysAdapter.decode_record("0b" + "0a" + "01" + "03")
    assert b.record_type == "stat_syst"


def test_discovery_trusts_wire_address():
    # if the frame's ip field disagrees with the sender address, both kept
    reply = decode_discovery('["CF4","2","dev1","x","10.0.0.9"]')
    assert reply.ip == "10.0.0.9"
    assert isinstance(reply, DiscoveryReply)


async def test_discovery_times_out_cleanly():
    # no responder anywhere; must return an empty list, not raise
    replies = await discover(timeout=0.3)
    assert replies == []
