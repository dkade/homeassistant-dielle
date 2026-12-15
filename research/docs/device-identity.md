# Device identity and local authentication

Static analysis of Dielle APP 0.9.1. All statements are observations from
source unless marked (I) inference or (H) hypothesis.

## How the app identifies a stove

Known reference device (researcher-owned): Dielle Zefiro 70, appliance id
**<device-id>** (provided by the researcher; D-Connect branding of the same
4Heat platform). The official help center
(https://www.tiemmeelettronica.com/docs/4heathelpcenter/) confirms:
controller families 4HEAT (RS232+RS485), 4HEAT Lite (RS485), WiKEY, PinKEY;
the app Info screen shows the control-board product code and the Module
firmware version; the error list documents the map/dev/wid/cro local files
and UDP broadcast discovery without publishing any wire-protocol details.

Per-stove record persisted on the phone in
`cordova.file.dataDirectory` (via `LOGSERVICE`, e.g. controllers.js:19489):

```
{ HwType: '4Heat',            // device family ('lite' for Lite modules)
  id: <device id>,            // cloud/device identifier
  pin: <6-digit pin>,         // entered by the user during pairing
  nome: <name>,               // display name (from filemap.name if 'newdevice')
  tmin / tmax,                // thermostat limits
  ip: <lan ip>,               // last known LAN address
  cod: <codifica>,            // '1'=syevo / '2'=2ways family
  config4heat: [...],         // schedules/menus
  memoriaN: ... }             // runtime cache fields
```

Evidence: controllers.js:19489-19493, 19655, 19843; persisted through
`LOGSERVICE` (config-user.map for the account, per-device maps for stoves).

Fields used to build a per-model filemap download:
`GET https://wifi4heat.azurewebsites.net/api/Devices/FileMap?pin=<pin>&id=<id>`
with Bearer token (controllers.js:18900). Ownership is checked first against
`risultato.FullUserGroups` containing the user's `idFullUser`
(controllers.js:18874-18886); only then is the filemap fetched and cached
locally as `config-<id>.map` plus `config-srv.map` and `config-men<id>.map`
(controllers.js:14632, 6109; write sites in LOGSERVICE).

## Discovery on the LAN (verified)

- UDP broadcast `["CF4","0"]` to 255.255.255.255:6666; controller answers on
  UDP 5555 with a frame from which the app reads the device id (field 2) and
  its current IP (field 4) (controllers.js:5899, 6216-6224).
- During provisioning without DHCP the app sends `["CF4","1","<id>"]` and can
  simulate the response from a static IP (controllers.js:18646-18686).
- The controller can change its own IP; a `CF4` flag `2` answer during a
  command triggers the app to update the stored IP and resend
  (controllers.js:296-307).

## Local authentication requirements

- Static observation: no authentication, token, PIN or pairing handshake
  appears in any LAN TCP exchange; the PIN is used only in the cloud
  `FileMap` call. Pending live validation. (I) The controller accepts
  commands from any host on the LAN; all three upstream projects behave
  consistently with this.
- The app sends the first command ~500 ms after TCP connect, and treats one
  received datagram as the complete answer; nothing suggests a session or
  login state on the controller.

## Cloud dependency ladder

1. Local protocol availability: yes, plain TCP:80 + UDP 6666/5555, no auth
   observed (static observation).
2. Local communication after official pairing: yes — once `config-<id>.map`
   (the model filemap with read codes and on/off codes) is on the phone, the
   app polls and commands over LAN with no cloud call on that code path
   (controllers.js:220-281, 338-429) (V).
3. Completely cloud-independent operation (never paired / indefinitely
   offline): NOT possible with the official app, because the filemap is only
   downloadable from the cloud after an ownership check (V). Whether offline
   operation continues indefinitely after pairing remains a HYPOTHESIS.

(I) For an independent integration this means: one authorised filemap capture
per stove model is sufficient to operate offline forever afterwards; the
filemap is keyed by model+firmware (`codice_prod`, `versione_prod`,
`versione_filemap`), not by the individual stove. (H) Read codes follow the
families already published by the upstream projects (`I3000x…`), so a generic
filemap may be constructible without the cloud at all — to be confirmed in
Phase 003 against a real stove.

## What the integration must not do

- Extract credentials or the PIN from the user's phone.
- Bypass the cloud ownership check: the user must pair once through the
  official app (or provide their own filemap), and the integration should
  accept an exported filemap / explicit codes as configuration.
