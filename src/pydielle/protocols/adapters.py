"""Protocol adapters: request construction and response decoding."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ..exceptions import MalformedResponseError
from ..models import DiscoveryReply, MainValues, TypedValue


def split_frame(frame: str) -> list[str]:
    """Split a JSON-array text frame into its string fields.

    The wire format uses `","`-quoted joins (e.g. `["SEC","1","J3025..."]`).
    Two parsers: strict JSON first, then the official app's lenient
    replace/split approach — needed because the device emits frames that are
    NOT valid JSON (device-verified: `["2WC","1",]` for an unsupported
    register has a trailing comma).
    """
    import json

    try:
        data = json.loads(frame)
        if isinstance(data, list) and all(isinstance(x, str) for x in data):
            return data
    except (ValueError, TypeError):
        pass
    # lenient fallback (mirrors controllers.js:291-293); also accepts the
    # device's non-JSON empty-value frame ["2WC","1",]
    stripped = frame.strip()
    if not (stripped.startswith('["') and stripped.endswith(']')):
        raise MalformedResponseError(f"frame is not a JSON string array: {frame[:80]!r}")
    inner = stripped[2:-1]  # strip leading [" and trailing ]
    inner = inner.removesuffix('",')  # trailing comma from empty value fields
    if not inner:
        return []
    parts = inner.split('","') if '","' in inner else inner.split(',')
    return [p.strip('"') for p in parts]


class ProtocolAdapter(ABC):
    """Common adapter interface. Read-only operations only."""

    #: protocol family identifier (filemap `comunicazione` value)
    family: str = ""

    @abstractmethod
    def build_read(self, code: str) -> str:
        """Build a read request frame for one parameter code."""

    @abstractmethod
    def parse_reply(self, frame: str) -> list[TypedValue]:
        """Decode a reply frame into typed values."""

    @abstractmethod
    def parse_main_values(self, frame: str) -> MainValues:
        """Decode the main status values out of a reply frame."""


class SyevoAdapter(ProtocolAdapter):
    """syevo family: SEC commands with fixed-format value strings.

    Value codec transcribed from SERVIZI.estraivalore (services.js:413-478).
    Reply frames are positional: `["SEC",<state>,<error>,<temp>,...]` in
    batch reads (controllers.js:6247-6251).
    """

    family = "syevo"

    # Read codes corroborated upstream (zaubererty const.py) and used by the
    # app's commented examples (controllers.js:246). Model filemaps may
    # override them.
    READ_STATE = "I30001000000000000"
    READ_ERROR = "I30002000000000000"
    READ_TEMP_PRINC = "I30017000000000000"

    def build_read(self, code: str) -> str:
        # Batch read of state, error and temperature plus the given code
        # (controllers.js:6068 shape: ["SEC","3",<stato>,<errore>,<temp>]).
        return f'["SEC","3","{code}"]'

    def build_batch_read(self, state_code: str, error_code: str, temp_code: str) -> str:
        return f'["SEC","3","{state_code}","{error_code}","{temp_code}"]'

    def parse_reply(self, frame: str) -> list[TypedValue]:
        fields = split_frame(frame)
        values = [self._decode_field(f) for f in fields[1:]]
        return values

    def parse_main_values(self, frame: str) -> MainValues:
        fields = split_frame(frame)
        if fields[0] != "SEC" or len(fields) < 4:
            raise MalformedResponseError(f"unexpected SEC reply shape: {frame[:80]!r}")
        stato = int(self._decode_field(fields[1]).value or 0)
        errore = int(self._decode_field(fields[2]).value or 0)
        temp = float(self._decode_field(fields[3]).value or 0.0)
        return MainValues(temp_sec=0.0, stato=stato, errore=errore, temp_princ=temp)

    @staticmethod
    def _decode_field(stringa: str) -> TypedValue:
        """Decode one fixed-format value string (services.js:413-478).

        The app slices fixed character positions; we mirror that exactly.
        """
        if len(stringa) < 2:
            return TypedValue(record_type="syevo_short", raw=stringa, value=stringa)
        kind = stringa[1]
        if kind == "1":  # text value, from col 6, leading zeros skipped
            g = 6
            while g < 18 and stringa[g] == "0":
                g += 1
            value = 0 if g == 18 else stringa[g:]
            return TypedValue(record_type="syevo_text", raw=stringa, value=value)
        if kind in ("2", "3", "5", "9"):
            if kind == "2":
                g, sign, scale = 13, 1, 1
            elif kind == "3":
                g, sign, scale = 13, (-1 if stringa[12] != "0" else 1), 1
            else:  # 5 and 9
                g, sign = 11, (-1 if stringa[10] != "0" else 1)
                scale = 100 if kind == "5" else 1
            while g < 18 and stringa[g] == "0":
                g += 1
            if g == 18:
                return TypedValue(record_type=f"syevo_{kind}", raw=stringa, value=0)
            number = int(stringa[g:]) * sign
            return TypedValue(
                record_type=f"syevo_{kind}",
                raw=stringa,
                value=number / scale if scale != 1 else number,
            )
        return TypedValue(record_type=f"syevo_unknown_{kind}", raw=stringa, value=stringa)


class TwoWaysAdapter(ProtocolAdapter):
    """2ways family: 2WC commands with hex typed records.

    Value codec transcribed from SERVIZI2W.estraivalori (services.js:2305-2397).
    Register addresses corroborated by 4heatlite const.py.
    """

    family = "2ways"

    REGISTER_MAIN_SENSORS = "0310"  # 4heatlite QUERY_SENSORS; device-verified on Zefiro 70
    REGISTER_EXHAUST = "0312ffff"  # 4heatlite QUERY_EXHAUST; device-verified
    REGISTER_MODULE_INFO = "030c81"  # 4heatlite QUERY_MODULE_INFO; device-verified
    REGISTER_TARGET_TEMP = "12005a"  # 4heatlite QUERY_CONFIG (absent on Zefiro 70)
    REGISTER_POWER = "0e016c"  # 4heatlite (absent on Zefiro 70)

    def build_read(self, code: str) -> str:
        return f'["2WC","1","{code}"]'

    def parse_reply(self, frame: str) -> list[TypedValue]:
        fields = split_frame(frame)
        if fields[0] == "ERR":
            # device-verified: ERR 1,5 = command not supported by this family
            # (the Zefiro 70 answers ERR to SEC/SEL)
            raise MalformedResponseError(
                f"controller rejected the command: {frame[:80]!r}"
            )
        values = []
        for raw in fields[2:]:  # ["2WC","1",<value>,...]
            if not raw:
                # device-verified: an EMPTY value field means the register is
                # not present on this controller (not an error)
                continue
            values.append(self.decode_record(raw))
        return values

    def parse_main_values(self, frame: str) -> MainValues:
        fields = split_frame(frame)
        if fields[0] != "2WC":
            raise MalformedResponseError(f"unexpected 2WC reply: {frame[:80]!r}")
        for raw in fields[2:]:
            record = self.decode_record(raw)
            if record.record_type == "main_values":
                ex = record.extra
                return MainValues(
                    temp_sec=float(ex["temp_sec"]),
                    stato=int(ex["stato"]),
                    errore=int(ex["errore"]),
                    temp_princ=float(ex["temp_princ"]),
                    pos_punto=ex.get("pos_punto"),
                )
        raise MalformedResponseError(f"no main_values record in reply: {frame[:80]!r}")

    @staticmethod
    def decode_record(hexx: str) -> TypedValue:
        """Decode one hex typed record (services.js:2305-2397 transcribed)."""
        if len(hexx) < 2:
            raise MalformedResponseError("empty value record")
        try:
            rtype = int(hexx[0:2], 16)
        except ValueError as err:
            raise MalformedResponseError(f"non-hex record type: {hexx[:8]!r}") from err

        def byte(pos: int) -> int:
            return int(hexx[pos * 2 : pos * 2 + 2], 16)

        def s16(char_pos: int) -> int:
            v = int(hexx[char_pos * 2 : char_pos * 2 + 4], 16)
            return v - 65536 if v > 32767 else v  # services.js:2292

        if rtype == 0x10:  # main_values
            temp_sec = s16(3)
            stato = byte(5)
            errore = byte(6)
            temp_princ = s16(10)
            if len(hexx) > 36:
                return TypedValue(
                    "main_values", hexx, extra={
                        "temp_sec": temp_sec, "stato": stato, "errore": errore,
                        "temp_princ": temp_princ, "pos_punto": byte(18),
                    },
                )
            return TypedValue(
                "main_values", hexx, extra={
                    "temp_sec": temp_sec, "stato": stato, "errore": errore,
                    "temp_princ": temp_princ,
                },
            )
        if rtype == 0x03:  # th_state
            return TypedValue("th_state", hexx, extra={
                "id": byte(1), "parent": byte(2),
                "stato": byte(3), "tipo_err": byte(4), "cod_err": byte(5),
            })
        if rtype == 0x02:  # th_temp
            return TypedValue("th_temp", hexx, extra={"id": byte(1), "parent": byte(2), "temperatura": s16(3)})
        if rtype == 0x01:  # th_all
            return TypedValue("th_all", hexx, extra={
                "id": byte(1), "parent": byte(2), "abilitazione": byte(3),
                "status": byte(4), "valore": byte(5), "min": byte(6),
                "max": byte(7), "read_only": byte(8), "temperatura": byte(9),
            })
        if rtype == 0x06:  # pw_all
            return TypedValue("pw_all", hexx, extra={
                "id": byte(1), "valore": byte(2), "min": byte(3),
                "max": byte(4), "read_only": byte(5),
            })
        if rtype == 0x08:  # crono_enb
            return TypedValue("crono_enb", hexx, extra={"id": byte(1), "stato": byte(2), "modalita": byte(3)})
        if rtype == 0x0B:  # stat_syst
            return TypedValue("stat_syst", hexx, extra={"id": byte(1), "stato": byte(2), "var_stato": byte(3)})
        if rtype == 0x0C:  # state_info
            rid = byte(1)
            if rid in (0x00, 0x01, 0x80):
                text = "".join(chr(int(hexx[i * 2 + 4 : i * 2 + 6], 16)) for i in range((len(hexx) - 4) // 2))
                return TypedValue("state_info", hexx, value=text, extra={"id": rid})
            if rid == 0x81:
                extra: dict[str, Any] = {
                    "id": rid, "stato_crono": byte(2),
                    "liv_pot": chr(int(hexx[6:8], 16)), "lingua": byte(4),
                    "num_ricetta": byte(5), "ind_RS485": byte(6),
                    "termostato": int(hexx[24:28], 16),
                }
                if len(hexx) > 28:
                    extra["pos_punto"] = byte(14)
                return TypedValue("state_info_81", hexx, extra=extra)
        if rtype == 0x0E:  # par_value
            return TypedValue("par_value", hexx, extra={
                "id": int(hexx[2:6], 16), "valore": s16(3), "min": s16(5),
                "max": s16(7), "read_only": byte(9), "pos_punto": byte(10),
                "step_incr": int(hexx[22:26], 16), "IDPAR": int(hexx[26:30], 16),
            })
        if rtype == 0x12:  # testout / sensor record (services.js:2381)
            # layout: id(u16) valore(s16) min(s16) max(s16) read_only pos_punto
            #   step_incr(u16) [pad] test_timer(u16 at chars 30-33)
            return TypedValue("testout", hexx, extra={
                "id": int(hexx[2:6], 16), "valore": s16(3), "min": s16(5),
                "max": s16(7), "read_only": byte(9), "pos_punto": byte(10),
                "step_incr": int(hexx[22:26], 16),
                "test_timer": int(hexx[30:34], 16) if len(hexx) >= 34 else 0,
            })
        if rtype == 0x22:  # th_all_2
            return TypedValue("th_all_2", hexx, extra={
                "id": byte(1), "parent": byte(2), "abilitazione": byte(3),
                "status": byte(4), "valore": s16(5), "min": s16(7),
                "max": s16(9), "temperatura": s16(13), "pos_punto": byte(15),
            })
        # 0x12 testout and future types: decoded lazily
        return TypedValue(f"type_{rtype}", hexx)


def decode_discovery(frame: str) -> DiscoveryReply:
    """Decode a CF4 discovery answer.

    Field layout verified from controllers.js:6216-6224: [2]=device id,
    [4]=ip.
    """
    fields = split_frame(frame)
    if fields[0] != "CF4" or len(fields) < 5:
        raise MalformedResponseError(f"unexpected CF4 reply: {frame[:80]!r}")
    return DiscoveryReply(device_id=fields[2], ip=fields[4], raw_fields=tuple(fields))


def get_adapter(family: str) -> ProtocolAdapter:
    if family == "syevo":
        return SyevoAdapter()
    if family == "2ways":
        return TwoWaysAdapter()
    from ..exceptions import UnsupportedProtocolError

    raise UnsupportedProtocolError(f"unknown protocol family: {family!r}")


def build_write_frame(record: str, value: int) -> str:
    """Build a 2WC write frame from the last-read record with a new value.

    Verified grammar (upstream 4heatlite `_record_frame`; consistent with the
    app's cached records, findings.md §13): opcode 05 + record[:6] (register)
    + value (4 hex) + record[10:] (the rest of the read record unchanged).

    Device-validated on the Zefiro 70 (2026-12-15): setpoint 20->21 and
    combustion power 6->5 both took effect in the next realTime poll.
    """
    if len(record) < 12:
        raise MalformedResponseError(f"record too short to build a write frame: {record!r}")
    return f"05{record[:6]}{int(value) & 0xFFFF:04x}{record[10:]}"
