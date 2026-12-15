# Phase 001 — Environment and initial analysis

Status: COMPLETE (with two environment blockers reported, see §6)

## 1. Objectives and outcome

| # | Objective | Outcome |
|---|-----------|---------|
| 1 | Inspect repo, Docker config, directory structure | Done |
| 2 | Verify APKs exist and are valid archives | Done (`unzip -t`, 4/4 OK) |
| 3 | Record SHA-256 checksums | Done (`research/docs/apk-sha256.txt`, re-verified) |
| 4 | Record app version, version code, SDK requirements | Done (see §2) |
| 5 | Verify Docker research services | BLOCKED (sudo, see §6) |
| 6 | Verify ADB connectivity without touching the device | BLOCKED (adb host-side only via containers) |
| 7 | Extract main APK into research/extracted/dielle/ | Done (pre-existing extraction re-inventoried) |
| 8 | Inventory contents (JS/HTML/JSON/libs/DEX) | Done |
| 9 | Identify app framework with evidence | Done (Ionic 1 / AngularJS 1.x / Cordova) |
| 10 | Preliminary discovery of network assets and API domains | Done (cloud + LAN, see initial-analysis.txt §4) |
| 11 | Project documentation and roadmap | Done (AGENTS.md, ROADMAP.md, CHANGELOG.md) |

## 2. Application identity (verified from decoded manifest)

- package `com.ionicframework.dielle389999`, versionName 0.9.1,
  versionCode 2016127124, minSdk 21, targetSdk 36, compileSdk 36
- References a networkSecurityConfig (resource 0x7f110003; not yet decoded)
- Launcher: `com.ionicframework.dielle389999.MainActivity`, exported, with a
  custom URL scheme intent-filter (`com.ionicframework.dielle389999` +
  host `oauth_callback`, and scheme `com.ionicframework.wifi4heat`)

## 3. Framework assessment (verified)

Ionic 1 / AngularJS 1.x hybrid app inside Apache Cordova, WebView engine
IonicWebViewEngine (CDVWKWebViewEngine). Evidence:
`assets/www/cordova.js`, `cordova_plugins.js`, `lib/ionic/`, root module
`angular.module('starter', …)` at `js/app.js:7`, 30 bundled Cordova plugin
wrappers under `assets/www/plugins/` (sockets-tcp, sockets-udp, advanced-http,
wifiwizard, hotspot, networkinterface, ble-central, firebase-messaging, file,
file-transfer, inappbrowser, geolocation, oauth, socialsharing, …).
No native libraries (`.so`) ship in the base APK; one `classes.dex`.

## 4. Network surfaces (static findings)

- Cloud: `https://wifi4heat.azurewebsites.net` — password-grant token at
  `/Token`, device and user REST APIs (full path list in
  `research/docs/initial-analysis.txt` §4.1). Push installation endpoint on
  `wifi4heat.servicebus.windows.net` with a hard-coded installation GUID.
- LAN control (primary target for Home Assistant): raw TCP to stove IP:80 via
  `chrome.sockets.tcp`; JSON-array text commands such as `["FWE","0"]`,
  `["RST","0"]`, `["CCS",<counter>,<period>,<sub>]`. Transport wrapper:
  `js/tcp-services.js`; senders: `inviaTcp` (controllers.js:2044) and
  `inviaTcp2` (:2136). 23 distinct command verbs inventoried.
- Integrated third-party clouds (out of scope for HA): momit, tado, netatmo,
  openweathermap.
- `lib/crypto-js` is bundled; usage unknown.

## 5. Files created/modified this phase

- AGENTS.md, ROADMAP.md, CHANGELOG.md (new)
- research/docs/initial-analysis.txt (populated; was a 122-byte stub)
- research/docs/AndroidManifest.decoded.xml, research/docs/config.decoded.xml
  (decoded evidence produced by the parser below)
- research/src/axml_parser.py (new, stdlib-only AXML decoder; both target
  files decode cleanly)
- research/src/axml_strings.py, axml_extract.py, axml_walk.py, axml_inspect.py
  (intermediate scaffolding from parser development; axml_parser.py supersedes
  them — kept for provenance or delete at reviewer's discretion)

## 6. Blockers needing human action

1. Docker: `docker ps` → permission denied on `/var/run/docker.sock`;
   `sudo -n docker ps` → interactive auth required. A human must run e.g.
   `sudo docker compose up -d` or grant the user docker-group access.
   Until then the android/mitmproxy/tools services cannot be verified.
2. adb: not installed on the host (and installation is out of scope). Device
   connectivity can only be verified inside the `tools` container once
   Docker is unblocked. No device state was modified.

## 7. Notes for the reviewer

- No network traffic was captured and no request was sent to any endpoint
  (per scope decision).
- Security observation for the vendor: the app writes the user's email and
  password to the logcat log in plaintext (`console.log("loggato "+dati.Email+"
  "+dati.Password)` in `js/app.js`).
- The decoded outputs deliberately use the raw string pool namespace
  (`http://www.w3.org/ns/widgets:` for config.xml); this is faithful to the
  binary format.
