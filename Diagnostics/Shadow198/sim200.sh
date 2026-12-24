set -e
export TMPDIR=$D/tmp
sim=${IOS_SIM:?set IOS_SIM}
xcrun simctl install "$sim" "$D/build200/iPhoneSimulator/SkyArc Apple.app"
xcrun simctl launch --terminate-running-process --stdout="$D/sim200.out" --stderr="$D/sim200.err" "$sim" org.skyarc.flightlab.apple --verify-tour
