# Filemap schema — preliminary, evidence-backed

Reconstructed from every field access in Dielle APP 0.9.1 (`assets/www/js/`).
Top-level fields: 25 confirmed accessed; nested arrays: 12. Only fields the
app actually reads/writes are listed; the filemap may contain more
(unseen) fields. Confidence: S = statically confirmed access in app code;
I = inferred semantics. Type values are as consumed by JS
(`angular.fromJson`), not validated.

## Top level

| Field | Type | Purpose | Confidence | Key evidence |
|-------|------|---------|------------|--------------|
| `comunicazione` | string, `'syevo'` \| `'2ways'` | protocol family selector; first char of `cod` also encodes 1/2 | S | services.js:480, 1775; controllers.js:91 |
| `comandi_log` | array | master ordered list of parameter descriptors; server-polled subset flagged | S | services.js:1040, 2157; controllers.js:883 |
| `comandi_on_off` | object | model-specific action codes | S | controllers.js:58 |
| `comandi_term_princ` | object | primary thermostat read/write codes | S | services.js:2006; controllers.js:15255 |
| `gest_termostati` | array | thermostat descriptors incl. 24h heating | S | services.js:1821-1878 |
| `gest_potenze` | array | power-level descriptors | S | services.js:529, 1893 |
| `avanzate` | array | advanced parameters | S | services.js:1953 |
| `comandi_menu` | array | menu structure | S | services.js:2126 |
| `funzionamento_sistema` | string (code) | system operating-mode read code | S | services.js:1993 |
| `lingue_stati` | array | state enum with per-language labels | S | services.js:486 |
| `lingue_potenze`, `lingue_avanzate`, `codici_errori` | arrays | per-language labels for power levels / advanced params / error codes | S | services.js:599, 1982, 705 |
| `abilitazioni_menu` | array | menu enablement flags | S | controllers.js:7641 |
| `abilitazioni_info` | array | info-page enablement | S | controllers.js:23174 |
| `tool` | string | tool/technology tag, default `'a+a'` when absent | S | controllers.js:14641-14646 |
| `codice_prod` | string | product/model code | S | controllers.js:843 |
| `versione_prod` | string | firmware/product version | S | controllers.js:843 |
| `versione_filemap` | string | filemap revision (sent to controller in CF6) | S | controllers.js:943 |
| `revisione_prod` | string | carried across updates | S | controllers.js:863 |
| `name` | string \| null | factory device name | S | controllers.js:18921 |
| `id` | injected at runtime (app sets `filemap.id = caldaia.id`) | — | S | controllers.js:864, 18919 |
| `minhet`, `maxhet` | number | heating limits | S | controllers.js:8641 |
| `indirizzo_email`, `num_telefono`, `sito_web` | string | support contact info | S | controllers.js:23137-23159 |
| `parental_control` | object | parental-control feature flags | S | controllers.js:13704 |
| `indiceprinc` | number | index of primary element | S | controllers.js:15217 |
| `auto`, `comando_auto`, `flag_linee_pot` | fields consumed from gest_potenze/related (see below) | | S | services.js:645 |

## Nested structures

`comandi_log[i]` (services.js:1040-1053, 2157-2198; controllers.js:967-1000):
`comando` (read code string), `cod_comando` (stable label like
`'76_Temperatura fumi'`, `'519_MAINVALUES'`), `flag_server` (polled in
server batch), `flag_widget`, `visible_widget`, `flag_app`, `flag_grafico`,
`flag_info`, `visible_info`, `unita` (unit label), `potenza_cod` (link to
power-level display), `min`, `max`, plus `descrizione_<lang>` for
14 languages (cs,da,de,en,es,fr,hu,it,nl,pl,pt,sk,sr,tr).

`gest_termostati[i]`: `cod`, `lett_term` (read code), `scritt_term` (write
code, syevo-only usage), `lett_val_min`, `lett_val_max`, `principale`
(bool, primary thermostat), `twenty4heating_flag` (bool, 24h-heating capable)
(services.js:843-877, 1821-1878, 2280-2290).

`gest_potenze[i]`: `cod`, `lett_pot`, `lett_val_min`, `lett_val_max`,
`lett_val_pot_in_uso`, `comando_auto`, `auto`, `pot_ind`, `power_line`,
`icona`, `remote`, `scritt_pot`, `twenty4heating_flag`
(services.js:529-646, 838-918, 1893-1930).

`avanzate[i]`: `cod`, `lettura`, `scrittura`, `remoto`, `lett_val_min`,
`lett_val_max`, `avanzate_cod` (services.js:1953-1990).

`comandi_menu[i]`: `comando`, `livello`, `livello_inf`, `cenums`, `visible`,
`remoto` (services.js:2126; upstream 4heatlite confirms `visible` gating of
remote zone registers 03120058/03120059).

`lingue_stati[i]`: `val` (numeric state) + `descrizione_<lang>`;
`codici_errori[i]`: `cod` + labels; `lingue_potenze[i]`: `potenza_cod`,
`val`; `abilitazioni_menu[i]`: `men`, `value`, `valuerem`.

`comandi_on_off`: `accensione`, `spegnimento`, `sblocco` (empty string = not
supported, app blocks the action with a popup, controllers.js:58-65).

`comandi_term_princ`: `comando`, `lett_temperatura`, `lett_termostato`,
`scritt_termostato`, `lett_val_min`, `lett_val_max`.

## Semantics that are inferred, not confirmed (I)

- `comandi_log` order defines positional indices in batch reads
  (`trovaindicecomando` counts only `flag_server == true` entries,
  services.js:1040-1053); `comandi_log[0]`/`[1]` are treated as state/error
  codes by `aggiungi_server` (services.js:2194-2197).
- Empty-string codes mean "capability absent".
- Scaling is NOT in the filemap; it comes from reply records (`pos_punto`).

## Safety-sensitive classification

- Ordinary monitoring: flagged `comandi_log` entries (temps, powers, counters).
- Ordinary user controls: `comandi_on_off.accensione/spegnimento`,
  thermostat setpoints (`scritt_term`/`scritt_termostato`), power levels
  (`scritt_pot`), schedules (`CCS`).
- Safety-sensitive / service: `comandi_on_off.sblocco` (alarm unblock),
  `avanzate[*].scrittura` (service parameters), anything `flag_server ==
  false` reached via `SEL` local menu, `FWE`/`OTA`/`RST`/`CFG`/`COR`/`ORA`
  (not filemap-driven).
- The schema alone does not mark these; classification must be by field path
  in the library (see library-architecture.md allowlist).

## Cross-generation caveat

Every structure above is accessed unconditionally by the app; the app itself
guards missing fields with `angular.isDefined` in many places (e.g.
controllers.js:968, 868), which is evidence that older filemaps lack
`visible_widget`, `twenty4heating_flag`, `potenza_cod`. A single schema must
therefore treat all nested fields as optional.
