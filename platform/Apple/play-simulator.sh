#!/bin/bash
# Launch either arm64 simulator app from the portable package or a source checkout.
set -euo pipefail
cd "$(dirname "$0")"
case "${1:-}" in
    iphone-sim|vision-sim) kind="$1" ;;
    *) echo "Usage: ./play-simulator.sh iphone-sim|vision-sim [UDID]" >&2; exit 2 ;;
esac
archive="SkyArc-Simulators-0.9.3.zip"
if [ -d "$kind/SkyArc.app" ]; then
    app="$PWD/$kind/SkyArc.app"
elif [ -f "$archive" ]; then
    tmp=$(mktemp -d "${TMPDIR:-/tmp}/skyarc-sim.XXXXXXXX")
    ditto -x -k "$archive" "$tmp"
    app="$tmp/$kind/SkyArc.app"
else
    app=$(./build-flight.sh "$kind")
fi
codesign --verify --deep "$app"
udid="${2:-}"
if [ -z "$udid" ]; then
    udid=$(python3 - "$kind" <<'PY'
import sys, subprocess, json
vision = sys.argv[1]=='vision-sim'
devices=json.loads(subprocess.check_output(['xcrun','simctl','list','devices','available','-j']))['devices']
models=[]
for runtime,items in devices.items():
    if ('.xrOS-' if vision else '.iOS-') not in runtime: continue
    for d in items:
        if ('Vision' if vision else 'iPhone') not in d['name']:continue
        tested=('26-5' in runtime and vision) or ('27-0' in runtime and d['name']=='iPhone 18 Pro')
        models.append((tested if vision else d['state']=='Booted',
                       d['state']=='Booted' if vision else tested,runtime,d['name'],d['udid']))
if not models:sys.exit("No matching Apple simulator is installed.")
print(max(models)[-1])
PY
)
fi
xcrun simctl bootstatus "$udid" -b
open -a Simulator --args -CurrentDeviceUDID "$udid"
xcrun simctl install "$udid" "$app"
xcrun simctl launch --terminate-running-process "$udid" org.skyarc.flightlab
