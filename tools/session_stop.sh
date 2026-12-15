#!/bin/bash
# End of session: stop logcat, restore phone connectivity.
pkill -f "adb logcat" 2>/dev/null || true
adb shell settings put global http_proxy :0
adb reverse --remove tcp:8080 2>/dev/null || true
echo "--- proxy:"; adb shell settings get global http_proxy
echo "--- reverse:"; adb reverse --list
echo "--- phone connectivity restored."
