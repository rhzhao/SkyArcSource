set -e
export TMPDIR=$D/tmp
sim=${IOS_SIM:?set IOS_SIM}
xcrun simctl install "$sim" "$D/build198/iPhoneSimulator/SkyArc Apple.app"
xcrun simctl launch --terminate-running-process --stdout="$D/sim.out" --stderr="$D/sim.err" "$sim" org.skyarc.flightlab.apple --verify-tour
