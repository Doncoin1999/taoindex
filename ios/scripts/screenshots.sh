#!/bin/bash
# Takes App Store screenshots on the largest iPhone simulator (6.9-inch, 1320 x 2868).
# Usage: screenshots.sh path/to/TAOindex.app output-folder
set -euo pipefail
APP="$1"
OUT="$2"
BUNDLE=app.taoindex.TAOindex
mkdir -p "$OUT"

UDID=$(xcrun simctl list devices available -j | python3 -c '
import json, re, sys
devices = json.load(sys.stdin)["devices"]
best = None
for runtime, items in devices.items():
    m = re.search(r"iOS-(\d+)-(\d+)", runtime)
    if not m:
        continue
    version = (int(m.group(1)), int(m.group(2)))
    for d in items:
        if "Pro Max" in d["name"]:
            key = (version, d["name"])
            if best is None or key > best[0]:
                best = (key, d["udid"], d["name"], runtime)
if best is None:
    sys.exit("No Pro Max simulator found")
print(best[1])
print("Simulator:", best[2], best[3], file=sys.stderr)
')

xcrun simctl boot "$UDID" || true
xcrun simctl bootstatus "$UDID" -b
xcrun simctl ui "$UDID" appearance light
xcrun simctl status_bar "$UDID" override --time "9:41" --dataNetwork wifi --wifiMode active --wifiBars 3 \
  --cellularMode active --cellularBars 4 --batteryState charged --batteryLevel 100
xcrun simctl install "$UDID" "$APP"

shot() {
  local name=$1; shift
  xcrun simctl terminate "$UDID" "$BUNDLE" 2>/dev/null || true
  xcrun simctl launch "$UDID" "$BUNDLE" "$@"
  sleep 14
  xcrun simctl io "$UDID" screenshot "$OUT/$name.png"
  echo "Saved $name"
}

# A freshly booted simulator shows a few system banners in its first minute; wait them out.
sleep 60
# First launch downloads the data; give it one extra start so every shot has data.
xcrun simctl launch "$UDID" "$BUNDLE" -tab index
sleep 30

shot 1-index -tab index
shot 2-inputs -tab index -anchor drivers
shot 3-news -tab news
shot 4-x -tab x
shot 5-revenue -tab revenue
shot 6-widgets -widgets YES
shot 7-more -tab more

mkdir -p "$OUT/checks"
shot checks/sponsor-index -tab index -anchor drivers -previewSponsor YES
shot checks/sponsor-news -tab news -previewSponsor YES
shot checks/update-required -previewUpdate YES

xcrun simctl ui "$UDID" appearance dark
shot 8-index-dark -tab index
xcrun simctl ui "$UDID" appearance light
