set -eu
p="$D/phone217"
app="$p/build/iPhoneSimulator/SkyArc Apple.app"
BID=org.skyarc.flightlab.apple
[[ "$(xcrun simctl list devices |grep "$SIM")" == *"SkyArc • iPhone Duo"*"(Booted)"* ]]
xcrun simctl install "$SIM" "$app"
installed=$(xcrun simctl get_app_container "$SIM" "$BID" app)
test "$(plutil -extract CFBundleVersion raw "$installed/Info.plist")" = 217
echo sim-build-217
xcrun simctl launch --terminate-running-process --stdout="$p/sim-tour.out" --stderr="$p/sim-tour.err" "$SIM" "$BID" --verify-tour
for i in {1..100};do
 if grep -q 'Apple tour complete' "$p/sim-tour.err";then break;fi
 if grep -q 'panicked' "$p/sim-tour.err";then break;fi
 sleep .4
done
xcrun simctl terminate "$SIM" "$BID" || true
grep -q 'Apple tour complete' "$p/sim-tour.err"
grep 'selected aircraft=' "$p/sim-tour.err"
