set -e
export TMPDIR=$D/tmp
sim=${IOS_SIM:?set IOS_SIM}
xcrun simctl install "$sim" "$D/build203/iPhoneSimulator/SkyArc Apple.app"
xcrun simctl launch --terminate-running-process --stdout="$D/sim203.out" --stderr="$D/sim203.err" "$sim" org.skyarc.flightlab.apple --verify-tour
