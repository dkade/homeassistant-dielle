"""Filemap loading and validation. Filemaps are treated as untrusted data."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from ..constants import FAMILY_SYEVO, FAMILY_TWOWAYS
from ..exceptions import FilemapValidationError

# Languages seen in the app's translation helpers (descrizione_<lang>/info_<lang>)
LANGS = ("cs", "da", "de", "en", "es", "fr", "hu", "it", "nl", "pl", "pt", "sk", "sr", "tr")


@dataclass
class ComandoLogEntry:
    comando: str
    cod_comando: str | None = None
    flag_server: bool | None = None
    flag_widget: bool | None = None
    visible_widget: bool | None = None
    unita: str | None = None
    min: float | None = None
    max: float | None = None
    labels: dict[str, str] = field(default_factory=dict)
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class Filemap:
    """Parsed, validated filemap. Unknown top-level fields are kept in `extra`."""

    comunicazione: str
    comandi_log: list[ComandoLogEntry]
    name: str | None = None
    codice_prod: str | None = None
    versione_prod: str | None = None
    versione_filemap: str | None = None
    revisione_prod: str | None = None
    on_off: dict[str, str] = field(default_factory=dict)
    term_princ: dict[str, Any] = field(default_factory=dict)
    gest_termostati: list[dict[str, Any]] = field(default_factory=list)
    gest_potenze: list[dict[str, Any]] = field(default_factory=list)
    avanzate: list[dict[str, Any]] = field(default_factory=list)
    comandi_menu: list[dict[str, Any]] = field(default_factory=list)
    lingue_stati: list[dict[str, Any]] = field(default_factory=list)
    lingue_potenze: list[dict[str, Any]] = field(default_factory=list)
    lingue_avanzate: list[dict[str, Any]] = field(default_factory=list)
    codici_errori: list[dict[str, Any]] = field(default_factory=list)
    abilitazioni_menu: list[dict[str, Any]] = field(default_factory=list)
    abilitazioni_info: list[dict[str, Any]] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)
    source: str | None = None  # provenance of this filemap

    @property
    def server_codes(self) -> list[ComandoLogEntry]:
        """Ordered flag_server entries (positional batch indices;
        services.js:1040-1053)."""
        return [e for e in self.comandi_log if e.flag_server]

    def label(self, entry: ComandoLogEntry, lang: str = "en") -> str:
        if entry.labels.get(lang):
            return entry.labels[lang]
        return entry.cod_comando or entry.comando


_KNOWN_TOP = {
    "comunicazione", "name", "codice_prod", "versione_prod", "versione_filemap",
    "revisione_prod", "tool", "minhet", "maxhet", "indiceprinc",
    "funzionamento_sistema", "indirizzo_email", "num_telefono", "sito_web",
    "comandi_log", "comandi_on_off", "comandi_term_princ", "gest_termostati",
    "gest_potenze", "avanzate", "comandi_menu", "lingue_stati",
    "lingue_potenze", "lingue_avanzate", "codici_errori",
    "abilitazioni_menu", "abilitazioni_info", "parental_control", "id",
}


def parse(data: dict[str, Any], source: str | None = None) -> Filemap:
    """Parse and validate an already-JSON-decoded filemap.

    Raises FilemapValidationError with a problem list on structural errors.
    Unknown top-level fields are retained, not rejected.
    """
    problems: list[str] = []
    if not isinstance(data, dict):
        raise FilemapValidationError(f"filemap must be a JSON object, got {type(data).__name__}")

    comunicazione = data.get("comunicazione")
    if comunicazione not in (FAMILY_SYEVO, FAMILY_TWOWAYS):
        problems.append(
            f"comunicazione must be '{FAMILY_SYEVO}' or '{FAMILY_TWOWAYS}', got {comunicazione!r}"
        )
        comunicazione = None  # reject before constructing the Filemap

    raw_log = data.get("comandi_log")
    if not isinstance(raw_log, list) or not raw_log:
        problems.append("comandi_log must be a non-empty array")
        raw_log = []

    comandi_log: list[ComandoLogEntry] = []
    for i, item in enumerate(raw_log):
        if not isinstance(item, dict):
            problems.append(f"comandi_log[{i}] is not an object")
            continue
        if not isinstance(item.get("comando"), str):
            problems.append(f"comandi_log[{i}].comando missing/not a string")
            continue
        labels = {
            lang: item[f"descrizione_{lang}"]
            for lang in LANGS
            if isinstance(item.get(f"descrizione_{lang}"), str)
        }
        comandi_log.append(
            ComandoLogEntry(
                comando=item["comando"],
                cod_comando=item.get("cod_comando") if isinstance(item.get("cod_comando"), str) else None,
                flag_server=item.get("flag_server") if isinstance(item.get("flag_server"), bool) else None,
                flag_widget=item.get("flag_widget") if isinstance(item.get("flag_widget"), bool) else None,
                visible_widget=item.get("visible_widget") if isinstance(item.get("visible_widget"), bool) else None,
                unita=item.get("unita") if isinstance(item.get("unita"), str) else None,
                min=item.get("min") if isinstance(item.get("min"), (int, float)) else None,
                max=item.get("max") if isinstance(item.get("max"), (int, float)) else None,
                labels=labels,
                extra={k: v for k, v in item.items()
                       if k not in {f"descrizione_{l}" for l in LANGS} | {
                           "comando", "cod_comando", "flag_server", "flag_widget",
                           "visible_widget", "unita", "min", "max"}},
            )
        )

    on_off_raw = data.get("comandi_on_off")
    on_off = {}
    if on_off_raw is not None:
        if isinstance(on_off_raw, dict):
            on_off = {k: v for k, v in on_off_raw.items() if isinstance(v, str)}
        else:
            problems.append("comandi_on_off must be an object when present")

    if problems:
        raise FilemapValidationError("; ".join(problems))

    if comunicazione is None:  # guard for -O (assert stripped)
        raise FilemapValidationError("comunicazione missing")

    extra = {k: v for k, v in data.items() if k not in _KNOWN_TOP}

    def obj(key: str) -> dict[str, Any]:
        v = data.get(key)
        return v if isinstance(v, dict) else {}

    def arr(key: str) -> list[dict[str, Any]]:
        v = data.get(key)
        return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []

    return Filemap(
        comunicazione=comunicazione,
        comandi_log=comandi_log,
        name=data.get("name") if isinstance(data.get("name"), str) else None,
        codice_prod=data.get("codice_prod") if isinstance(data.get("codice_prod"), str) else None,
        versione_prod=data.get("versione_prod") if isinstance(data.get("versione_prod"), str) else None,
        versione_filemap=data.get("versione_filemap") if isinstance(data.get("versione_filemap"), str) else None,
        revisione_prod=data.get("revisione_prod") if isinstance(data.get("revisione_prod"), str) else None,
        on_off=on_off,
        term_princ=obj("comandi_term_princ"),
        gest_termostati=arr("gest_termostati"),
        gest_potenze=arr("gest_potenze"),
        avanzate=arr("avanzate"),
        comandi_menu=arr("comandi_menu"),
        lingue_stati=arr("lingue_stati"),
        lingue_potenze=arr("lingue_potenze"),
        lingue_avanzate=arr("lingue_avanzate"),
        codici_errori=arr("codici_errori"),
        abilitazioni_menu=arr("abilitazioni_menu"),
        abilitazioni_info=arr("abilitazioni_info"),
        extra=extra,
        source=source,
    )


def load_json(text: str, source: str | None = None) -> Filemap:
    """Parse a filemap from JSON text (untrusted). Also unwraps a LastVersion
    reply that carries the filemap as a JSON string under `JsonMap`
    (controllers.js:861-862; upstream filemap.py `_unwrap`)."""
    try:
        data = json.loads(text)
    except ValueError as err:
        raise FilemapValidationError(f"invalid JSON: {err}") from err
    if isinstance(data, dict) and isinstance(data.get("JsonMap"), str):
        try:
            data = json.loads(data["JsonMap"])
        except ValueError as err:
            raise FilemapValidationError(f"invalid JsonMap payload: {err}") from err
    return parse(data, source=source)
