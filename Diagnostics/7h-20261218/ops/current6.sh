#!/bin/bash
set -euo pipefail
W="$H/ui"
sim() { xcrun simctl --set "$W/devices" "$@"; }
id=$(cat "$W/id")
sim list devices | grep -F 'SkyArc 020 • iPhone Duo' | grep -F "$id" >/dev/null
app="$W/app/iPhoneSimulator/SkyArc Apple.app"
p=/usr/libexec/PlistBuddy
[[ $("$p" -c 'Print :CFBundleVersion' "$app/Info.plist") == 192 ]]
bundle=$("$p" -c 'Print :CFBundleIdentifier' "$app/Info.plist")
dest="$W/$1"
mkdir "$dest"
sim bootstatus "$id" -b >"$dest/boot.log"
trap 'sim shutdown "$id" || true' EXIT
sim install "$id" "$app"
for tag in S01 S03 S08 S34; do
    args=(--fly)
    if [ "$tag" == S03 ];then args+=(--drone);fi
    if [ "$tag" == S08 ];then args+=(--cold);fi
    if [ "$tag" == S34 ];then args+=(--period 2);fi
    sim launch --stdout="$dest/out" --stderr="$dest/err" --terminate-running-process "$id" "$bundle" "${args[@]}"
    sleep 36
    sim io "$id" screenshot --display=1 "$dest/$tag.png"
    sips -Z 660 "$dest/$tag.png" --out "$W/preview/v6-$tag.png" >/dev/null
done
sim terminate "$id" "$bundle"
