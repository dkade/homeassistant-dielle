"""Shared helper for optimistic state after a write.

Cloud telemetry (realTime) refreshes roughly once a minute and the stove
takes tens of seconds to apply a change, so a coordinator refresh right
after a write still reports the old value. Writable entities hold their
optimistic value for PENDING_TTL_S and schedule extra refreshes instead of
snapping back.
"""

from __future__ import annotations

PENDING_TTL_S = 120.0
# extra coordinator refreshes after a command (the cloud updates ~1/min)
REFRESH_DELAYS_S = (10, 25, 45, 75, 110)


def schedule_refreshes(hass, coordinator, timers: list) -> None:
    """(Re)schedule follow-up coordinator refreshes; timers hold cancel callbacks."""
    from homeassistant.helpers.event import async_call_later

    for cancel in timers:
        cancel()
    timers.clear()

    def _refresh(_now) -> None:
        hass.async_create_task(coordinator.async_request_refresh())

    for delay in REFRESH_DELAYS_S:
        timers.append(async_call_later(hass, delay, _refresh))
