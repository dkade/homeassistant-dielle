# Dielle / 4Heat local command reference

Static reconstruction from Dielle APP 0.9.1. No live validation has occurred.
Confidence: HIGH = confirmed by app code AND an independent upstream
implementation; MEDIUM = confirmed by app code only; LOW = partially traced.
Requests are JSON-array text on TCP:80 (or UDP:6666 broadcast where marked).
All request bodies shown are already present in the app source; the two
write-code examples for SEC are from upstream open-source projects, not from
an execution attempt.

Legend: RO = read-only, W = state-changing, S = service/diagnostic,
P = network provisioning.

## Request commands

| Verb | Arity / params | Example frame | Class | Purpose | Confidence | Source |
|------|----------------|---------------|-------|---------|------------|--------|
| `SEC` | 3: mode("1" exec / "3" read), code(s) | `["SEC","3","<stato>","<errore>","<temp>"]` | RO (mode 3) | syevo batch read: state, error, temperature | HIGH | controllers.js:6068; zaubererty const.py |
| `SEC` | 3 | `["SEC","1","<on/off/unblock-code>"]` | W | syevo execute action (ON/OFF/unblock); codes come from filemap `comandi_on_off` | HIGH (code strings from upstream; exact values are model-specific) | controllers.js:93/145/196; zaubererty const.py |
| `2WC` | 3: op, register | `["2WC","1","0310"]` | RO | 2ways read of a register (main values block, temp, power, exhaust) | HIGH | controllers.js:6072; 4heatlite const.py |
| `2WC` | 3 | `["2WC","1","<write-suffix>"]` | W | 2ways write (thermostat setpoint etc., model registers) | MEDIUM | controllers.js:866-876; 4heatlite api.py |
| `CF4` | 2 | `["CF4","0"]` | RO, UDP broadcast | "who is there" discovery; reply carries id + IP | HIGH | controllers.js:5899, 6216 |
| `CF4` | 3 | `["CF4","1","<device-id>"]` | P, UDP | discovery/provisioning handshake with device id | MEDIUM | controllers.js:18646 |
| `CF4` | 4 | `["CF4","2","<ip>","<id>"]` | P | assign IP/config to device | MEDIUM | controllers.js:18661 |
| `CF6` | n+4 | `["CF6","<n+7>","<ver>","<n>","<code>"…,"4",<on>,<off>,<unblock>,<t24>]` | RO | push read-code list to controller; reply carries values | MEDIUM | controllers.js:943/948 |
| `CCG` | 2 | `["CCG","0"]` | RO | read weekly schedule | MEDIUM | controllers.js:10841 |
| `CCS` | ≥3 | `["CCS","<counter>","<period>",<slots…>]` | W | write weekly schedule | MEDIUM | controllers.js:8858 |
| `SEL` | 2 | `["SEL","0"]` | RO | read local menu structure | MEDIUM | controllers.js:23760; zaubererty uses it as data query |
| `COR` | 5 | `["COR","3","<n>","<lat>","<lon>"]` | W | write geolocation | MEDIUM | controllers.js:7413 |
| `ORA` | 2 | `["ORA","0"]` | W | time synchronisation | MEDIUM | controllers.js:7967 |
| `CFG` | 3 | `["CFG","1","<code>"]` | P | network config during provisioning (target 192.168.1.1) | LOW | controllers.js:7943 |
| `FWE` | 2/3 | `["FWE","0"]`, `["FWE","1","STATO"]` | S/W | firmware update start / progress poll; reply START/OK/KO/PROGRESS/NOT_STARTED | MEDIUM (existence) | controllers.js:1874, 1927 |
| `RST` | 2 | `["RST","0"]` | S/W | controller reset after update/error path | MEDIUM (existence) | controllers.js:1936 |

## Response verbs (controller → app)

| Verb | Meaning | Source |
|------|---------|--------|
| `SEC` | syevo reply, positional values | controllers.js:309, 6247 |
| `2WC` | 2ways reply, hex typed records | controllers.js:6227 |
| `CF4` | discovery/provisioning reply (fields: [2]=id, [4]=ip) | controllers.js:296, 6216 |
| `CF6` | batch value reply | controllers.js:956 |
| `CCG`/`CCS` | schedule reply | controllers.js:11610/11618 |
| `SEL` | menu reply | controllers.js:15183, 23014 |
| `COR` | geo reply | controllers.js:8014, 20843 |
| `ERR` | error / stove unpowered ("nonalimentata") | controllers.js:317, 6268 |
| `REF` | transport-level failure echo (connection refused / timeout) | services.js:58, 2460 |
| `TOU` | UDP listen timeout marker | controllers.js:385, 2325 |
| `OK`/`KO` | FWE progress outcomes | controllers.js:1934/1952 |

## Read-only vs state-changing classification (for Phase 003)

Whitelisted as candidates for the integration's polling loop: `SEC` mode 3,
`2WC` register reads, `CF4` "0" discovery, `CF6` batch read, `SEL` "0",
`CCG` "0".

Excluded from any implementation until explicitly requested: `SEC` mode 1
(includes unblock = alarm reset), `RST`, `FWE`, `OTA`, `CFG`, `COR`, `ORA`,
`CCS`. `CCS` is an ordinary user feature (schedule write) but is out of scope
for the first integration milestone.

## Hazardous operations note

`SEC` unblock code (filemap `comandi_on_off.sblocco`, upstream `J30255`)
clears stove alarms; `FWE`/`OTA` rewrite firmware; `CFG` reconfigures the
controller network. These are recorded for completeness. They must never be
issued by an automated system without explicit user action in Home Assistant.

## Uncertainties

- Whether `SEC`/`2WC` accept more than one concurrent TCP session (upstream
  4heatlite locks its client to one exchange at a time — treat as one-at-a-time).
- Exact parameter counts of `CF6` replies for models other than those upstream
  projects cover.
- `CFG` full grammar.
- Any authentication/pairing on the LAN itself: none observed — the controller
  accepts commands from any LAN client that knows its IP (I; consistent with
  all three upstream projects; the PIN is only used against the cloud).
