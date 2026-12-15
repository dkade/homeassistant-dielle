# Phase 002 — Static LAN protocol reconstruction

Status: COMPLETE

## What was done

1. Repository hygiene: `.gitignore` extended (upstream/, secrets, caches);
   git repository initialised; working tree contains no proprietary artefacts
   (verified with `git status --short --untracked-files=all`). Nothing staged
   or committed. Superseded parser scaffolds removed from `research/src/`.
2. TCP transport reconstructed from `inviaTcp`–`inviaTcp4`
   (controllers.js:2044-2299), `COMSERVICE.sendTcpPacket` (services.js:2436),
   UDP discovery `cercaUdp`/`cercaUdp`/`inviaUdp` (controllers.js:2302-2391)
   and `SERVIZI.str2arrayBuffer/arrayBuffer2str` (services.js:228-244).
3. Command inventory written with classification and confidence
   (`research/docs/command-reference.md`).
4. Parameter mapping and value codecs documented
   (`research/docs/parameter-map.md` + `.json`): both the `syevo` fixed-format
   decoder (services.js:413) and the `2ways` hex typed-record decoder
   (services.js:2305-2397) were transcribed with offsets.
5. Device identity and cloud-dependency analysis
   (`research/docs/device-identity.md`): pairing needs the cloud once
   (`FileMap?pin=&id=` after `FullUserGroups` ownership check,
   controllers.js:18874-18930); LAN operation afterwards is fully offline.
6. Upstream inspection: three repos cloned into `research/upstream/`
   (gitignored), commits and licenses recorded; cross-check confirms both
   protocol families independently; leoshusar issue 6 examined (ESP32-C3
   build problem, not Dielle protocol failure)
   (`research/docs/upstream-comparison.md`).
7. Preliminary protocol specification (`research/docs/protocol.md`),
   labelled static-only.
8. Live validation plan prepared, not executed
   (`research/docs/live-validation-plan.md`).
9. APK checksums re-verified unchanged (`sha256sum -c research/docs/apk-sha256.txt`).

## Key discoveries this phase

- TWO protocol families selected per model by the cloud "filemap":
  `syevo` (SEC/CF6 + fixed-format values) and `2ways` (2WC/CCS/CCG + hex
  typed records). This explains upstream fragmentation: zaubererty covers
  syevo, pafernanr covers 2ways.
- UDP discovery: broadcast `["CF4","0"]` → port 6666, reply on 5555 with
  device id + current IP; the controller can change its own IP (CF4 flag 2).
- Per-model read/write codes live in a cloud JSON filemap
  (`/api/Devices/FileMap?pin=&id=`), cached locally as `config-<id>.map` /
  `config-srv.map`; capturing one filemap per model makes offline operation
  possible forever after.
- State/error enumerations recovered and cross-validated against two
  upstream projects.

## Deliverables

AGENTS.md (updated), ROADMAP.md (updated), CHANGELOG.md (updated),
.gitignore (updated), research/docs/{findings,command-reference,
parameter-map,device-identity,upstream-comparison,protocol,
live-validation-plan}.md, parameter-map.json, phases/002-…-report (this file).

## Acceptance criteria

1. Transport documented with source evidence — yes (findings.md §2).
2. Command verbs classified — yes (command-reference.md).
3. Parameter mappings documented — yes (parameter-map.*), per-model
   confirmation still required.
4. Unknown elements explicit — yes (findings.md §11, protocol.md §10).
5. Cloud auth dependencies investigated — yes (device-identity.md).
6. Upstream compared — yes (upstream-comparison.md); recommendation:
   independent integration (option C), contribute findings upstream.
7. Preliminary spec — yes (protocol.md).
8. Read-only validation plan — yes (live-validation-plan.md).
9. APK checksums unchanged — verified.
10. No requests sent to stove or vendor API — none.

## Blockers / Phase 003 needs

- Researcher must supply stove model, controller model/firmware, IP, and
  permission (live-validation-plan.md §1).
- Most useful single artefact: the per-model filemap from the phone
  (`config-<id>.map`) — turns every "upstream-only" mapping into a confirmed
  one.
- Docker/sudo still unavailable; not required for Phase 003 if the filemap
  route is used instead of adb.
