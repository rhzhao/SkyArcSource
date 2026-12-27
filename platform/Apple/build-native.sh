#!/bin/bash
# First standalone Rust / Metal target. Never invokes an older host or installs to a device.
set -euo pipefail
cd "$(dirname "$0")/../.."
. ./tools/rust-env.sh
# A frozen diagnostic checkout can have the same package/version as a
# release. Cargo's shared output may then contain the other checkout's
# executable even if both produced identical hardware.metal sources.
source_id=$(pwd -P | shasum -a 256 | cut -c1-20)
export CARGO_TARGET_DIR="$CARGO_TARGET_DIR/native-$source_id"
unset IPHONEOS_DEPLOYMENT_TARGET
out="${SKYARC_NATIVE_OUT:-$HOME/Applications/SkyArc-Apple}"
case "${2:-}" in
 --arc49) echo "This source distribution contains Arc07." >&2; exit 2;;
 ""|--arc07-only) features=apple-native;;
 *) echo 'usage: build-native.sh mac|sim|ios [--arc07-only]' >&2; exit 2;;
esac
args=(--release --locked -p sky-arc --no-default-features --features "$features" --bin sky-apple)
assets="$PWD/platform/Apple/FlightLab/Assets.xcassets"
mkdir -p "$out"
case "${1:-mac}" in
 mac) platform=MacOSX; bin="$CARGO_TARGET_DIR/release/sky-apple";;
 sim|ios)
  unset MACOSX_DEPLOYMENT_TARGET
  export IPHONEOS_DEPLOYMENT_TARGET=17.0
  platform=iPhoneOS; target=aarch64-apple-ios; sdk=iphoneos
  if [[ $1 == sim ]];then target+=-sim; sdk=iphonesimulator; platform=iPhoneSimulator;fi
  # Pin Apple's linker to the selected platform, even when the host
  # compiler defaults to the macOS sysroot under a non-Xcode shell.
  export SDKROOT="$(xcrun --sdk "$sdk" --show-sdk-path)"
  test -d "$SDKROOT/System/Library/Frameworks/UIKit.framework"
  if [[ "$platform" == iPhoneOS ]]; then
    export CARGO_TARGET_AARCH64_APPLE_IOS_LINKER="$(xcrun --sdk "$sdk" --find clang)"
  else
    export CARGO_TARGET_AARCH64_APPLE_IOS_SIM_LINKER="$(xcrun --sdk "$sdk" --find clang)"
  fi
  args+=(--target "$target"); bin="$CARGO_TARGET_DIR/$target/release/sky-apple";;
 *) exit 2;;
esac
: "${SKYARC_A1_PACK:?run the macOS a1-bake tool with a new output folder first}"
test -s "$SKYARC_A1_PACK/index.json"
cargo build "${args[@]}"
work=$(mktemp -d "$out/.build.XXXXXX")
trap 'rm -rf "$work"' EXIT
app="$work/SkyArc Apple.app"
if [[ "$platform" == MacOSX ]]; then
  contents="$app/Contents"
  mkdir -p "$contents/MacOS" "$contents/Resources" "$work/SkyArc.iconset"
  cp "$bin" "$contents/MacOS/SkyArcApple"
  for edge in 16 32 128 256 512;do
   for ratio in 1 2;do suffix=""; if [[ $ratio == 2 ]];then suffix=@2x;fi
    sips -Z $((edge*ratio)) "$assets/AppIcon.appiconset/SkyArc.png" --out "$work/SkyArc.iconset/icon_${edge}x${edge}$suffix.png" >/dev/null
   done
  done
  iconutil -c icns "$work/SkyArc.iconset" -o "$contents/Resources/SkyArc.icns"
else
  contents="$app"
  mkdir -p "$contents"
  cp "$bin" "$app/SkyArcApple"
  xcrun --sdk "$sdk" actool "$assets" --compile "$app" --platform "$sdk" --target-device iphone --minimum-deployment-target 17.0 --app-icon AppIcon --output-partial-info-plist "$work/icons.plist" >&2
fi
python3 - "$contents" "$platform" "$work" <<'PY'
import plistlib,sys,re
contents,platform,work=sys.argv[1:]
version=re.search(r'^version = "(.*)"',open('graphics/Cargo.toml').read(),re.M)[1]
build=re.search(r'^apple_build = ([0-9]+)$',open('graphics/Cargo.toml').read(),re.M)[1]
p=dict(CFBundleExecutable="SkyArcApple",CFBundleIdentifier="org.skyarc.flightlab.apple",CFBundlePackageType="APPL",
 CFBundleDisplayName="SkyArc Apple",CFBundleName="SkyArc Apple",CFBundleVersion=build,CFBundleShortVersionString=version,CFBundleInfoDictionaryVersion="6.0", CFBundleSupportedPlatforms=[platform])
if platform=="MacOSX":
 p.update(NSHighResolutionCapable=True,NSPrincipalClass="NSApplication",LSMinimumSystemVersion="13.0",CFBundleIconFile="SkyArc.icns")
else:
 p.update(plistlib.load(open(work+"/icons.plist","rb")))
 p.update(UIDeviceFamily=[1],MinimumOSVersion="17.0",LSRequiresIPhoneOS=True,UILaunchScreen={},UIApplicationSceneManifest=dict(UIApplicationSupportsMultipleScenes=False,UISceneConfigurations=dict(UIWindowSceneSessionRoleApplication=[dict(UISceneConfigurationName="Default",UISceneDelegateClassName="SkyArcSceneDelegate",UISceneClassName="UIWindowScene")])),
  UISupportedInterfaceOrientations=["UIInterfaceOrientationLandscapeRight","UIInterfaceOrientationLandscapeLeft"],UIStatusBarHidden=True,UIRequiresFullScreen=True)
with open(contents+'/Info.plist','wb') as f:plistlib.dump(p,f)
PY
res="$contents"
if [[ "$platform" == MacOSX ]];then res="$contents/Resources";fi
python3 - "$SKYARC_A1_PACK" "$res/Arc294" <<'PACK'
import json, pathlib, shutil, sys
src, dst=map(pathlib.Path,sys.argv[1:])
info=json.loads((src/'index.json').read_bytes())
parts=info["parts"]
if len(parts)!=34 or len(info['sources'])!=24:raise SystemExit('incomplete 294 package')
dst.mkdir()
for name, metadata in parts.items():
    if not name.isalnum():raise SystemExit('invalid part name')
    part=src/(name+'.bin')
    if part.is_symlink() or not part.is_file() or part.stat().st_size!=metadata['bytes']:raise SystemExit(f'bad {part.name}')
    shutil.copyfile(part,dst/part.name)
PACK
if [[ "$platform" != iPhoneOS ]];then
 xattr -cr "$app"
 codesign --force --sign - "$app"
 codesign --verify --strict "$app"
fi
dest="$out/$platform/SkyArc Apple.app"
mkdir -p "$out/$platform"
if [[ -d "$dest" ]];then mv "$dest" "$work/old.app";fi
mv "$app" "$dest"
echo "$dest"
