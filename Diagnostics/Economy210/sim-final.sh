set -eu
sim=${IOS_SIM:?set IOS_SIM}
bundle=org.skyarc.flightlab.apple
app=$(xcrun simctl get_app_container "$sim" "$bundle" app)
test "$(plutil -extract CFBundleVersion raw "$app/Info.plist")" = 210
for p in 0 1; do
  tag="$D/sim/eco-live$p"
  xcrun simctl launch --terminate-running-process --stdout="$tag.out" --stderr="$tag.err" "$sim" "$bundle" --fly --quality 0 --period "$p" --verify
  for k in {1..45}; do if [ "$(grep -c "period=$p rt=false scale=false status=Completed" "$tag.err" || true)" -gt 30 ]; then break; fi; sleep 1; done
  tail -4 "$tag.err"
  sleep 1; name=01; if test "$p" = 1; then name=15; fi
  xcrun simctl io "$sim" screenshot --display=1 "$D/sim/eco-live-$name.png"
  xcrun simctl terminate "$sim" "$bundle"
done
