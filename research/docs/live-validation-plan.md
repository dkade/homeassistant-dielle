# Phase 003B — live validation plan (NOT executed)

Prepared 2026-12-15; updated after Phase 003A filemap analysis.
Phase 003B may only start after the researcher provides and confirms every
item in §1. Nothing in this plan may run before that.

## 1. Required researcher input (explicit confirmation each)

1. Exact stove model (Dielle name/number).
2. Wi-Fi controller model if visible (4Heat / 4Heat Lite / syevo / other).
3. Firmware version, if available (official app device info page).
4. Device IP address on the LAN.
5. Filemap availability: confirmed obtainable (Option 1 of
   filemap-acquisition.md: `DeviceTypes/LastVersion` with `codice_prod` and
   `versione_prod`, unauthenticated, needs explicit authorisation) or NOT
   obtainable.
6. Written permission for read-only validation.

## 1b. If NO filemap can be acquired (alternative plan)

The validation sequence in §3 works without a filemap: the first three
requests use only the device IP and codes that the app itself uses before
any filemap knowledge (`CF4` broadcast; `SEC`/`2WC` main queries). Expected
outcome is the protocol-family determination and raw values; parameter
NAMING beyond the standard set would remain unknown and the integration
would run in a generic mode (state, error, main temperatures only),
documented as such rather than guessed.

## 2. Evidence-collection options (choose per feasibility)

- Preferred (no device traffic): export the model filemap from the official
  app's storage on the researcher's own phone (`config-<id>.map`,
  `config-srv.map`) via the phone. No root: use Android backup or the app's
  own debug log. The phone offer is only needed for this step.
- Alternative (passive): span/mirror the stove's switch port and capture
  while the official app is used; no active probing.

## 3. Minimal read-only request set (in order, one at a time)

| # | Request | Transport | Expected response (per spec) | Abort if |
|---|---------|-----------|------------------------------|----------|
| 1 | UDP `["CF4","0"]` broadcast | UDP 6666→5555 | `["CF4",…,<id>,…,<ip>]` within 2 s | no reply (wrong VLAN/broadcast blocked) |
| 2 | `["SEC","3","I30001000000000000","I30002000000000000","I30017000000000000"]` | TCP:80 | `["SEC",…,state,error,temp]` | `REF`/`ERR` repeated twice |
| 3 | `["2WC","1","0310"]` | TCP:80 | `["2WC",…,<main_values hex>]` | as above |
| 4 | `["SEL","0"]` | TCP:80 | menu tree | as above |

Steps 2 and 3 discriminate the protocol family actually used by the Dielle
model. Stop after the first family answers.

## 4. Conservative parameters

- Timeouts: connect 3 s, response 5 s (≥ app's 4.5 s).
- Spacing: ≥ 2 s between requests; ≤ 1 request in flight.
- Retries: max 2 per step, then stop.
- Total: the whole sequence is ≤ 10 packets; none change device state.

## 5. Immediate abort conditions

- Any reply indicating a state change was interpreted as a command
  (e.g. unexpected `SEC` action echo).
- Any alarm/error code appearing on the stove panel during testing.
- Any reply frame not matching the documented grammar.
- Researcher revocation of permission.

## 6. Explicit prohibitions during Phase 003

No `SEC` mode 1, no `RST`, `FWE`, `OTA`, `CFG`, `COR`, `ORA`, `CCS`, no
port scanning, no requests to vendor cloud APIs, no traffic to anything else
on the LAN.
