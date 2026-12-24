#!/bin/bash
set -e
src=platform/Apple/FlightLab
for sdk in iphoneos iphonesimulator macosx; do
 case $sdk in
 iphoneos) os=ios17.0 ;;
 iphonesimulator) os=ios17.0-simulator ;;
 macosx) os=macos13.0 ;;
 esac
 xcrun --sdk "$sdk" swiftc -typecheck -sdk "$(xcrun --sdk "$sdk" --show-sdk-path)" -target "arm64-apple-$os" -parse-as-library -import-objc-header "$src/Game.h" "$src"/{MapTrace,FlightFX,Departure,Atlas,MapNotes,Display,SkyArc,TouchControls}.swift > /tmp/skyarc-01010/ts-$sdk.log 2>&1 || { grep -B2 -A3 'error:' /tmp/skyarc-01010/ts-$sdk.log |head -45; exit 1; }
 echo "pass: $sdk"
done
