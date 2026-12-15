# Progress ledger

Master implementation directive tracker. States: Pending / In progress /
Complete / Complete with limitations / Blocked.

| Milestone | Status | Deliverables | Evidence / notes |
|-----------|--------|--------------|------------------|
| A — Repository & research consolidation | Complete | ROADMAP.md, this ledger | checksums re-verified each phase; git exclusions verified |
| B — Real device config & filemap | Complete | research/filemaps/ (gitignored) | real filemap pulled via rooted emulator; 2ways confirmed; on/off codes known |
| C — Protocol specification | Complete with limitations | research/docs/protocol.md §0 classification | classification table added |
| D — Python library (pydielle) | Complete with limitations | src/pydielle/ | stdlib-only asyncio; both adapters; awaits live validation |
| E — Simulator & tests | Complete | tests/, tools/simulator | 75 tests pass, ~94% lib coverage, ruff+mypy clean |
| F — HA integration | Complete with limitations | custom_components/dielle/ | selectable cloud/local/auto modes; validated power switch; sensors; HA 2026.10.4 test env |
| G — Live validation | Complete with limitations | tools/validate_readonly.py + cloud API | ON command validated via cloud; LAN port 80 still closed (power cycle pending); full burn-cycle validation pending |
| H — Reliability & security review | Complete with limitations | see below | write-path grep clean; asserts removed; 0.0.0.0 bind justified |
| I — Packaging & docs | Complete with limitations | pyproject.toml, hacs.json, README.md, LICENSE, CI | not published anywhere |

## Researcher request (consolidated, single ask)

Known: appliance id <device-id> (Zefiro 70). The official help center
confirms the Info screen shows the control-board product code and Module
firmware version — exactly the identifiers needed for the filemap.

Still needed, from the D-Connect app (no state change; do NOT send the PIN
or account data):

1. Device Info screen (Settings → Info): the product code of the control
   board (codice_prod) and the Module firmware version (versione_prod).
2. The stove's LAN IP address (UniFi client list or app Wi-Fi info screen).
3. Authorisation decision: yes/no to one unauthenticated
   `GET /api/DeviceTypes/LastVersion?id=<family>|<codice_prod>|<versione_prod>`
   (same request the app performs on every device page visit).
4. Authorisation decision: yes/no to the Phase 003B read-only validation
   sequence (four requests, documented in research/docs/live-validation-plan.md).

## Test results log

(appended as milestones complete)

## Test results log (2026-12-15, final)

### Dynamic analysis session (13:06-13:11)

- Session started: tunnel + proxy + logcat + mitmproxy with addon verified.
- RESULT: interception impossible — D-Connect rejects user CA
  (CERT_AUTHORITY_INVALID, net_error -202, device-verified).
- No filemap obtainable via traffic. Route forward: read product code +
  firmware from the app Info screen (researcher), then unauthenticated
  LastVersion fetch; OR direct read-only LAN probe (needs stove IP +
  researcher authorisation).
- Cleanup: proxy/tunnel/logcat restore pending researcher run of the block
  in dynamic-analysis-runbook.md §3.

### Live validation (2026-12-15, device-verified, read-only)

Target: Dielle Zefiro 70 at the researcher's LAN (authorisation granted).

- **Protocol family RESOLVED: 2ways.** `2WC` register reads answer with
  values; `SEC`/`SEL` answer `["ERR","1","5"]` (command not supported).
- `0310` main block (19 bytes): stato=OFF(0), errore=none(0),
  temp_princ=16 (whole-degree °C), temp_sec=0; bytes 8-9 increment
  ~1/min (0x1335→0x1336; likely operating-minutes counter — UNCONFIRMED
  label).
- `0312ffff` exhaust register: value=18 °C (stove off, cooling);
  record layout matches upstream `_decode_register` (<addr,3B><value,2B>
  <min,2B><max,2B>) and the app's `testout` decoder (both yield valore=18).
- `030c81` module info: state_info_81 with liv_pot='0' (ASCII power level),
  stato_crono=1, termostato=21 (panel setpoint), ind_RS485=16, pos_punto=0.
- ABSENT registers (empty value field, NOT an error): 12005a (target),
  0e016c (power), 0e02a2 (thermostat-in-use), 0e023f (heating), 0e038c
  (fan), 0e0171 (steps). The Zefiro 70 has no 0e-group registers at all —
  the generic 4Heat register map does NOT fully apply to this model.
- Protocol quirk (device-verified): the empty-value frame `["2WC","1",]` is
  NOT valid JSON (trailing comma); parsing must be lenient (the official
  app's replace/split approach).
- No authentication on any exchange; responses are immediate (<1 s).

Library updated: lenient frame parser, empty-field skipping, ERR raising,
testout record decode, live fixtures in tests/test_live_validated.py
(83 tests passing).

### Test suite (final, same date)

- pytest: 75 passed (transport, codecs/protocol, filemap/capabilities,
  client+simulator, discovery, HA integration) — all loopback simulator.
- Coverage: pydielle ~93% (transport 96%, adapters 96%, loader 89%,
  device 85%, models 100%).
- ruff: clean (src, tests, tools, custom_components).
- mypy: clean (11 source files).
- APK checksums: 4/4 OK. Git tree: no proprietary/sensitive files.

## Milestone H review notes

- Resource cleanup: connections closed in finally; close() swallows secondary errors.
- No unbounded retries (bounded tuple with backoff); poll marks failure after retries.
- Malformed input: filemap validation collects problems; replies raise MalformedResponseError.
- No write builders exist in production code (grep-verified); WriteNotSupportedError guard.
- assert statements replaced with runtime checks (safe under python -O).
- 0.0.0.0 UDP bind is protocol-required (broadcast replies) and documented.
- Vendored library copy is generated (tools/sync_library.py) and gitignored.


### Cloud-API session (17:45-18:00)

- Password grant via the emulator-stored credentials (authorised by the
  researcher): token + refresh token; 14-day validity.
- POST /api/devices/command ['2WC','1','05040000'] -> 200 -> stove ignited
  (stato 0->2, liv_pot '1', setpoint 20). RealTime telemetry endpoint
  returns the same hex records as the LAN protocol.
- Stove turned off by the researcher; full burn-cycle validation deferred.
- Hygiene: no credentials/tokens in tracked files; APK checksums OK.
