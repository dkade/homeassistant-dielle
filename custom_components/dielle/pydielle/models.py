"""Data models: typed values, device state, replies."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any

# Operating states (upstream corroborated: 4heatlite STATE_KEYS,
# esphome example.yaml options; consistent with app classification
# controllers.js:6233). Values beyond this table are reported as raw ints.
STATE_NAMES: dict[int, str] = {
    0: "off",
    1: "check_up",
    2: "ignition",
    3: "stabilization",
    4: "retry_ignition",
    5: "run",
    6: "modulation",
    7: "extinguishing",
    8: "safety",
    9: "block",
    10: "recover_ignition",
    11: "standby",
    13: "run_m",
    30: "ignition",
    31: "ignition",
    32: "ignition",
    33: "ignition",
    34: "ignition",
}

# Error codes (upstream corroborated: 4heatlite ERROR_KEYS)
ERROR_NAMES: dict[int, str] = {
    0: "none",
    1: "safety_thermostat_hv1",
    2: "safety_pressure_switch_hv2",
    3: "exhaust_temp_lowering",
    4: "water_over_temperature",
    5: "exhaust_over_temperature",
    6: "pellet_thermostat_open",
    7: "encoder_no_signal",
    8: "encoder_fan_regulation_failed",
    9: "low_boiler_pressure",
    10: "high_boiler_pressure",
    11: "clock_reset",
    12: "failed_ignition",
    13: "ignition_error",
    14: "ignition_error",
    15: "lack_of_voltage",
    16: "ignition_error",
    17: "ignition_error",
    18: "lack_of_voltage",
    44: "door_error",
}


class DeviceCondition(IntEnum):
    """The coarse classification the official app derives (controllers.js:6233)."""

    OFF = 0
    ON = 1
    ERROR = 2


def classify(stato: int, errore: int) -> DeviceCondition:
    """App classification rule (controllers.js:6233-6235)."""
    if (stato == 0 and errore == 0) or (stato == 7 and errore == 0):
        return DeviceCondition.OFF
    if errore != 0 and stato in (0, 7, 9):
        return DeviceCondition.ERROR
    return DeviceCondition.ON


@dataclass(frozen=True)
class TypedValue:
    """A decoded parameter value with its metadata.

    `pos_punto` is the decimal-position metadata carried in 2ways replies
    (1/2/3 -> factor 0.1/0.01/0.001; controllers.js:23041). `None` for
    records without it.
    """

    record_type: str
    raw: int | str
    value: float | int | str | None = None
    unit: str | None = None
    pos_punto: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class MainValues:
    """Decoded 2ways `main_values` record (services.js:2368-2377).

    Temperatures are signed 16-bit with decimal scaling applied.
    The official app treats -127 as the "Auto" thermostat sentinel
    (controllers.js:6242); we expose the sentinel check separately.
    """

    temp_sec: float
    stato: int
    errore: int
    temp_princ: float
    pos_punto: int | None = None

    @property
    def state_name(self) -> str:
        return STATE_NAMES.get(self.stato, f"unknown_{self.stato}")

    @property
    def error_name(self) -> str:
        return ERROR_NAMES.get(self.errore, f"unknown_{self.errore}")

    @property
    def condition(self) -> DeviceCondition:
        return classify(self.stato, self.errore)

    @property
    def temp_princ_is_auto(self) -> bool:
        return round(self.temp_princ * 100) == -12700 or self.temp_princ == -127


@dataclass(frozen=True)
class DiscoveryReply:
    """Decoded CF4 discovery answer (controllers.js:6216-6224: field 2 = id,
    field 4 = ip)."""

    device_id: str
    ip: str
    raw_fields: tuple[str, ...] = ()
