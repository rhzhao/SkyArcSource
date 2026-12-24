#!/bin/bash
# run.sh <out prefix> "<x,y;x,y>" [launch arguments | -] [wait seconds]
cd "$(dirname "$0")"; export TMPDIR="$PWD/../tmp" TEST_RUNNER_APP=org.skyarc.flightlab.apple TEST_RUNNER_OUT="$PWD/$1" TEST_RUNNER_TAPS="$2" TEST_RUNNER_WAIT="${4:-8}"
[[ "${3:--}" != - ]] && export TEST_RUNNER_LAUNCH="$3"
xcodebuild test-without-building -xctestrun dd/Build/Products/Taps_*.xctestrun -destination "platform=iOS Simulator,id=${IOS_SIM:?set IOS_SIM}" > "$1.log" 2>&1; grep -E "error:|TEST EXECUTE" "$1.log" | head -5
