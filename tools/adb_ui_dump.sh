#!/usr/bin/env bash
# Capture a fresh, parseable Android accessibility tree, even during cold startup.
# Usage: bash tools/adb_ui_dump.sh native-startup.xml
set -euo pipefail
out="${1:?output XML required}"
case "$out" in native-*.xml) ;; *) echo "Invalid diagnostic output path" >&2; exit 2;; esac
remote="/sdcard/puls-qa-window.xml"
tmp="${out}.tmp"
trap 'rm -f "$tmp"' EXIT
rm -f "$out"
for attempt in $(seq 1 8); do
  rm -f "$tmp"
  if adb shell rm -f "$remote" &&
     adb shell uiautomator dump "$remote" &&
     adb pull "$remote" "$tmp" &&
     python3 -c 'import sys, xml.etree.ElementTree as ET; r=ET.parse(sys.argv[1]).getroot(); assert r.tag=="hierarchy" and any(n.tag=="node" for n in r)' "$tmp"; then
    mv "$tmp" "$out"
    exit 0
  fi
  echo "Accessibility tree not ready (attempt $attempt/8)" >&2
  sleep 2
done
# Preserve evidence; never convert a failed UI assertion to success.
adb logcat -d -b crash > "${out%.xml}-crash.txt" || true
adb shell dumpsys window > "${out%.xml}-window.txt" || true
adb exec-out screencap -p > "${out%.xml}-failed.png" || true
exit 1
