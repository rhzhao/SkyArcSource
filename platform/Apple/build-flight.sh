#!/bin/bash
# Builds the actual SwiftUI application, with the shared Rust/Metal renderer.
set -euo pipefail
cd "$(dirname "$0")/../.."
. ./tools/rust-env.sh
unset MACOSX_DEPLOYMENT_TARGET IPHONEOS_DEPLOYMENT_TARGET XROS_DEPLOYMENT_TARGET
out="${SKYARC_APP_DIR:-${TMPDIR:-/tmp}/skyarc-flight-$UID}"
src=platform/Apple/FlightLab
case "${1:-}" in
    iphone-sim) target=ios-sim; sdk=iphonesimulator; os=ios17.0-simulator; platform=iPhoneSimulator ;;
    vision-sim) target=visionos-sim; sdk=xrsimulator; os=xros2.0-simulator; platform=XRSimulator ;;
    iphone) target=ios; sdk=iphoneos; os=ios17.0; platform=iPhoneOS ;;
    vision) target=visionos; sdk=xros; os=xros2.0; platform=XROS ;;
    *) echo 'build-flight.sh iphone-sim | vision-sim | iphone | vision' >&2; exit 2 ;;
esac
app="$out/$1/SkyArc.app"
mkdir -p "$app"
if [[ "$target" == ios* ]]; then
    sources=("$src/Atlas.swift" "$src/MapNotes.swift" "$src/MapTrace.swift" "$src/FlightFX.swift"
             "$src/Departure.swift" "$src/Display.swift" "$src/TouchControls.swift" "$src/SkyArc.swift")
    cp "$src/Coast.jpg" "$src/Quad.jpg" "$app/"
else
    sources=("$src"/*.swift)
fi
archive=$(platform/Apple/compile-engine.sh "$sdk")
sdkPath=$(xcrun --sdk "$sdk" --show-sdk-path)
xcrun --sdk "$sdk" swiftc -sdk "$sdkPath" -target "arm64-apple-$os" -parse-as-library -O -whole-module-optimization \
    -Xlinker -dead_strip -import-objc-header "$src/Game.h" "${sources[@]}" "$archive" \
    -framework Metal -framework MetalKit -framework QuartzCore -framework UIKit -framework CoreGraphics \
    -o "$app/SkyArc"
if [[ "$target" == ios* ]]; then
    xcrun --sdk "$sdk" actool "$PWD/$src/Assets.xcassets" --compile "$(cd "$app" && pwd)" --platform "$sdk" \
        --target-device iphone --minimum-deployment-target 17.0 --app-icon AppIcon \
        --output-partial-info-plist "$out/$1/icons.plist" >&2
fi
python3 - "$app" "$platform" <<'PY'
import plistlib,sys
app,platform=sys.argv[1:]
xr=platform.startswith('XR')
p=dict(CFBundleExecutable='SkyArc',CFBundleIdentifier='org.skyarc.flightlab',CFBundlePackageType='APPL',
    CFBundleName='SkyArc',CFBundleDisplayName='SkyArc',CFBundleShortVersionString='0.9.4',CFBundleVersion='94',
    CFBundleInfoDictionaryVersion='6.0',CFBundleSupportedPlatforms=[platform],UIDeviceFamily=[7 if xr else 1],
    MinimumOSVersion='2.0' if xr else '17.0',LSRequiresIPhoneOS=True,UILaunchScreen={},
    UIApplicationSceneManifest=dict(UIApplicationSupportsMultipleScenes=xr))
if not xr:
    with open(app+"/../icons.plist","rb") as icons: p.update(plistlib.load(icons))
    p.update(CFBundleShortVersionString='0.10.10',CFBundleVersion='157',UISupportedInterfaceOrientations=['UIInterfaceOrientationLandscapeRight','UIInterfaceOrientationLandscapeLeft'],
             UIStatusBarHidden=True,UIRequiresFullScreen=True)
with open(app+'/Info.plist','wb') as f: plistlib.dump(p,f)
PY
if [[ "$target" == *-sim ]]; then
    codesign --force --sign - "$app"
    codesign --verify --strict "$app"
fi
echo "$app"
