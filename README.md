# Dielle pellet stoves for Home Assistant (D-Connect reverse engineering)

Home Assistant integration for **Dielle pellet stoves** controlled by the
official **D-Connect** app, plus `pydielle`, an independent async Python
client library for the same protocol.

The protocol was **reverse engineered from the official D-Connect Android
app** (package `com.ionicframework.dielle389999`, Dielle APP 0.9.1): static
analysis of the app's web payload, dynamic analysis in an emulator, and
live validation against a **Dielle Zefiro 70**. The stove talks JSON-array
commands over TCP port 80 ("2ways" protocol family) and the vendored cloud
API (`wifi4heat.azurewebsites.net`) the app uses.

## Status

- **Hardware-validated** on **Dielle Zefiro 70** (2ways family, board
  SYEVO000059): state machine (off / check-up / ignition / run /
  extinguishing), room and exhaust temperatures, power levels, setpoint,
  on/off control, setpoint write, combustion-power write.
- Other Dielle / 4Heat-family models are **expected to work but
  unconfirmed**. The protocol and register map are per model (the vendor
  "filemap"); a model profile is needed for the full sensor set.
- Every protocol statement is classified (static / upstream-corroborated /
  simulated / physically validated) in
  [research/docs/protocol.md](research/docs/protocol.md).

## Features

- **Sensors** from the model filemap: room temperature, exhaust temperature
  (Temperatura Fumi), remote room temperatures, airflow %, combustion and
  heating power indicators, ducted powers, cleaning/service counters,
  thermostat setpoint, plus operating state, condition and alarm state.
- **Controls** (ordinary user controls only):
  - power switch (on/off),
  - target room temperature (number, 10–40 °C),
  - combustion power and heating power (select: 1–5, Auto).
- **Connection modes**, chosen in the config flow:
  - `cloud` — the Dielle account (email/password) and device id, through
    the vendor API. Works even when the module's local server is closed.
  - `local` — direct TCP to the controller on the LAN (IP address).
  - `auto` — local first, cloud fallback.
- Diagnostics with identifiers redacted; UI setup and options flow
  (IP / mode change, polling interval); no YAML required.
- Not exposed, by design: alarm resets/unblock, service parameters,
  combustion tuning, network provisioning, firmware operations, arbitrary
  register writes.

## Installation (Home Assistant Marketplace)

Home Assistant 2026.11 and newer installs custom integrations through the
**Marketplace** (replacing HACS).

[![Open your Home Assistant instance and open the Marketplace custom repositories page.](https://my.home-assistant.io/badges/marketplace_repositories.svg)](https://my.home-assistant.io/redirect/marketplace_repositories/)

1. Open **Marketplace** (Settings → Devices & services → Marketplace) and
   add the custom repository
   `https://github.com/dkade/homeassistant-dielle` — or press the
   **My link** button above, which opens the custom-repositories page of
   your instance and lets you add the URL from a link.
2. Find **Dielle** in the Marketplace search and install it.
3. Settings → Devices & services → **Add integration** → Dielle.
4. Fill in the form:
   - **Connection mode**: `auto`, `cloud` or `local`.
   - Device id (the appliance id D-Connect uses for the stove).
   - For `cloud`/`auto`: the D-Connect account email and password.
   - For `local`/`auto`: the controller IP address.
   - Optional: a model filemap JSON (see below).
   - Tick **Test the connection now** to validate before saving.

The integration creates one device per stove with all entities on it.
Use the options flow (Configure) to change the IP, mode or poll interval.

## Model filemap

The filemap is the per-model parameter registry the official app downloads
from the vendor (protocol family, registers, labels, units). The integration
ships the **Zefiro 70 profile**; for other models paste your model's filemap
JSON in the config form (see
[research/docs/filemap-lifecycle.md](research/docs/filemap-lifecycle.md)
and [research/docs/filemap-acquisition.md](research/docs/filemap-acquisition.md)).
Never commit a filemap from your device to a public fork.

## Repository layout

- `src/pydielle/` — the standalone async library (standard library only).
- `custom_components/dielle/` — the Home Assistant integration (`pydielle`
  is vendored into it by `tools/sync_library.py`).
- `tests/` — pytest suite: transport, codecs, filemap validation,
  capabilities, integration behaviour (loopback simulator; includes
  sanitised physical-device fixtures).
- `tools/simulator.py` — simulated controller (loopback only).
- `tools/validate_readonly.py` — live validation utility (explicit
  `--i-authorise-live` flag required).
- `research/` — protocol research documentation and evidence
  (upstream repos, captures and real filemaps are gitignored).

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest -q --cov=src/pydielle
.venv/bin/ruff check src tests tools custom_components
.venv/bin/mypy src/pydielle --ignore-missing-imports
python3 tools/sync_library.py   # after changing src/pydielle
python3 -m tools.simulator --host 127.0.0.1 --port 8080   # fake controller
```

Simulated validation and physical-device validation are strictly separate:
the test suite only talks to the loopback simulator. See
[research/docs/live-validation-plan.md](research/docs/live-validation-plan.md)
for the read-only live validation procedure.

## Security notes

- The local protocol has no authentication (observation confirmed by live
  probing and the upstream implementations): any host that can reach the
  controller on the LAN can command it. Place the stove on a trusted VLAN.
- The integration never performs writes except the explicit user controls
  listed above.
- All research artefacts (APKs, extracted app code, captures, real filemaps,
  upstream clones, credentials) are gitignored; this repository contains
  none of them.

## Licence

MIT — see LICENSE. Upstream projects were inspected for protocol facts only;
no code was copied (licensing analysis in
[research/docs/upstream-comparison.md](research/docs/upstream-comparison.md)).

## Trademark notice

"Dielle", the Dielle logo and the "fuoco tecnologico" wordmark are trademarks
of Dielle S.p.A. "D-Connect" is the name of the manufacturer's app.
This project is an independent, community-made Home Assistant integration
obtained by reverse engineering the official D-Connect app and is not
affiliated with, endorsed by or sponsored by Dielle S.p.A. The logo is used
solely to identify the supported product line.
