# Dielle research — agent working notes

## Project

Reverse-engineer the "Dielle APP" Android application (package
`com.ionicframework.dielle389999`, a Dielle / 4Heat pellet-stove controller)
to enable an independent, open-source Home Assistant integration, preferring
local LAN control over cloud.

## Repository layout

- `research/apk/` — original APKs (never modified, never committed)
- `research/extracted/dielle/` — extracted base APK tree (never committed)
- `research/docs/` — analysis evidence and reports (committed)
- `research/src/` — analysis tooling (committed)
- `research/captures/`, `research/decompiled/`, `research/tests/` — future phases
- `docker-compose.yml` — android emulator, mitmproxy, tools services
- `.env` — MITM_PASSWORD, LAPTOP_IP (values are secret; never print or commit)

## Hard rules

1. Never invent findings, endpoints, protocols or auth mechanisms. Label every
   statement as verified fact, hypothesis, or unknown, and cite the file or
   command output that supports facts.
2. Never commit APKs, extracted app code, captures, credentials or device ids.
3. Do not install software on the host; research tooling runs in Docker or as
   stdlib-only Python scripts in `research/src/`.
4. Do not modify the home network, do not root the device, do not bypass auth
   or appliance safety mechanisms, do not change the physical stove state, do
   not send speculative requests to discovered endpoints.
5. Mask `.env` values in all output.
6. Stop after each phase and report; do not auto-advance.

## Useful facts for agents working here

- Binary Android XML decoding: use `python3 research/src/axml_parser.py
  <file.axml>` (stdlib only). Verified outputs are in
  `research/docs/AndroidManifest.decoded.xml` and `research/docs/config.decoded.xml`.
- The web payload lives at `research/extracted/dielle/assets/www/`; the
  network-relevant files are `js/tcp-services.js` (TCP transport),
  `js/services.js` (SERVIZI, SERVIZI2W value codecs, COMSERVICE),
  `js/app.js` (login/token), `js/controllers.js` (inviaTcp-4, inviaUdp,
  CF4 discovery, cloud calls, filemap handling).
- Protocol docs of record: `research/docs/findings.md`, `protocol.md`,
  `command-reference.md`, `parameter-map.md/.json`, `device-identity.md`,
  `upstream-comparison.md`, `live-validation-plan.md`, `filemap-lifecycle.md`,
  `filemap-schema.md/.json`, `filemap-sources.md`, `filemap-acquisition.md`,
  `library-architecture.md`.
- Filemaps are vendor configuration data: store any acquired copy under
  `research/captures/` (gitignored); never commit or redistribute them.
- Upstream repos are cloned read-only under `research/upstream/`
  (gitignored). Never copy code from them into this project.
- Docker requires sudo on this host (`sudo docker compose up -d`); adb exists
  only inside the `tools` container.
- The repo IS a git repository since Phase 002; nothing is committed
  automatically — ask before staging.
