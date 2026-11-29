#!/usr/bin/env bash
set -euo pipefail
PKG=com.puls.firstaid.rebuild.ui83.compactqa
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb shell svc wifi disable
adb shell svc data disable
: > compact-start.txt
: > compact-ready.txt
for n in 1 2 3; do
  adb shell am force-stop "$PKG"
  adb logcat -c
  echo "Cold start $n" | tee -a compact-start.txt
  adb shell am start -W -n "$PKG/com.puls.firstaid.rebuild.MainActivity" | tee -a compact-start.txt
  adb shell pidof "$PKG"
  ready=false
  for i in $(seq 1 45); do
    adb logcat -d -s PULS_QA:I -v brief > compact-current-ready.txt
    if grep -q 'UI_READY:true' compact-current-ready.txt; then ready=true; break; fi
    sleep 1
  done
  cat compact-current-ready.txt >> compact-ready.txt
  test "$ready" = true
done
adb shell dumpsys meminfo "$PKG" > compact-memory.txt
adb exec-out screencap -p > compact-home.png
