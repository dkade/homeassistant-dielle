# Phase 003A — Filemap acquisition and schema analysis

Status: COMPLETE (no stove communication, no vendor API requests)

## Corrections applied to previous phases (Task A)

1. TCP is a byte stream: all docs now say "first receive callback = app
   implementation choice", not protocol framing (findings.md §2,
   protocol.md §2).
2. Application receive-callback behaviour separated from framing; the
   future library defines frame completion by grammar (protocol.md §11).
3. Indefinite cloud-independent operation downgraded to explicit hypothesis
   (findings.md §7, device-identity.md ladder item 3, protocol.md §10.5).
4. "Clean-room" wording replaced by "independent implementation" where the
   process was not a formal clean-room procedure (ROADMAP.md, upstream
   comparison unchanged otherwise).
5. leoshusar issue 6 removed as Dielle-communication evidence; it is an
   ESP32-C3 build-toolchain issue (findings.md §10, upstream-comparison.md
   unchanged in substance).
6. Absence of LAN authentication marked as static observation pending
   validation (findings.md §11, device-identity.md, protocol.md §10.1).

## Filemap lifecycle (Task B) — research/docs/filemap-lifecycle.md

Acquisition: `FileMap?pin=&id=` with Bearer token after `FullUserGroups`
ownership check (pairing) and `DeviceTypes/LastVersion?id=<family>|<code>|
<version>` WITHOUT auth (update; controllers.js:850). Parsing: required
field `comandi_log`; protocol family from `comunicazione`. Storage: all
files in `cordova.file.dataDirectory` = PRIVATE internal app storage
(`/data/data/com.ionicframework.dielle389999/files/`); per-device filemap
`config-<id>.map`, server-command summary `config-srv.map` (with the
fixed convention `comandi_log[0]`=state, `[1]`=error, `519_MAINVALUES`=main
values — services.js:2194-2197), derived `config-men<id>.map`,
device list `config-dev.map`. Deletion on device removal/logout. Update
overwrites whole files; no partial invalidation.

## Schema (Task C) — filemap-schema.md / filemap-schema.json

25 top-level fields (24 statically confirmed accessed + runtime-injected
`id`), 12 nested structures, all nested fields optional (app guards with
`angular.isDefined`). Safety-sensitive fields identified: `sblocco`,
`avanzate[*].scrittura`. Scaling is reply-side (`pos_punto`), not filemap-side.

## Existing sources (Task D) — filemap-sources.md

No bundled filemaps in the APK; no sample filemaps upstream. Relevant
parsers: 4heatlite filemap.py (GPL — inspect only), zaubererty const.py
(MIT), SENSORS.md register dictionary (GPL, used as factual cross-check
only).

## Acquisition (Task E) — filemap-acquisition.md

Blocked paths (all verified): private internal storage; `allowBackup=false`;
not debuggable (no run-as); no in-app export; HTTPS interception needs a
system CA (root) because `network_security_config` does not trust user CAs
and the advanced-http plugin sets no custom trust mode.
RECOMMENDED next method: one authorised `DeviceTypes/LastVersion` GET —
the app itself calls it unauthenticated (controllers.js:850). Requires your
authorisation and the model's `codice_prod`/`versione_prod`.
Fallback: manual transcription from the app UI; or vendor support.

## Architecture (Task F) — library-architecture.md

Filemap-driven design: transport / two adapters / filemap loader+validator /
capability registry; entity generation filtered through a static read-only
allowlist; unknown parameters as disabled diagnostic sensors; explicit
failure modes for missing fields, malformed filemaps, unknown protocol
family, firmware changes, multiple devices. No vendor calls by default.

## Transport requirements (Task G) — protocol.md §11

Confirmed requirements separated from engineering improvements; bounded
timeouts, 10 kB response cap, grammar-based framing, no auto-retry of
writes, backoff, recovery, secret-free logging.

## Phase 003B prerequisites (Task H) — live-validation-plan.md updated

Requires: stove model, controller model, firmware, IP, filemap availability,
and explicit permission. Alternative filemap-less validation path defined
(generic mode).

## Acceptance criteria

1. Corrections applied (6/6 listed above).
2. Lifecycle documented with citations.
3. Schema exists (md + json, confidence-tagged).
4. Sources inventoried.
5. Acquisition options documented; recommended method identified with
   prepared command.
6. Architecture designed (no code written).
7. Transport requirements documented.
8. Phase 003B prerequisites explicit.
9. APK checksums unchanged (`sha256sum -c` → 4× OK, re-run this phase).
10. No requests sent to stove or vendor API.

## Blockers / researcher actions

- Provide `codice_prod`/`versione_prod` (app device-info screen) and decide
  on authorising the single unauthenticated filemap GET.
- Provide stove/controller model, firmware, IP, and permission for Phase
  003B.
