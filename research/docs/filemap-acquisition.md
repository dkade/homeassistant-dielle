# Filemap acquisition — authorised options for the researcher's device

Device: Samsung Galaxy Z Flip6, USB, official Dielle app installed and
legitimately paired. No rooting, no sandbox escape, no pinning circumvention.

## Why the simple paths are blocked (verified from the app/manifest)

1. Storage location: `cordova.file.dataDirectory` = the app's PRIVATE
   internal storage (`/data/data/com.ionicframework.dielle389999/files/`)
   (filemap-lifecycle.md §3). Not shared storage; nothing is written to the
   public directories.
2. `android:allowBackup="false"` in AndroidManifest.xml (decoded manifest,
   research/docs/AndroidManifest.decoded.xml) — `adb backup` is disabled.
   On a Z Flip6 (Android 14+), adb backup of non-debuggable apps is refused
   regardless; the app is not `debuggable`.
3. `adb shell run-as com.ionicframework.dielle389999` works only on
   debuggable builds — the store release is not debuggable (static fact;
   `debuggable` attribute absent).
4. In-app export/diagnostics: no export, backup or diagnostic-share function
   exists in the JS payload (grep over all controllers/services; no
   `writeFile` outside `dataDirectory` and no share-intent of config files).
   `cordova-plugin-x-socialsharing` shares images/text only.
5. HTTPS interception of the app's own download: the app uses
   `cordova-plugin-advanced-http` (okhttp) with NO custom trust mode
   (`setServerTrustMode`/`setSSLCertMode` never called — verified by grep),
   and `network_security_config.xml` does not trust user CAs. Intercepting
   the app's traffic would require a CA in the SYSTEM store, i.e. root —
   PROHIBITED.

## Remaining legitimate options, in priority order

### Option 1 (RECOMMENDED): unauthenticated model download, with your explicit authorisation

The filemap update endpoint used by the app itself —
`GET https://wifi4heat.azurewebsites.net/api/DeviceTypes/LastVersion?id=<family>|<codice_prod>|<versione_prod>`
— is called by the app WITHOUT a Bearer token (controllers.js:850, empty
headers) and identically by the upstream 4heatlite project (no credentials,
User-Agent spoof only). This is a static observation; the phase forbids me
from calling it.

Required from you: the stove's `codice_prod`/`versione_prod` (visible in the
official app's device info / update screen), your choice of protocol family
(`2ways` is what 4heatlite uses; `syevo` for older models), and explicit
authorisation for ONE GET to that endpoint. This is the same request the app
performs on every device page visit; it contains no personal data.

### Option 2: ask vendor support / documentation

Dielle (info@dielleitalia.it per config.xml) may provide the parameter table
or a filemap for integrators. Slow but fully legitimate.

### Option 3: capture the app's traffic at the ROUTER level

Not possible for TLS content without root (same trust-store reason as
above); only metadata would be visible. Documented for completeness; not
useful for the filemap itself.

### Option 4: manual transcription from the app UI

The official app's parameter screens show labels, units and (in advanced
menus) codes for the researcher's model. A photo/manual transcription of the
parameter list would give us the model's parameter inventory without any
network access. Laborious but authorised; useful as a cross-check even if
Option 1 succeeds.

## What does NOT require the filemap

Phase 003B read-only validation can start without it: `["CF4","0"]`,
`["SEC","3",…]` and `["2WC","1","0310"]` need only the device IP; the filemap
is needed to name/interpret arbitrary model parameters beyond the standard
set.

## Prepared commands (manual execution, Option 1)

Once you provide `codice_prod`, `versione_prod` and authorisation, the
request is a single curl (no auth header, mirroring the app):

```
curl -s 'https://wifi4heat.azurewebsites.net/api/DeviceTypes/LastVersion' \
     --data-urlencode 'id=2ways|<CODE>|<VERSION>' -G \
     -A 'okhttp/3.10.0' -o research/captures/filemap_2ways_<CODE>_<VERSION>.json
```

(Execute it yourself or explicitly authorise me to run it; the file goes to
the gitignored captures directory.)
