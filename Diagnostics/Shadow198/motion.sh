set -e
. tools/rust-env.sh
export TMPDIR="$D/tmp" SKYARC_MOBILE_BUDGET=1 SKYARC_TRIAL_MODE=motion SKYARC_CANDIDATES=N SKYARC_DUO_VIEWS=06,07,20,21,27,34,35,48,49 SKYARC_VARIANTS="$D/variants"
mkdir -p "$SKYARC_VARIANTS"
dir="$CARGO_TARGET_DIR/release/build/sky-arc/7d6fa18b57f73f00/out"
cp "$dir/hardware.metal" "$SKYARC_VARIANTS/A.metal"
cp "$dir/daylight.metal" "$SKYARC_VARIANTS/N0.metal"
cp "$dir/daylight.metal" "$SKYARC_VARIANTS/N1.metal"
cp "$dir/hardware.metal" "$SKYARC_VARIANTS/N2.metal"
cp "$dir/nocturnal.metal" "$SKYARC_VARIANTS/N3.metal"
for rep in 1 2 3;do
 export SKYARC_TRIAL_DIR="$D/motion$rep"
 "$D/ship.test" shader_cycle --ignored --nocapture >"$D/motion$rep.log" 2>&1 || { tail -10 "$D/motion$rep.log";exit 1; }
done
