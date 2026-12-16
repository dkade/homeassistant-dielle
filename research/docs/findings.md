# Phase 002 findings — static LAN protocol reconstruction

Date: 2026-12-15. Source: Dielle APP 0.9.1 (`com.ionicframework.dielle389999`),
static analysis only. Conventions: **V** = verified against cited source,
**I** = inference from verified facts, **H** = hypothesis, unconfirmed.

## 1. Protocol families (V)

The app drives two distinct controller protocol generations, selected per device
by the `comunicazione` field of the per-model "filemap":

- `syevo` — commands `SEC`, `CF6`; fixed 18-char value strings decoded by
  `SERVIZI.estraivalore` (services.js:413).
- `2ways` — commands `2WC`, `CCS`, `CCG`; hex typed records decoded by
  `SERVIZI2W.estraivalori` (services.js:2305).

Selection sites: controllers.js:91/143/194 (`syevo` → `["SEC",…]` else
`["2WC","1",…]`), services.js:480 (`traducicodifica`: first char `1` = syevo,
`2` = 2ways), services.js:1775 (`stringa_codifica_in_numero`).

## 2. Transport (V)

- TCP port 80 — a byte stream with no message framing; one short-lived
  connection per request; one request/one response; the socket is closed on
  the FIRST receive callback. That first-callback-is-the-answer behaviour is
  application implementation, not protocol framing (a reply could in principle
  arrive split across TCP segments). Senders: `inviaTcp` (controllers.js:2044,
  connect retry at 3 s, give-up 4.5 s, response timeout `$rootScope.delay`),
  `inviaTcp2` (:2136, 4.5 s), `inviaTcp3` (:2193, 2.5 s, resolves with `info`
  so the caller can correlate via socketId), `inviaTcp4` (:2248, 4 s).
  All create sockets with `{bufferSize: 10000}` and send 500 ms after connect.
- Encoding: plain ASCII bytes; `str2arrayBuffer`/`arrayBuffer2str`
  (services.js:228-244). No framing beyond the JSON text; TCP packet boundaries
  are NOT assumed to align with complete messages by the app either — it takes
  the first `onReceive` as the whole answer (V; this is a real risk for
  fragmented responses).
- Concurrency: global `$rootScope.semaforo` mutex; a blocked command retries
  itself every 1000 ms (controllers.js:285). Polling of multiple stoves is
  serialised through `inviaTcp3` + socketId correlation
  (controllers.js:6100-6140).
- Error signals from transport layer: `["REF","1",<code|timeout>]` (connection
  refused/timeout), `["TOU","1","timeout"]` (UDP listen timeout)
  (COMSERVICE, services.js:2460-2500; controllers.js:2083-2128).

## 3. Discovery and IP handling (V)

- UDP broadcast `["CF4","0"]` to 255.255.255.255:6666; stove answers on UDP
  port 5555 (sender binds 6666). Listening: `cercaUdp`/`cercaUdp2`
  (controllers.js:2302-2360, 6 s / custom delay). CF4 reply frame fields:
  `risposta[2]` = device id, `risposta[4]` = current device IP
  (controllers.js:6216-6224).
- `["CF4","1","<device-id>"]` used during provisioning while the stove has no
  DHCP yet; `["CF4","2","<ip>","<id>"]` assigns configuration
  (controllers.js:18646-18686).
- If the stove does not answer DHCP-based discovery, the app "simulates the
  response using the static IP" (controllers.js:18657, I).
- After a `SEC` command answered `CF4` with flag `2`, the app re-reads the
  stove's new IP from the reply and re-sends the command to the new address
  (controllers.js:296-307) — the controller can change its own IP.

## 4. Status polling (V)

Home page poll cycle (`inviadomandecontate`, controllers.js:6100; repeat driven
by `rispostecontate`, 20 s refresh at controllers.js:6046):

- syevo: `["SEC","3","<comandostato>","<comandoerrore>","<comandotemp>"]`
- 2ways: `["2WC","1","<comandomainvalues>"]`

The three read codes are per-model strings stored in the local
`config-srv.map` (downloaded from the cloud filemap). Reply parsing in
`rispostecontate` (controllers.js:6197): `tatt` = room/primary temp,
`stato`/`errore` → `spento`/`acceso`/`errore` classification: `(0,0)` or
`(7,0)` = off; error≠0 with stato 0/7/9 = error; else on. `ERR` reply = no
mains ("nonalimentata"). `tatt == -127` means "Auto" (2ways,
controllers.js:6242).

## 5. Parameter read/write model (V)

Parameters are addressed by per-model codes that the app does NOT hard-code;
they come from the cloud `filemap` (JSON, from
`GET /api/Devices/FileMap?pin=<pin>&id=<id>`, controllers.js:18900) and are
cached on the phone as `config-<id>.map`, `config-srv.map`,
`config-men<id>.map` (read sites: controllers.js:14632, 6109).

filemap fields observed in code: `comandi_log[]` (each: `comando`, `cod_comando`
e.g. `"76_Temperatura fumi"`, `flag_server`, `flag_widget`, `unita`,
`potenza_cod`, `visible_widget`), `comandi_on_off {accensione, spegnimento,
sblocco}`, `gest_termostati[]` (`lett_term`, `scritt_term`, `lett_val_min`,
`lett_val_max`, `twenty4heating_flag`), `gest_potenze[]` (`lett_pot`,
`lett_val_min/max`, `comando_auto`), `avanzate[]`, `funzionamento_sistema`,
`comandi_term_princ.lett_temperatura`, `comunicazione`, `versione_filemap`,
`codice_prod`, `versione_prod`, `revisione_prod`, `lingue_stati[]`,
`name`, `tool` (controllers.js:857-948, 958-1000, services.js:1833-2006).

The app pushes the filemap's read-code list to the controller with
`["CF6","<n+7>","<versione_filemap>","<n>","<code1>",…,"4",<accensione>,
<spegnimento>,<sblocco>,<term24>]` (controllers.js:943/948); the controller
answers `CF6` with one value per code (I from the response handling at
controllers.js:956+; exact reply layout not fully traced).

Batch answer values are hex strings; first byte is the record type —
see `research/docs/parameter-map.md` for the full codec (services.js:2305-2397).

## 6. Model-specific command codes (V, from app + upstream cross-check)

syevo read/write codes seen in code and upstream constants:
`I30001` state, `I30002` error, `I30017` boiler water temp, `I30001000000000000`
etc. (18-char form); writes `J30253` ON, `J30254` OFF, `J30255` unblock —
app evidence: commented `J30255000000000001` at controllers.js:246; upstream:
zaubererty const.py, leoshusar example.yaml.

## 7. Cloud dependency of local control (conclusion revised in Phase 003A)

- Pairing (first add of a stove) requires an authenticated cloud session:
  ownership check against `FullUserGroups`, then `FileMap?pin=&id=` download
  (controllers.js:18874-18930). The 6-digit PIN is printed by the stove
  (H; entered manually, controllers.js:18995).
- After pairing, LAN status polling and commands work without any cloud call:
  `inviacomandosuper` case '1' (Wi-Fi) goes straight to TCP
  (controllers.js:220-235); cloud is used only as fallback when TCP fails
  (`REF`/`TOU` branches, controllers.js:338-429) or when not on Wi-Fi.
- Therefore (HYPOTHESIS, not verified): local operation after one authorised
  filemap capture may be permanent. The filemap appears to be per
  model+firmware, not per stove (I), but no long-term offline observation
  exists. Phase 003B validation should treat indefinite offline operation as
  unconfirmed.

## 8. Firmware update flow (V, document-only)

`["FWE","0"]` starts update (reply must start with `START`),
`["FWE","1","STATO"]` polled for `OK`/`KO`/`PROGRESS`/`NOT_STARTED`,
`["RST","0"]` resets the controller afterwards (controllers.js:1868-2042).
State-changing and potentially hazardous — excluded from implementation.

## 9. Other commands (V)

- `["COR","3","<n>","<lat>","<lon>"]` — write geolocation (controllers.js:7413).
- `["ORA","0"]` — sync time (controllers.js:7967, 18768).
- `["SEL","0"]` — read local menu (controllers.js:23760).
- `["CFG","1","<code>"]` sent to 192.168.1.1 during provisioning
  (controllers.js:7943, 12398).
- BLE path for a separate controller family: `ESP` string written to a fixed
  characteristic (controllers.js:13071-13075). Not relevant to the Wi-Fi
  protocol; noted for completeness.
- `CCS`/`CCG` — write/read weekly schedules (controllers.js:8659-8901, 10841).
  `["CCG","0"]` read; `["CCS","<counter>","<period>",<slots>]` write.

## 10. Cross-check with upstream projects (V)

zaubererty/homeassistant-4heat (syevo protocol, MIT): `["SEL","0"]` data query,
`["SEC","3","I30001…","I30002…","I30017…"]` error query, same SEC write family,
TCP:80 — matches this reconstruction. pafernanr/homeassistant-4heatlite
(GPL): `["2WC","1","0310"]` sensor block, registers `0312ffff` (exhaust),
`12005a` (target temp) — matches the 2ways path. leoshusar/4heat-esphome
(MIT): UART-connected controllers use the same J/I/B datapoint naming.
See upstream-comparison.md. (That repo's issue 6 is an ESP32-C3 build-
toolchain problem, unrelated to Dielle communication; it is not evidence
about Dielle behaviour.)

## 11. Explicit unknowns

- Whether offline operation continues indefinitely after pairing is an
  UNVERIFIED HYPOTHESIS (the app's polling path makes no cloud calls, but
  long-term offline behaviour was never observed).
- Absence of LAN authentication is a STATIC OBSERVATION from app source and
  upstream implementations, pending live validation.
- Exact CF4/CF6 reply field layouts beyond what the parsers read (H only).
- Whether every Dielle stove model uses `syevo` or `2ways` — the filemap
  decides; Dielle-specific mappings are unknown until one real filemap is
  captured (or provided).
- `SEL` response structure (menu tree) — parser not fully traced.
- Semantics of `DHCP`/`GIRI`/`ESP` verbs in the Wi-Fi path (GIRI appears only
  in demo widget data, controllers.js:13474 — likely not a real command; V that
  it is NOT sent anywhere).
- TCP keep-alive/session behaviour of the controller: none observed in the app
  (one request per connection); whether the controller tolerates concurrent
  clients is unknown (H: no, 4heatlite uses a lock "the module serves one TCP
  exchange at a time" — upstream comment).


## 12. Dynamic analysis result (2026-12-15, device-verified)

USB proxy session (adb reverse tunnel + system proxy 127.0.0.1:8080 +
user-installed mitmproxy CA, session logcat in research/captures/):

- D-Connect (uid 10032) foregrounded 13:07:54-13:08:45; its network stack
  (WebView sandbox) repeatedly failed TLS with net_error -202
  (CERT_AUTHORITY_INVALID; X509Util: 'Trust anchor for certification path
  not found') — the app does NOT trust user-installed CAs, confirming the
  static prediction from its networkSecurityConfig/targetSdk. HTTPS
  interception of D-Connect requires root: unavailable and not permitted.
- No Cordova console output in logcat (release build; WebView console not
  forwarded).
- mitm inventory empty (no flow decrypted). Local LAN TCP/UDP traffic is
  not proxied and would need a network-level capture point instead.

Conclusion: the filemap cannot be obtained via traffic interception.
Remaining authorised routes: (1) the unauthenticated LastVersion request
once product code + firmware are read from the app Info screen, or
(2) direct read-only LAN probing of the stove (Phase 003B), which needs no
cloud identifiers and determines the protocol family directly.


### Ignition observation (same session, read-only)

While the researcher started the stove FROM THE APP (delivered via the
vendor cloud, not LAN): the LAN poll captured the state machine
OFF (0) -> check_up (1) -> ignition (2), with a sub-flag flip at byte 13;
the byte-8/9 counter ticked once per minute (0x1441 -> 0x1442), confirming
a 1/min counter (label unconfirmed). At ~77 s the module STOPPED answering
on LAN:80 (connection refused) and remained unreachable for 6+ minutes
while the app continued to show state changes (extinguishing) via the
cloud. Hypotheses: deliberate module reboot/re-prioritisation after a
cloud command, or igniter interference. Operational consequence for the
integration: during ignition the device can be unavailable on the LAN for
minutes while remaining reachable via cloud; availability handling must be
gentle (already designed). UNCONFIRMED which hypothesis; a repeat with the
start command sent while the phone is on home Wi-Fi (LAN command) would
discriminate.


### Port-80 closure finding (refines the ignition observation)

UniFi shows the module online at the same IP throughout. TCP probing after
the burn cycle: mixed RST (connection refused, 0.3-1.0 s) and timeouts —
the module's TCP stack is alive but its port-80 server socket is CLOSED.
Combined with the app still reaching it via cloud, the module evidently
stops serving the LAN protocol after a cloud-delivered command and does
not reopen the socket through the full burn cycle into OFF. Whether the
server returns on its own or needs a power cycle: pending test (power
cycle next). This means a LAN-only integration must expect the port to be
closed for entire burn cycles after any cloud interaction with this module
firmware — availability handling is not optional, it is the normal case
after cloud commands.


## 13. Emulator + cloud API validation (2026-12-15, device-verified)

Setup that finally worked: D-Connect running in the rooted docker-android
emulator; mitmproxy CA installed into the guest SYSTEM store (adb root +
remount); filemap pulled from the app's private storage via root
(`config-<device-id>.map`, 248548 B, sha256 5ba8daddb468ee0a...). The phone's
HTTPS interception remains impossible (D-Connect rejects user CAs); the
app's native HTTP stack also bypasses the Android global proxy — root+
emulator was the only capture route.

### Filemap facts (vendor data, for the Zefiro 70)
- comunicazione = '2ways' (board SYEVO0000559, versione_prod 000000000004,
  filemap v4): a SYEVO board running the 2ways protocol.
- Real register codes include the group prefix: 0310 (main), 030C81 (info81),
  0312FFFF (exhaust), 0312FFF7 (room), 0312FFE0 (remote room), 0312FFED
  (airflow %), 030E016C (combustion power), 030E023F (heating power),
  030E0266/030E027E (canalised 1/2), 0312FFDE/FFDF (cleaning/service
  counters), 0312005A (setpoint), 03120058/59 (remote zones), 030E0231.
- The empty replies earlier came from probing the WRONG codes (0e016c
  instead of 030E016C): the filemap code IS the 2WC query string.
- comandi_on_off: accensione '05040000', spegnimento '05050000' — 2WC
  WRITE frames (05 = write opcode).
- Device record: id <device-id>, tmin 10 / tmax 40, potenze 1..6, rs485 30,
  fwVer 2 fwRev 12, cod '2'.

### Cloud API (authorised by the researcher; credentials used from the
emulator storage, never displayed or committed)
- POST /Token (password grant) works; token lasts 14 days, refresh token
  issued.
- POST /api/devices/command {id:'<device-id>', comando:['2WC','1','05040000']}
  -> 200: the stove started igniting (state machine OFF -> 0x02 ignition,
  liv_pot '1', setpoint 20) within ~3 minutes. The ON code is validated.
- GET /api/devices/realTime?id=<device-id> returns
  {DeviceKey, TimeStamp, GmtOffset, Values:[main, info81, exhaust, room,
  ...]} — the same hex records as the LAN protocol; usable as a read-only
  telemetry path.

### Session pauses here
The stove was turned off by the researcher before a full burn-cycle
validation. Pending for the next session: power-cycle (module port 80 has
been closed since the cloud burn), full ON cycle with LAN capture, and the
run-state readings.


### Run-state validation (stove started 2026-12-15 evening, still burning)

Cloud ON command -> observed live: OFF(0) -> ignition(2) with exhaust
rising 18->53 C -> run(5) with exhaust 261 C, liv_pot '4' (modulated up
from 1 — combustion power adaptation visible), errore 0, termostato 20,
room 15 C. Matches the official app's "Run Mode" display exactly.
All main_values/info81/exhaust/room records decode correctly with pydielle.
The burn cycle continues (researcher heating the house); OFF frame
validation deferred until the researcher stops the stove.


### OFF-frame validation (2026-12-15, evening)

Command ['2WC','1','05050000'] via POST /api/devices/command -> HTTP 200.
Within 20 s: stato 5 (run) -> 7 (extinguishing), errore 0, power level 1,
exhaust cooling 318 -> 308 -> 272 -> 237 -> 202 -> 168 C over ~10 minutes.
Both control frames are now hardware-validated:
  ON  05040000 -> check-up -> ignition -> run (liv_pot 1 -> 6)
  OFF 05050000 -> extinguishing -> (off after cooldown)


### Write-frame validation (2026-12-16, device-verified)

Grammar: 2WC write = "05" + record[:6] + value(4 hex) + record[10:] (the
last-read record with the value replaced) — validated live via the cloud
command API on the Zefiro 70:
- setpoint 12005a: 20 -> 21 C: 0512005a0015000a00280000000100000000; the
  next realTime poll showed 12005a0015000a... (restored to 20).
- combustion power 0e016c: 6 -> 5: 050e016c00050001000600000001016c0007;
  confirmed in realTime (restored to 6).
Heating power 0e023f uses the same record layout (same grammar).
HA number entities: Target room temperature, Combustion power,
Heating power — three allowlisted writable registers only.


### Power-level semantics confirmed (2026-12-16)

Filemap gest_potenze[0..1] (030E016C combustion, 030E023F heating): auto='1';
app services.js traducilinguapotenzamenu(valore, max, auto=1):
  if (valore == max) return "Auto"; else manual.
So manual = min..max-1 = 1..5, max (6) = AUTO. The controller/app menu is
"1..5, AUTO". HA exposes these as select entities (options "1".."5","Auto"),
not numbers; the setpoint remains a number (10..40 C step 1).
