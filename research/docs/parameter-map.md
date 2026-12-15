# Parameter map — Dielle / 4Heat controllers

Static reconstruction. Two addressing worlds exist:
`syevo` datapoint codes (18-char `I`/`J` strings) and `2ways` registers
(6-8 hex chars). For `2ways`, register names below come from the upstream
4heatlite integration (GPL) and cross-checked semantics; for `syevo`, from
zaubererty's integration (MIT) and leoshusar's ESPHome configs (MIT).
Dielle-specific filemaps may remap these — each mapping must be confirmed
per model before use (the app resolves all codes from the per-model filemap).

## Value record codec (2ways) — VERIFIED in app source

`SERVIZI2W.estraivalori` (services.js:2305-2397) parses each reply field as a
hex string whose first byte selects the record type:

| Type byte | Name | Fields (byte offsets after type) |
|-----------|------|----------------------------------|
| 0x01 | th_all | id(1) parent(1) abilitazione(1) status(1) valore(1) min(1) max(1) read_only(1) temperatura(1) |
| 0x02 | th_temp | id(1) parent(1) temperatura(s16 signed) |
| 0x03 | th_state | id(1) parent(1) stato(1) tipo_err(1) cod_err(1) |
| 0x06 | pw_all | id(1) valore(1) min(1) max(1) read_only(1) |
| 0x08 | crono_enb | id(1) stato(1) modalita(1) |
| 0x0B | stat_syst | id(1) stato(1) var_stato(1) |
| 0x0C | state_info | id(1); if id in {0x00,0x01,0x80}: ASCII string; if 0x81: stato_crono(1) liv_pot(char) lingua(1) num_ricetta(1) ind_RS485(1) termostato(u16 at 24) [pos_punto(1) if len>28] |
| 0x0E | par_value | id(u16) valore(s16) min(s16) max(s16) read_only(1) pos_punto(1) step_incr(u16) IDPAR(u16) |
| 0x10 | main_values | temp_sec(s16) stato(1) errore(1) [pad 4] temp_princ(s16) [pos_punto(1) if len>36] |
| 0x12 | testout | id(u16) valore(s16) min(s16) max(s16) read_only(1) pos_punto(1) step_incr(u16) test_timer(u16) |
| 0x22 | th_all_2 | id(1) parent(1) abilitazione(1) status(1) valore(s16) min(s16) max(s16) temperatura(s16) pos_punto(1) |

Signed conversion: `v > 32767 → v − 65536` (services.js:2292).
Decimal scaling: `pos_punto` 1/2/3 → multiply by 0.1/0.01/0.001
(controllers.js:23041-23043).

## syevo value codec — VERIFIED in app source

`SERVIZI.estraivalore` (services.js:413-478) parses fixed 18-char strings by
the character at position 1: `1` = text value (from col 6), `2` = integer
(from col 13), `3` = signed integer (sign at col 12), `5` = value/100,
`9` = signed raw. (Exact field layout is a legacy fixed-format; only these
extraction rules are verified.)

## State and error enumerations (verified in upstream code; consistent with app logic)

Operating state (2ways `main_values.stato` / syevo `I30001`):
0 off, 1 check_up, 2 ignition, 3 stabilization, 4 retry_ignition, 5 run,
6 modulation, 7 extinguishing, 8 safety, 9 block, 10 recover_ignition,
11 standby, 13 run_m, 30-34 ignition variants
(4heatlite const.py STATE_KEYS; esphome example.yaml).
App classification (controllers.js:6233-6235): (0,0)/(7,0)=off,
errore≠0 & stato∈{0,7,9}=error, else on.

Error codes (same sources): 0 none, 1 safety thermostat HV1, 2 safety pressure
switch HV2, 3 exhaust temp lowering, 4 water over-temp, 5 exhaust over-temp,
6 pellet thermostat open, 7 encoder no signal, 8 encoder fan regulation, 9 low
boiler pressure, 10 high boiler pressure, 11 clock reset, 12/13/14/16/17
ignition errors, 15/18 lack of voltage, 44 door error.

`tatt == -127` means the thermostat is in "Auto" mode (controllers.js:6242).

## Parameter table

Confidence: C = confirmed (app + upstream agree), U = upstream only,
A = app logic only.

| Parameter | syevo code | 2ways register | Unit / scale | Confidence | Notes |
|-----------|-----------|----------------|--------------|------------|-------|
| Operating state | I30001 | main_values.stato (block 0310) | enum above | C | |
| Error status | I30002 | main_values.errore | enum above | C | |
| Room / primary temperature | I30017 (boiler water) / filemap comandi_term_princ.lett_temperatura | main_values.temp_princ / register 12fff7 (room temp) | °C, s16, pos_punto scaling | C for 2ways main_values; syevo code per filemap | |
| Exhaust temperature | I30005 | 0312ffff | °C | U | upstream sensor lists |
| Boiler water temperature | I30017 | 03100017? | °C | U | syevo I30017 confirmed both upstreams |
| Target temperature | write B20180 (boiler) | 12005a | °C, 0.1 °C scaling possible (temp_divisor detection in 4heatlite) | U | |
| Water pressure | I30020 (hydro) | — | mbar | U | hydro models only |
| Combustion fan speed | I30008 | — | rpm | U | |
| Heating fan speed | I30009 | — | — | U | |
| Combustion power | I30011 | 0e016c (power) | P1..Pn / Auto (esphome select) | U | |
| Puffer temperature | I30026 | — | °C | U | |
| Power level select | write B20816 | — | enum 1..n,Auto | U | |
| Boiler target/min/max limits | B20180/B20005/B20006 | — | °C | U | |
| State datapoint raw | J30001 | — | trailing 2 chars ≠ "00" = on | U | esphome parser |
| Water pump state | J30084 | — | — | U | |
| Room thermostat state | J40007 | — | — | U | |
| Model / product code | filemap `codice_prod` | — | string | A | cloud field |
| Firmware version | filemap `versione_prod`, `versione_filemap` | — | string | A | cloud field |
| Controller family | filemap `comunicazione` ('syevo'/'2ways'), `cod` first char 1/2 | — | enum | C | services.js:480 |
| Pellet level | unknown | unknown | unknown | — | no evidence found |
| Operating hours | filemap comandi_log entry (per model) | — | unknown | — | referenced generically, no fixed code |
| Connectivity status | app-side only (`memoria10` 'locale'/'remoto') | — | enum | A | not a device parameter |

Unknown / not found in this APK: pellet level, boiler pressure raw register
(2ways), fan speed registers (2ways), any login or pairing on the LAN.

These tables feed parameter-map.json. Mappings marked U must be confirmed
against a real Dielle filemap before being trusted for a Dielle stove.
