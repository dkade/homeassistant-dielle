# Dielle / 4Heat local protocol — implementation-ready specification

STATUS: static reconstruction from app source (Dielle APP 0.9.1) and
cross-checked open-source implementations. NOT validated against a physical
stove. Treat every frame as provisional until live validation.

## 0. Feature classification (master-directive classes)

| Feature | Class | Basis |
|---------|-------|-------|
| TCP:80 JSON-array transport | Statically confirmed | app source, cited throughout |
| syevo value codec (services.js:413) | Statically confirmed | app source |
| 2ways value codec (services.js:2305) | Statically confirmed | app source |
| UDP CF4 discovery (6666→5555) | Statically confirmed | app source |
| `2WC` register reads (`["2WC","1","0310"]`) | Upstream corroborated | 4heatlite const.py + app call sites |
| `SEC` batch state read (`I30001/I30002/I30017…`) | Upstream corroborated | zaubererty const.py + app call sites |
| `SEL "0"` menu read | Upstream corroborated | zaubererty DATA_QUERY + app controllers.js:23760 |
| SEC on/off/unblock write codes (J3025x) | Upstream corroborated (NOT implemented) | both upstreams; exact codes model-specific |
| `CF6` batch read push | Simulated (partially traced) | controllers.js:943/948 |
| State/error enumerations | Upstream corroborated | 4heatlite STATE_KEYS + esphome options + app logic |
| Register semantics for Dielle Zefiro 70 | Unknown | needs real filemap or live read |
| CF4/CF6 exact reply layouts | Unknown (partially traced) | app parsers |

Read-only monitoring (implemented): state, error/alarm, main temperatures,
filemap-driven parameter reads, discovery.
Ordinary controls (NOT implemented in v1): on/off, setpoints, power level.
Network provisioning: CFG/CF4 writes — never implemented.
Service/safety: RST, FWE, OTA, SEC unblock, avanzate writes — never
implemented; production code exposes no path to them.

## 1. Transport

- TCP, port 80, IPv4. One request, one response, one connection
  (`research/src` callers close the socket immediately after the first
  received datagram). No TLS. No keep-alive observed.
- Payload encoding: ASCII bytes (`str2arrayBuffer`, services.js:237).
- UDP: broadcast port 6666, reply/listen port 5555 (discovery only).
- Buffer: app uses 10000 B receive buffer; upstream uses 1024. Real replies
  are far smaller (tens of bytes).
- Concurrency: assume ONE exchange at a time per controller (upstream
  4heatlite locks; the app serialises with a global semaphore).

## 2. Connection lifecycle (app behaviour, verified timings)

TCP is a byte stream. The app's single-shot receive listener (first callback
= whole answer) is an implementation choice, NOT protocol framing; a
conforming reply could arrive in multiple TCP segments. The library
specification below therefore defines frame completion by grammar
(balanced `["…"]`), not by packet boundary.

1. `connect` (async).
2. wait 500 ms after connect before `send`.
3. first `onReceive` → close socket, resolve (app behaviour).
4. `inviaTcp`: no-connection retry at 1.5 s (disconnect) and 3 s (reconnect+send);
   give up 4.5 s; response timeout `$rootScope.delay` (ms, config).
   `inviaTcp2` 4.5 s; `inviaTcp3` 2.5 s; `inviaTcp4` 4 s.
5. On failure the promise rejects with the synthetic frame
   `["REF","1","timeout"]`.

## 3. Request grammar

```
request  := '[' '"' verb '"' ( ',' '"' arg '"' )* ']'
verb     := 2-3 uppercase letters (SEC, 2WC, CF4, CF6, CCG, CCS, SEL, COR,
            ORA, CFG, FWE, RST, OTA)
arg      := free of '"' characters; numbers and codes as decimal/hex strings
```

Trailing `]` and leading `["` are the only framing; there is no length prefix,
no checksum, no terminator beyond the closing bracket.

## 4. Response grammar

```
response := '[' '"' verb '"' ( ',' '"' field '"' )* ']'
field    := for syevo: fixed 18-char value strings (type char at pos 1)
          | for 2ways: hex-encoded typed record (first byte = type)
          | plain tokens (ids, ips, statuses, "START", "OK", "KO", …)
```

The reply verb normally echoes the request verb; transport failures are
reported as `["REF","1",<code|timeout>]` and UDP listen expiry as
`["TOU","1","timeout"]`. `["ERR","1",<code>]` is sent by busy controllers
(4heatlite observation) and means the stove is unpowered in the Dielle app's
home-page interpretation.

## 5. Read-only operation semantics

- Status poll (home page, 20 s cadence, per stove):
  syevo `["SEC","3",<state-code>,<error-code>,<temp-code>]`
  2ways `["2WC","1",<mainvalues-register>]`
- Batch read of all model parameters: push the code list once with `CF6`,
  then read; reply carries one typed record per code.
- Discovery: UDP `["CF4","0"]`; controller answers with id and current IP.
- Menu/schedule reads: `["SEL","0"]`, `["CCG","0"]`.

## 6. Error handling

- Connection refused / no answer → `REF` synthetic frame → the app retries
  locally, then falls back to the cloud command API. An independent
  integration should retry with backoff and mark the device unavailable
  after N failures instead of falling back to the cloud.
- IP change: `CF4` flag 2 answers tell the app the controller moved; discovery
  should be re-run when a direct connection fails.

## 7. Parameter representation

See parameter-map.md: two codecs (syevo fixed-format strings; 2ways hex typed
records), signed 16-bit two's-complement, decimal position metadata
(pos_punto), -127 = Auto sentinel.

## 8. Protocol variants

- `comunicazione == 'syevo'` (codifica '1') vs `'2ways'` (codifica '2') —
  different command sets AND different value encodings.
- Code strings are per model+firmware (cloud filemap). No universal mapping
  can be assumed.

## 9. Known limitations of this specification

- No live validation; TCP segmentation behaviour of the controller unknown.
- CF4/CF6 reply layouts partially traced.
- Dielle model coverage unknown (filemap contents not captured).

## 10. Unverified assumptions (explicit list)

1. Controller accepts unauthenticated commands from any LAN host (static
   observation from app source and all upstream implementations; pending
   live validation).
2. One TCP exchange at a time.
3. `CF6` reply values are positional in filemap `comandi_log` order.
4. Registers quoted from upstream apply to Dielle-branded models.
5. Indefinite cloud-independent operation after pairing (hypothesis).

## 11. Transport requirements for the future library (Phase 003A addition)

Confirmed protocol requirements (app-derived): TCP:80, one exchange per
connection, ASCII JSON-array text, one reply; synthetic `REF`/`TOU` frames
signal failure; one active request per device (app semaphore; upstream lock).

Engineering requirements (our choices): asyncio transport; bounded connect
timeout 3 s and response timeout 5 s; maximum response size 10 000 B
(the app's receive buffer); frame completion by grammar (balanced `[]` with
string-aware scanning) rather than by TCP segment; cancellation closes the
socket; NO automatic retry of state-changing operations; read retries
bounded (2) with exponential backoff from 2 s; after network recovery,
re-discover before direct commands; mark device unavailable after
consecutive failures; log verbs/codes only, never credentials.
