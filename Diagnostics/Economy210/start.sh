set -eu
cd "$D/bench210"
export CARGO_TARGET_DIR="$D/target" SKYARC_MOBILE_BUDGET=1
python3 "$D/inject.py"
bash "$D/compile" eco
for mode in photo still stage move; do
  MODE="$mode" ECO="$D/$mode" "$D/eco.test" eco210_profile --ignored --nocapture >"$D/$mode.log" 2>&1 || { tail -18 "$D/$mode.log"; exit 2; }
  tail -4 "$D/$mode.log"
done
