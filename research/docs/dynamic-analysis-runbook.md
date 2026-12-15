# Dynamic analysis session runbook (D-Connect / Zefiro 70)

Everything the researcher must run manually is in the single block in §1.
Everything else is prepared and will be driven by Pi once Docker access
works through those commands.

## 1. Researcher: start the environment (one block)

```bash
cd ~/code/dielle-research
sudo docker compose up -d mitmproxy tools
sudo docker compose ps
sudo docker compose exec -T tools adb devices -l
```

If `adb devices` does not list the Galaxy Z Flip6, accept the USB-debugging
prompt on the phone and re-run the last command.

## 2. Pi-driven steps (after §1 works)

1. `adb reverse tcp:8080 tcp:8080` — USB tunnel to mitmproxy.
2. `adb shell settings put global http_proxy 127.0.0.1:8080` — route app
   HTTP(S) through the tunnel.
3. Fetch the mitmproxy CA: `curl -x 127.0.0.1:8080 http://mitm.it` →
   researcher installs it (Android settings → install CA for user).
   EXPECTED LIMITATION (static evidence): D-Connect targets SDK 36 and its
   network_security_config does not trust user CAs, so HTTPS interception
   may fail with TLS errors. We will test first and record the failure mode
   if so. Even then, TLS metadata (SNI, timing) and logcat remain available.
4. Start logcat capture (filtered, redacted on save):
   `adb logcat -v time | grep -Ei 'console|cordovalog|okhttp|dielle'`.
5. Researcher opens D-Connect (manual login), opens the Zefiro 70, refreshes
   status, opens Info screen.
6. Pi analyses research/captures/dielle_inventory.jsonl + logcat, correlates
   with app actions, extracts model/product/firmware identifiers and, if
   present, the actual filemap into research/filemaps/ (gitignored).

## 3. Cleanup (Pi runs, or researcher if sudo needed)

**SESSION RESULT 2026-12-15**: interception CONFIRMED IMPOSSIBLE —
D-Connect failed TLS with CERT_AUTHORITY_INVALID even with the user CA
installed (see findings.md §12). No decrypted traffic will ever appear
here without root. Cleanup block:

```bash
sudo docker compose exec -T tools adb shell settings put global http_proxy :0
sudo docker compose exec -T tools adb reverse --remove tcp:8080
sudo docker compose exec -T tools sh -c 'pkill -f "adb logcat"' || true
```

## 4. Expected findings per app action

| App action | Expected network activity (from static analysis) |
|------------|--------------------------------------------------|
| Startup | POST /Token (if login cached, maybe none), device list, config file reads (local only) |
| Device list refresh | GET /api/Devices/SummaryClosed?ids[]=... |
| Open device | GET /api/DeviceTypes/LastVersion?id=... (NO auth header) |
| Status refresh | GET /api/Devices/Summary... + LAN TCP polls (invisible to mitmproxy) |
| Info screen | LAN TCP reads of state/error/info records (invisible to mitmproxy) |

## 5. Deliverables from a session

- research/captures/dielle_inventory.jsonl (sanitised endpoint inventory)
- research/filemaps/<timestamp>_<endpoint>.json (real filemap, redacted ids)
- Updated research/docs/{findings.md,filemap-lifecycle.md,protocol.md}
  with the observed values and the resolved protocol family.
