#!/bin/bash
# Run current sources on a Duo simulator without consulting the archived app.
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
udid=$(/usr/bin/python3 - <<'PY'
import json, subprocess
devices = json.loads(subprocess.check_output(
    ["xcrun", "simctl", "list", "devices", "available", "-j"]))["devices"]
duos = [d for group in devices.values() for d in group
        if d.get("deviceTypeIdentifier") == "com.apple.CoreSimulator.SimDeviceType.iPhone-Duo"]
if not duos:
    raise SystemExit("请在 Xcode 的 Device Hub 添加 iPhone Duo 模拟器。")
print(max(duos, key=lambda d: (d["name"] == "SkyArc • iPhone Duo", d["state"] == "Booted"))["udid"])
PY
)
app=$(./build-flight.sh iphone-sim)
codesign --verify --deep --strict "$app"
xcrun simctl bootstatus "$udid" -b
hub="$(xcode-select -p)/../Applications/DeviceHub.app"
if [ -d "$hub" ]; then
    open "$hub"
else
    open -a Simulator --args -CurrentDeviceUDID "$udid"
fi
xcrun simctl install "$udid" "$app"
xcrun simctl launch --terminate-running-process "$udid" org.skyarc.flightlab
