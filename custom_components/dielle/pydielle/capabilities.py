"""Capability registry: the explicit read-only allowlist.

Master directive: never expose every writable register automatically.
Classification evidence lives in research/docs/command-reference.md and
filemap-schema.md. Only `MONITORING` parameters may become entities.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .exceptions import WriteNotSupportedError
from .filemap import Filemap


@dataclass(frozen=True)
class ParameterCapability:
    """A filemap parameter promoted to an integration capability."""

    code: str  # read code (comandi_log.comando)
    label: str  # stable label (cod_comando) or fallback
    unit: str | None
    min_value: float | None
    max_value: float | None
    kind: str  # allowlist class, see ALLOWLIST
    name: str | None = None  # English display name (filemap descrizione_en)


# Parameter label classes we consider safe monitoring. Labels come from the
# vendor's own cod_comando strings ("76_Temperatura fumi" style) plus the
# fixed convention of indexes 0/1 (state/error).
MONITORING_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("temperatura", "temperature"),
    ("temp ", "temperature"),
    ("pressione", "pressure"),
    ("potenza", "power"),
    ("stato", "state"),
    ("errore", "error"),
    ("ore ", "hours"),
    ("ore/", "hours"),
    ("counter", "counter"),
    ("cleaning", "counter"),
    ("service", "counter"),
    ("ventola", "fan"),
    ("fan", "fan"),
    ("flusso", "flow"),
    ("aria", "air"),
)

# Classes that must NEVER become entities, even if flagged writable.
EXCLUDED_KEYWORDS: tuple[str, ...] = (
    "sblocco", "unblock", "reset", "servizio", "service mode", "manutenzione",
    "calibraz", "parametr", "pin ", "wifi", "wi-fi", "ssid", "provisioning",
)


def _classify(label: str) -> str | None:
    low = label.lower()
    if any(x in low for x in EXCLUDED_KEYWORDS):
        return None
    for keyword, kind in MONITORING_KEYWORDS:
        if keyword in low:
            return kind
    return None


def capabilities_from_filemap(fm: Filemap) -> list[ParameterCapability]:
    """Derive the read-only monitoring capabilities from a validated filemap.

    Only comandi_log entries flagged for server polling and matching the
    monitoring allowlist become capabilities. Main-values, state and error
    entries (indexes 0/1 and 519_MAINVALUES) map to dedicated entities.
    """
    caps: list[ParameterCapability] = []
    seen_codes: set[str] = set()
    for idx, entry in enumerate(fm.server_codes):
        if entry.comando in seen_codes:
            continue
        seen_codes.add(entry.comando)
        label = entry.cod_comando or entry.comando
        low = label.lower()
        # structural registers are handled by the core entities, not the
        # generic sensor list (their meaning comes from the record type)
        if "mainvalues" in low:
            kind = "main_values"
        elif "info81" in low:
            kind = "module_info"
        elif "termostato" in low:
            kind = "temperature"  # thermostat setpoint register
        else:
            kind_v: str | None = _classify(label)
            if kind_v is None:
                if any(x in low for x in EXCLUDED_KEYWORDS):
                    continue  # safety/service registers: never exposed
                kind_v = "parameter"  # vendor filemap register, no keyword match
            kind = kind_v
        caps.append(
            ParameterCapability(
                code=entry.comando,
                label=label,
                unit=entry.unita,
                min_value=entry.min,
                max_value=entry.max,
                kind=kind,
                name=(entry.labels.get("en") or None),
            )
        )
    return caps


def assert_read_only() -> None:
    """Guard: pydielle does not implement writes; any attempt raises."""
    raise WriteNotSupportedError("pydielle implements read-only operation only")


def redact_filemap(fm: Filemap) -> dict[str, Any]:
    """Diagnostics-safe view of a filemap (no identifiers, no labels bulk)."""
    return {
        "comunicazione": fm.comunicazione,
        "codice_prod": "<redacted>",
        "versione_prod": fm.versione_prod,
        "versione_filemap": fm.versione_filemap,
        "parameter_count": len(fm.comandi_log),
        "server_parameter_count": len(fm.server_codes),
        "capabilities": [c.label for c in capabilities_from_filemap(fm)],
    }
