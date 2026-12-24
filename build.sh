#!/bin/sh
set -eu
cd "$(dirname "$0")"
case "${1:-mac}" in
  mac) destination='platform=macOS,arch=arm64' ;;
  sim) destination='generic/platform=iOS Simulator' ;;
  ios) destination='generic/platform=iOS' ;;
  *) echo 'usage: ./build.sh [mac|sim|ios]'; exit 1 ;;
esac
xcodebuild -quiet -project SkyArc.xcodeproj -scheme SkyArc -configuration Release -derivedDataPath "$PWD/.build/Xcode" -destination "$destination" CODE_SIGNING_ALLOWED=NO build
