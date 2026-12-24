#!/bin/bash
set -euo pipefail
W="$H/ui"
sim() { xcrun simctl --set "$W/devices" "$@"; }
mkdir -p "$W/devices"
if [ ! -f "$W/id" ]; then
    sim create 'SkyArc 020 • iPhone Duo' com.apple.CoreSimulator.SimDeviceType.iPhone-Duo com.apple.CoreSimulator.SimRuntime.iOS-27-2-iPhone19-4 >"$W/id.raw"
    grep -Ex '[A-Fa-f0-9-]{36}' "$W/id.raw" >"$W/id"
fi
id=$(cat "$W/id")
sim list devices | grep -F 'SkyArc 020 • iPhone Duo' | grep -F "$id" >/dev/null
sim bootstatus "$id" -b >"$W/boot.log"
app="$SSD/Diagnostics/skyarc-01010/b158/iphone-sim/SkyArc.app"
ver=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleVersion' "$app/Info.plist")
[[ $ver == 158 ]]
bundle=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$app/Info.plist")
sim install "$id" "$app"
for tag in L01 L03 L05 L08;do
    args=(--ui-test)
    if [ "$tag" == L03 ];then args+=(--drone);fi
    if [ "$tag" == L05 ];then args+=(--show-settings);fi
    [[ ! -f "$W/reference/$tag.png" ]]
    sim launch --terminate-running-process "$id" "$bundle" "${args[@]}"
    sleep 14
    sim io "$id" screenshot --display=3 "$W/reference/$tag.png"
done
sim terminate "$id" "$bundle"
sim shutdown "$id"
