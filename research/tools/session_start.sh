#!/bin/bash
# Dielle dynamic-analysis session: USB tunnel + proxy + logcat capture.
# Run from the repo root:  sudo docker compose exec -T tools /bin/bash /tools/session_start.sh
set -e
adb reverse tcp:8080 tcp:8080
adb shell settings put global http_proxy 127.0.0.1:8080
echo "--- reverse:"; adb reverse --list
echo "--- proxy:"; adb shell settings get global http_proxy
echo "--- devices:"; adb devices -l
# start a background logcat capture inside the container (persisted via /research)
adb logcat -c
nohup adb logcat -v time > /research/captures/session_logcat.txt 2>&1 &
echo "--- logcat capture started (pid $!)"
