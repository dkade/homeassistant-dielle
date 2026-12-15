# Filemap lifecycle — acquisition, storage, use

Static analysis of Dielle APP 0.9.1. All file/line references are from
`assets/www/js/` unless noted. Observations vs inferences are marked.

## 1. Acquisition

- Authorised download during pairing:
  `GET https://wifi4heat.azurewebsites.net/api/Devices/FileMap?pin=<6-digit pin>&id=<device id>`
  with `Authorization: Bearer <token>` (controllers.js:18900-18901).
  Precondition: the user's `idFullUser` appears in the device's
  `FullUserGroups` ownership list returned by a preceding user-info call
  (controllers.js:18874-18886).
- Update path (existing device):
  `GET /api/DeviceTypes/LastVersion?id=<comunicazione>|<codice_prod>|<versione_prod>`
  (controllers.js:843, 850) — the reply carries the filemap as a JSON string
  under `JsonMap` (controllers.js:861-862). NOTE: this call sends an EMPTY
  headers object — no Bearer token (controllers.js:850). The upstream
  4heatlite project uses exactly this unauthenticated call
  (filemap.py: `GET .../api/DeviceTypes/LastVersion?id=2ways|<code>|<ver>`,
  User-Agent `okhttp/3.10.0`). (OBSERVATION, static) filemap retrieval may
  not require authentication at all.
- Firmware compatibility rule: version key is
  `comunicazione | codice_prod | versione_prod`; `revisione_prod` is carried
  over from the old filemap when updating (controllers.js:863).

## 2. Parsing and immediate use

- `filemap = angular.fromJson(result.data)` (controllers.js:18905) or
  `angular.fromJson(risultato.JsonMap)` (controllers.js:862).
- Required-field check: `filemap.comandi_log` must exist, else the device is
  rejected (controllers.js:18918-18964).
- Device name defaults from `filemap.name` if the user had not named it
  (controllers.js:18921-18924).
- Protocol family selection: `filemap.comunicazione` — `'syevo'` vs anything
  else (`2ways`); encoded to '1'/'2' by `stringa_codifica_in_numero`
  (services.js:1775-1782) and stored on the device record as `codifica`.

## 3. Local storage (all writes through `$cordovaFile`, directory constant
`cordova.file.dataDirectory`)

| File | Content | Write sites | Read sites |
|------|---------|-------------|-----------|
| `config-<deviceId>.map` | the raw filemap JSON | controllers.js:1033, 1416, 1713, 19602, 19750, 19918, 20064, 20255, 20404, 23160 | controllers.js:836, 1208, 1592, 6500, 8132-8232, 14632 |
| `config-srv.map` | per-device summary of server-polled commands: `{id, stato, errore, temperatura, mainvalues, comandostato, comandoerrore, comandotemp, comandomainvalues, codifica}` — built by `LOGSERVICE.aggiungi_server` (services.js:2157-2251); note fixed convention: `comandi_log[0]` = state code, `[1]` = error code, `cod_comando == '519_MAINVALUES'` = main values | services.js:1802, 2225, 2243 | controllers.js:5733-5993, 6109, 13541 |
| `config-men<deviceId>.map` | derived UI menu (`LOGSERVICE.crea_menu`) | services.js:2025, 2136, 2149 | controllers.js:14664 |
| `config-dev.map` | device list (`elencocaldaie`) | services.js:1716-1762; controllers.js:19727+ | controllers.js:4971 |
| `config-wid.map`, `config-cro.map`, `config-user.map`, `config-lan.map`, `config-news.map`, `config-help.map`, `config-mom.map`, `config-net.map`, `config-tad.map` | widgets, schedules, account, language, news, help, third-party clouds | various | various |

- Storage location (CONFIRMED by Cordova API semantics and plugin
  configuration): `cordova.file.dataDirectory` on Android is the app's
  PRIVATE internal storage directory
  (`/data/data/<package>/files/`). It is neither public external storage nor
  application-specific external storage. `AndroidExtraFilesystems` and
  `iosPersistentFileLocation` preferences (config.decoded.xml) do not change
  `dataDirectory`.
- Deletion / invalidation: `config-<id>.map` removed on device delete
  (controllers.js:7500); `config-user.map`, `config-srv.map`,
  `config-lan.map` removed on logout (controllers.js:7242-7284,
  13429). There is no partial invalidation: update overwrites the whole file.
- Offline behaviour: every read is wrapped in error callbacks; when a cached
  filemap is missing the app regenerates menus from scratch
  (`crea_menu`, controllers.js:14684-14697) or shows an error popup. LAN
  polling itself only needs `config-srv.map` (the read codes), so offline
  operation works once files exist (INFERENCE from call sites: no network
  call on the polling path, controllers.js:6100-6140).

## 4. Update flow (verified)

1. On entering a device page the app reads `config-<id>.map`
   (controllers.js:836).
2. It calls `DeviceTypes/LastVersion` for the model's newest filemap
   (controllers.js:850).
3. On success it merges (`revisione_prod` carried over), rebuilds the
   server-command summary (`CF6` list, controllers.js:943/948), rewrites
   `config-<id>.map` (controllers.js:1033) and the derived files.
4. The version triple stored in the device record is what the app later uses
   for the next update check (INFERENCE from the `LastVersion?id=` call
   parameters).

## 5. Relevance for the independent library

- `config-srv.map` is the minimal runtime artefact: per device it holds the
  main-values register/code, the state/error codes and the protocol family
  — exactly what a polling loop needs.
- The full filemap is needed only for menu/parameter registration (entity
  generation), scaling (`pos_punto` lives in replies, not in the filemap),
  and model capability checks.
