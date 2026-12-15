#!/bin/bash
# Emulator setup for D-Connect dynamic analysis. Self-logging version:
# all output goes to /research/captures/emulator_setup.log (container-side
# redirect, so no host tee buffering issues).
exec > /research/captures/emulator_setup.log 2>&1
set -x
export PATH=$PATH:/opt/android-sdk/platform-tools:/opt/android-sdk/emulator

echo "=== 0. device state ($(date)) ==="
timeout 20 adb devices -l || echo "adb devices timed out"

echo "=== 1. CA (push to emulator via adb) ==="
adb push /research/captures/mitmproxy-ca.pem /data/local/tmp/mitmproxy-ca.pem
adb shell ls -la /data/local/tmp/mitmproxy-ca.pem || { echo "CA push failed"; exit 1; }

echo "=== 2. root + verity ==="
adb root
sleep 3
timeout 20 adb devices -l
adb disable-verity 2>&1 || adb shell avbctl disable-verity 2>&1 || echo "verity step skipped"
adb reboot || echo "reboot failed"
sleep 30
timeout 30 adb wait-for-device || echo "wait-for-device timed out"
sleep 20
adb root
sleep 3
adb remount 2>&1 || echo "remount failed"

echo "=== 3. system CA ==="
HASH=$(openssl x509 -inform PEM -subject_hash_old -in /data/local/tmp/mitmproxy-ca.pem | head -1)
echo "cert hash: $HASH"
adb shell "mount -o rw,remount /" 2>&1 || true
adb shell "mount -o rw,remount /system" 2>&1 || true
adb push /data/local/tmp/mitmproxy-ca.pem /system/etc/security/cacerts/$HASH.0
adb shell "chmod 644 /system/etc/security/cacerts/$HASH.0"
adb shell "ls -la /system/etc/security/cacerts/$HASH.0"

echo "=== 4. reboot to load CA ==="
adb reboot
sleep 40
timeout 30 adb wait-for-device || echo "wait-for-device timed out"
sleep 20

echo "=== 5. proxy ==="
adb shell settings put global http_proxy dielle-mitmproxy:8080
adb shell settings get global http_proxy

echo "=== 6. install D-Connect ==="
cd /research/apk
adb install-multiple -r base.apk split_config.en.apk split_config.pt.apk split_config.xxhdpi.apk && echo "INSTALL OK" || echo "INSTALL FAILED"

echo "=== 7. launch ==="
adb shell am start -n com.ionicframework.dielle389999/.MainActivity
sleep 5
adb shell "dumpsys activity activities | grep -i dielle | head -5"

echo "=== DONE ($(date)) — researcher: http://localhost:6080 ==="
