set -e
export TMPDIR=$D/tmp
sim=${IOS_SIM:?set IOS_SIM}
xcrun simctl boot "$sim"
xcrun simctl bootstatus "$sim" >"$D/simboot.log"
