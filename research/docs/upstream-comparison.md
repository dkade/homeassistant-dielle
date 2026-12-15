# Upstream comparison — existing 4Heat integrations

Inspection date: 2026-12-15. Repos cloned read-only into `research/upstream/`
(gitignored; nothing copied into this project). No upstream code is used in
this repository.

| Repo | Commit | License | Protocol | Status signals |
|------|--------|---------|----------|----------------|
| github.com/zaubererty/homeassistant-4heat | fe2c6595ab99e02495f90b39e3871ffd225142de | MIT | syevo family (SEC) over TCP:80 | actively restructured (coordinator.py, config_flow) |
| github.com/pafernanr/homeassistant-4heatlite | 2c13d888eb96883d3896d8b2f5d3d177a7c980d8 | GPL | 2ways (2WC) over TCP:80 | extensive: proxy modes, schedules, hydro/air models, docs |
| github.com/leoshusar/4heat-esphome | 30fb87a6c31411554482f7e8552a14e0579a7c5c | MIT | UART (9600 8N1) to controller, same J/I/B datapoints | ESPHome custom component |

## Transport and protocol fit vs the Dielle app

- zaubererty: matches the Dielle `syevo` path exactly — data query
  `["SEL","0"]`, error query `["SEC","3","I30001000000000000",
  "I30002000000000000","I30017000000000000"]`, on/off/unblock
  `["SEC","1","J30253/J30254/J30255…"]`, legacy short codes `["SEC","1","0"/"1"]`
  (const.py). One-socket-per-request, buffer 1024, timeout 10 s, 5 retries
  with 2 s delay (coordinator.py). The Dielle app corroborates the same code
  family (controllers.js:246 commented `J30255000000000001`).
- pafernanr: matches the Dielle `2ways` path — `["2WC","1","0310"]` sensor
  block, `0312ffff` exhaust, `12005a` target, power `0e016c`; documents
  0.1 °C vs 1 °C scaling detection, `["ERR","1","4"]` busy replies, and a
  module that "serves one TCP exchange at a time" (api.py, const.py).
  Also documents the same cloud base URL and the module's User-Agent —
  strong evidence it targets the same vendor platform as the Dielle app
  (wifi4heat.azurewebsites.net appears in both).
- leoshusar: UART-level, not Wi-Fi; same datapoint naming (J30001 state,
  J30002 error, J30005 exhaust, J30017 boiler, B-series writes). Useful as a
  datapoint dictionary, not as a network implementation.

## Dielle-specific compatibility reports

- leoshusar/4heat-esphome issue 6 ("Error at ESP32-C3 install") is an
  ESP32-C3/C++17 build problem, closed 2025-05-25 — not a Dielle protocol
  incompatibility. A Dielle stove owner (tuisblad) reports the zaubererty
  integration works but with "slow response and the time-outs".
- No evidence was found that any upstream project handles the Dielle app's
  filemap mechanism or the CF4 UDP discovery.

## Known upstream limitations relevant to us

- zaubererty: fixed per-model command strings compiled into const.py; no
  filemap concept; reports of timeouts from a Dielle user.
- pafernanr: feature-rich but GPL and Lite-oriented (2ways only); no syevo
  support; no discovery.
- Neither implements UDP discovery (`CF4`), IP-change handling (`CF4` flag 2),
  or the per-model filemap that decides syevo vs 2ways.

## Recommendation

C. Develop an independent Dielle-specific integration, structured in two
layers, and contribute protocol findings upstream rather than forking:

- Rationale A (contribute): zaubererty's integration is MIT, architecturally
  close to what Dielle needs, and already covers the syevo family. The
  missing pieces (CF4 discovery, filemap-driven codes, IP-change handling)
  could be contributed there for syevo-model users.
- Rationale B (fork): rejected — forking MIT code creates maintenance drift
  and the filemap architecture is a structural change, not a patch.
- Rationale C (independent, recommended): Dielle support requires the
  filemap-driven dual-protocol model (syevo AND 2ways selected per model),
  which no upstream project has; an independent clean-room implementation
  (this project, based on the Dielle app's own logic) avoids GPL entanglement
  from pafernanr's code and MIT attribution complexity, and can be upstreamed
  to zaubererty later if the user prefers.

Licensing constraint honoured: this repository contains no upstream code;
upstream repositories are inspection-only references.
