# Filemap sources — existing examples and parsers inventory

Search date: 2026-12-15. Scope: extracted APK (`research/extracted/dielle/`)
and the three cloned upstream repos (`research/upstream/`, gitignored).

## Bundled filemaps / fixtures in the APK

- None. Searched `assets/www/` (32 JSON files — all i18n or UI data), the
  `js/` payload, and resource JSON. The app hard-codes only demo widget data
  (`controllers.js:13474-13476`, ids `id1252..id1254` with fake values and a
  commented sample device record at controllers.js:13495 — illustrative of
  the device-record shape, NOT a filemap). No `comandi_log` example exists
  in the APK. (Verified by grep over all bundled JSON and JS.)

## Upstream artefacts mentioning filemaps

| Artefact | Provenance | Licence | Relevance |
|----------|-----------|---------|-----------|
| `homeassistant-4heatlite/custom_components/4heatlite/filemap.py` | pafernanr/homeassistant-4heatlite, commit 2c13d888 | GPL — INSPECT ONLY, not reusable in this project without GPL compliance | working downloader/parser: caches `2ways_<codice_prod>_<versione_prod>.json`, unwraps `JsonMap`, validates presence of `gest_potenze`; downloads unauthenticated from `DeviceTypes/LastVersion?id=2ways\|<code>\|<ver>` with User-Agent `okhttp/3.10.0` |
| `homeassistant-4heatlite/docs/SENSORS.md` | same, GPL | documents a full 2ways register map decoded from filemap records (`12`/`0e`/`0c` groups), `comandi_menu` gating of remote zones, temperature-unit detection | richest public semantics for the 2ways family |
| `homeassistant-4heat/custom_components/4heat/const.py` | zaubererty, commit fe2c659 | MIT | syevo code dictionary (`I30001`…, `J30253/54/55`) and state/error tables |
| `4heat-esphome/example.yaml` + README | leoshusar, commit 30fb87a | MIT | datapoint naming conventions, UART-level |

No upstream repository bundles an actual per-model filemap JSON — they all
download or hard-code. No public filemap sample was found in either project.

## Licensing position for the future library

- GPL (pafernanr): may be read for understanding; no code or data files may
  be copied into this project unless this project accepts GPL. The register
  MAP as factual data (register addresses, semantics) is used as
  cross-checking evidence only; the library will derive everything from its
  own filemap parser.
- MIT (zaubererty, leoshusar): permissive; still not copied in this phase.
- Real filemaps are vendor configuration data: any filemap obtained from the
  researcher's own device may be used locally for interoperability but must
  not be redistributed in this public repository (same policy as the APK).
