set -eu
sim=${IOS_SIM:?set IOS_SIM}
bundle=org.skyarc.flightlab.apple
app=$(xcrun simctl get_app_container "$sim" "$bundle" app)
test "$(plutil -extract CFBundleVersion raw "$app/Info.plist")" = 210
data=$(xcrun simctl get_app_container "$sim" "$bundle" data)
mkdir -p "$D/sim"
for arm in E R; do
  quality=0
  if test "$arm" = R; then quality=1; fi
  for period in 0 1; do
    run="eco210$arm$period-$1"; out="$D/sim/$run"
    xcrun simctl launch --terminate-running-process --stdout="$out.out" --stderr="$out.err" "$sim" "$bundle" --quality "$quality" --rt-off --duo photos --only-period "$period" --run "$run"
    for k in {1..140}; do if grep -q 'Duo done' "$out.err"; then break; fi; sleep 1; done
    tail -5 "$out.err"
    grep -q 'Duo done rows=14 interrupted=false' "$out.err"
    cp -R "$data/Documents/SkyTrials/$run" "$out"
    xcrun simctl terminate "$sim" "$bundle" || true
  done
done
