# Dielle Home Assistant integration and pydielle

Local-network monitoring for Dielle pellet stoves and compatible 4Heat
controllers (reference hardware: **Dielle Zefiro 70**), with an independent
async Python client library.

**Status: implementation-complete, NOT hardware-validated.** All protocol
knowledge comes from static analysis of the official Dielle APP 0.9.1 plus
cross-checking against open-source upstream implementations. Every protocol
claim is classified in
[research/docs/protocol.md](research/docs/protocol.md).

## What it does

- Reads operating state, alarm/error state and main temperatures over the
  local network (TCP port 80, no cloud, no account).
- With an optional user-provided model filemap: automatically creates
  sensor entities for allowlisted monitoring parameters.
- Refuses, by design, to expose: alarm resets/unblock, service parameters,
  combustion tuning, network provisioning, firmware operations or arbitrary
  register writes.

## Repository layout

- `src/pydielle/` — the standalone async library (standard library only).
- `custom_components/dielle/` — the Home Assistant integration (HACS
  custom repository; `pydielle` is vendored into it by `tools/sync_library.py`).
- `tests/` — pytest suite: transport, codecs, filemap validation, capabilities,
  integration behaviour (against a loopback simulator).
- `tools/simulator.py` — simulated controller (loopback only).
- `tools/validate_readonly.py` — live validation utility; refuses to run
  against a real device without an explicit `--i-authorise-live` flag.
- `research/` — protocol evidence: docs, decoded manifest, upstream inspection
  (upstream repos and captures are gitignored).

## Installation (Home Assistant)

1. HACS → custom repository → this repository → "Dielle".
2. Restart Home Assistant.
3. Settings → Devices → Add integration → Dielle.
4. Enter the controller's IP address. Optionally paste a model filemap JSON
   (see below) and tick "test the connection now".
5. Use the options flow to update the IP if the controller changes address.

No cloud account is required or contacted by the integration.

## Filemap

The filemap is the per-model parameter registry used by the official app.
See [research/docs/filemap-lifecycle.md](research/docs/filemap-lifecycle.md)
and [research/docs/filemap-acquisition.md](research/docs/filemap-acquisition.md)
for how to legitimately obtain one for your model. Without a filemap the
integration runs in a generic mode (state, condition, alarm, main
temperatures). Never commit filemaps from your device to a public fork.

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest -q --cov=src/pydielle
.venv/bin/ruff check src tests tools
.venv/bin/mypy src/pydielle --ignore-missing-imports
python3 tools/sync_library.py   # after changing src/pydielle
python3 -m tools.simulator --host 127.0.0.1 --port 8080   # fake controller
```

Simulated vs real validation are strictly separate: the test suite only ever
talks to the loopback simulator. Read-only live validation steps are in
[research/docs/live-validation-plan.md](research/docs/live-validation-plan.md).

## Security notes

- The protocol has no LAN authentication (static observation, pending live
  validation): any host that can reach the controller can command it. Place
  the stove on a trusted VLAN. The integration is read-only regardless.
- All research artefacts (APKs, extracted app code, captures, real filemaps,
  upstream clones) are gitignored; this repository contains none of them.

## Licence

MIT — see LICENSE. Upstream projects were inspected for protocol facts only;
no code was copied (licensing analysis in
[research/docs/upstream-comparison.md](research/docs/upstream-comparison.md)).


## Trademark notice

"Dielle", the Dielle logo and the "fuoco tecnologico" wordmark are trademarks
of Dielle S.p.A. This project is an independent, community-made Home
Assistant integration and is not affiliated with, endorsed by or sponsored by
Dielle S.p.A. The logo is used solely to identify the supported product line.
