# Library architecture — filemap-driven protocol library (design only)

No implementation in this phase. Target: an independent, model-aware Python
library that a Home Assistant integration consumes; local operation first.

## Package layout (proposed)

```
dielle_protocol/
  transport.py        # async TCP client (Task G requirements)
  discovery.py        # UDP CF4 broadcast listener (optional, feature-flagged)
  protocol/
    base.py           # ProtocolAdapter interface
    syevo.py          # SEC/CF6 framing + fixed-format value codec
    twoways.py        # 2WC/CCS/CCG framing + hex typed-record codec
  filemap/
    model.py          # dataclasses mirroring filemap-schema.json
    loader.py         # load from local file / caller-provided dict; NO vendor calls by default
    validate.py       # compatibility checks, unknown-field tolerance
  devices.py          # DeviceIdentity, DeviceRegistry
  parameters.py       # ParameterDefinition, TypedValue, enums (state, error)
  errors.py
```

## Core types

- `DeviceIdentity`: id, name, protocol family, ip, model codes
  (`codice_prod`, `versione_prod`, `versione_filemap`), controller hardware
  hint. Built from user config or a filemap; never from the cloud.
- `ParameterDefinition`: code (read/write), stable label (`cod_comando`),
  unit, language labels, flags (`flag_server`, widget/info), min/max,
  classification (monitoring / user-control / service / safety).
- `TypedValue`: raw + decoded value + unit + decimal position; carries the
  record type that produced it.
- `Filemap`: parsed document; keeps unknown fields in `extra` (dict) so
  nothing is lost; exposes `.get_parameter(code)`.

## Protocol adapter interface

```
class ProtocolAdapter(Protocol):
    async def read_parameters(self, conn, codes) -> list[TypedValue]
    async def read_main_values(self, conn) -> MainValues
    def parse_reply(self, raw: str) -> ParsedReply   # verb-dispatched
    def build_read(self, code) -> str
    # write methods exist but are opt-in via capability flags
```

- `SyevoAdapter`: `["SEC","3",codes…]` batch read; fixed-format value parser
  (services.js:413 rules).
- `TwoWaysAdapter`: `["2WC","1",register]` per register; hex record parser
  (services.js:2305 rules); `main_values` block decoding.
- Adapter selection: from `filemap.comunicazione`; unknown value →
  `UnsupportedProtocolError`, integration shows a config error, never guesses.

## Capability registry and entity generation (HA)

- One `Coordinator` per device; entities generated per filemap parameter
  filtered through a STATIC ALLOWLIST of read-only classes:
  temperatures, states, errors/alarms, counters, power-level indication,
  connectivity/status info. Everything else (writes, `avanzate`,
  unblock, firmware ops, network config) is ignored unless explicitly
  enabled by config AND classification `user-control` AND not in the
  safety-sensitive set.
- Unknown parameters (`cod_comando` not in the known dictionary): exposed as
  a disabled-by-default diagnostic sensor with raw value only, or hidden
  entirely (config choice). Missing optional fields (e.g. no
  `visible_widget` in old filemaps) must not break entity creation.
- Malformed filemap: validation collects errors; integration refuses setup
  with actionable message rather than partially creating entities.
- Firmware change: version triple stored per device; on mismatch the
  integration flags "model filemap may be stale" but continues on cached
  data (matching the app's own update flow).
- Multiple devices: independent coordinators; one active request per device
  enforced per-connection, not globally.

## Filemap versioning and caching

- Cache path: HA storage (`hass.data`/Store), keyed
  `{family}_{codice_prod}_{versione_prod}`.
- Loading order: user-provided file → cache → (opt-in, explicitly enabled)
  vendor LastVersion download using the app's own unauthenticated call.
- Default is NEVER to contact the vendor.

## Transport requirements — confirmed vs engineering improvements

Confirmed (from app behaviour, protocol.md §2):
- TCP:80, one request/response per connection; JSON-array text; send after
  connect; reply expected as a single read (single-shot listener).
- One active exchange per device; failure frame `["REF","1",…]`.

Engineering improvements over the app (our choices, not protocol facts):
- asyncio with `asyncio.wait_for` bounded connect (3 s) and response (5 s)
  timeouts; total budget per request.
- Max response size 10 000 B (app buffer size) → hard limit; larger →
  protocol error.
- Fragmented response handling: read until a complete `["…"]` balanced frame
  or timeout — the grammar has a single `]` terminator, so incremental
  accumulation with bracket-depth tracking is possible; TCP gives a byte
  stream, so packet boundaries mean nothing (CORRECTION vs app behaviour).
- Cancellation: closing the connection cancels the request; no retries of
  state-changing operations ever.
- Polling: ≥ 20 s (app cadence) default, conservative; bounded retries (2)
  with exponential backoff (2 s base); mark unavailable after N consecutive
  failures; on network recovery re-run discovery before direct commands.
- Logging: log verbs and codes only; never log full frames if they may
  contain user identifiers (they normally do not), never log credentials.

## Failure-mode checklist the design must satisfy

unknown parameter / unsupported capability / missing field / malformed
filemap / unknown protocol family / firmware bump / multiple devices /
multiple models / offline operation — each has an explicit path above.
