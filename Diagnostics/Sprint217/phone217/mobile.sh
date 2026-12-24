set -eu
P="$D/phone217"
case "$1" in
 ios) sdk=iphoneos; platform=iPhoneOS; export CARGO_TARGET_AARCH64_APPLE_IOS_LINKER="$(xcrun --sdk iphoneos --find clang)" ;;
 sim) sdk=iphonesimulator; platform=iPhoneSimulator; export CARGO_TARGET_AARCH64_APPLE_IOS_SIM_LINKER="$(xcrun --sdk iphonesimulator --find clang)" ;;
esac
export SDKROOT="$(xcrun --sdk "$sdk" --show-sdk-path)"
echo "$SDKROOT"
test -d "$SDKROOT/System/Library/Frameworks/UIKit.framework"
bash "$P/build.sh" "$1"
python3 -B "$P/check-package.py" "$platform" > "$P/packages-$1.log"
