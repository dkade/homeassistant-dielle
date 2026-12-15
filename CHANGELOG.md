# Changelog

## 2026-12-15 — Cloud-primary mode + power switch; both remotes live
- pydielle.cloud: vendor API client (password grant, command, realTime) —
  validated live against the running stove.
- HA config flow: connection_mode = cloud | local | auto (auto: LAN first,
  cloud fallback); cloud needs device id + Dielle account.
- switch.power entity: on/off via the manufacturer-validated frames
  (05040000/05050000) over the selected path; no other writes exposed.
- Published to Codeberg (canonical) + GitHub (HACS mirror):
  codeberg.org/dkade/homeassistant-dielle.
- 83 tests passing; ruff/mypy clean.

## 2026-12-15 — Real filemap + cloud control validated (Zefiro 70)
- D-Connect ran in the rooted docker-android emulator with the mitmproxy CA
  installed as a SYSTEM certificate; the app's private storage became
  readable.
- Acquired the REAL Zefiro 70 filemap (config-<device-id>.map, 248 KB, kept in
  gitignored research/filemaps/): comunicazione 2ways, board SYEVO0000559,
  18 parameter registers with vendor codes/units, on/off write frames
  05040000 / 05050000.
- Explained the earlier empty register probes: the filemap codes include the
  group prefix (030E016C, not 0e016c).
- Authenticated to the vendor API with the researcher's own credentials
  (from the emulator storage, never displayed): password grant OK,
  POST /api/devices/command with the ON frame -> stove ignited (stato 0->2,
  power level 1, setpoint 20) — on/off control VALIDATED.
- GET /api/devices/realTime returns the same hex records as LAN — validated
  telemetry path.
- find out: D-Connect's native HTTP bypasses the Android proxy; the phone
  cannot be intercepted (rejects user CAs); the emulator+root route was the
  working capture path.

## 2026-12-15 — Live validation against the Zefiro 70 (read-only)

**Protocol family resolved: 2ways.** First physical-device communication of
the project (owner-authorised, read-only):

- `0310` main block: state OFF, error none, room temp 16 °C (whole-degree
  scaling), secondary temp 0; bytes 8-9 = incrementing counter (~1/min,
  likely operating minutes, label unconfirmed).
- `0312ffff` exhaust: 18 °C (cooling residual).
- `030c81` module info: setpoint 21 °C, power level '0', chrono on,
  RS485 address 16.
- Six 0e/12 config registers absent (empty value field = unsupported
  register, not an error) — the Zefiro 70 has NO 0e-group registers.
- Device emits non-JSON frames (`["2WC","1",]`) — lenient parsing added.
- pydielle updated + live-validated fixtures; 83 tests passing;
  ruff/mypy clean.

## 2026-12-15 — Master implementation (Milestones A-I)
- Implemented `src/pydielle`: async transport (grammar-based framing,
  fragmentation-safe, bounded timeouts), syevo + 2ways protocol adapters
  (codecs transcribed from app source), validating filemap loader with
  unknown-field tolerance, capability allowlist (read-only monitoring only),
  high-level DielleClient, UDP CF4 discovery.
- Implemented the loopback simulator (tools/simulator.py) with fault
  scenarios (fragmentation, delay, close-before-reply, garbage, oversized,
  silent) and the read-only live-validation utility
  (tools/validate_readonly.py, refuses to run without --i-authorise-live).
- Implemented the HA integration custom_components/dielle: config flow with
  opt-in connection validation, options flow (IP change, interval),
  coordinator (single poller per device), sensor + binary_sensor entities
  from an allowlist, diagnostics with redaction, vendored library, strings
  and translations.
- Test suite: 75 tests passing against the simulator only; pydielle ~94%
  coverage; ruff and mypy clean; HA 2026.10.4 test environment.
- Packaging: pyproject.toml (name pydielle, zero runtime deps), hacs.json,
  LICENSE (MIT), README, GitHub Actions CI.
- Added PROGRESS.md ledger (milestone states, researcher request,
  review notes).

## 2026-12-15 — Phase 003A
- Corrected Phase 002 docs: TCP byte-stream semantics, callback vs framing,
  offline operation as hypothesis, LAN-auth absence as static observation,
  ESPHome issue 6 not Dielle-related.
- Traced the full filemap lifecycle: pairing download (`FileMap?pin=&id=`,
  Bearer) vs unauthenticated update (`DeviceTypes/LastVersion`, no Bearer —
  controllers.js:850); storage in private internal app storage
  (`cordova.file.dataDirectory`); file naming (`config-<id>.map`,
  `config-srv.map`, `config-men<id>.map`, `config-dev.map`); deletion on
  logout/device removal.
- Reconstructed the filemap schema: 25 top-level fields, 12 nested
  structures, confidence-tagged (filemap-schema.md/.json).
- Inventoried existing filemap sources: none bundled in APK or upstream;
  GPL parser inspected but not reused.
- Acquisition analysis: private storage + allowBackup=false + no user-CA
  trust ⇒ in-app paths blocked; recommended one authorised unauthenticated
  LastVersion GET; prepared command.
- Designed the filemap-driven library architecture with a static read-only
  allowlist for entity generation; no code written.
- Transport requirements added to protocol.md (grammar-based framing,
  bounded timeouts, no auto-retry of writes).
- live-validation-plan.md updated for Phase 003B incl. filemap-less
  fallback.

## 2026-12-15 — Phase 002
- Git repository initialised; `.gitignore` extended (upstream/, secrets).
- Reconstructed the LAN stack: `inviaTcp`-4 senders, UDP CF4 discovery
  (6666→5555), CF4-based IP tracking, cloud fallback logic.
- Identified the dual-protocol model: `syevo` (SEC/CF6) vs `2ways`
  (2WC/CCS/CCG), selected by the cloud filemap `comunicazione` field.
- Transcribed both value codecs (services.js:413 fixed-format;
  services.js:2305 hex typed records) and the state/error enumerations.
- Documented pairing/cloud dependency: one authorised filemap capture per
  model enables permanent offline operation.
- Cloned and compared three upstream projects (MIT/GPL); recommendation:
  independent clean-room integration (see research/docs/upstream-comparison.md).
- New docs: findings.md, command-reference.md, parameter-map.md/.json,
  device-identity.md, upstream-comparison.md, protocol.md,
  live-validation-plan.md, phases/002 report.

## 2026-12-15 — Phase 001
- Wrote `AGENTS.md`, `ROADMAP.md`, `phases/001-environment-and-initial-analysis.md`.
- Populated `research/docs/initial-analysis.txt` (was a stub).
- Wrote `research/src/axml_parser.py`: stdlib-only binary Android XML decoder
  (UTF-16LE and UTF-8 string pools, full element/attribute tree with typed
  values). Verified against `AndroidManifest.xml` and `res/xml/config.xml`.
- Added decoded evidence: `research/docs/AndroidManifest.decoded.xml`,
  `research/docs/config.decoded.xml`.
