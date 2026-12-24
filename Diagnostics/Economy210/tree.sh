set -eu
cd "$D/bench210"
export CARGO_TARGET_DIR="$D/target" SKYARC_MOBILE_BUDGET=1
python3 "$D/inject.py"
python3 "$D/tree.py"
bash "$D/compile" leaf
ECO="$D/leaf" MODE=tree "$D/leaf.test" eco210_profile --ignored --nocapture >"$D/leaf.log" 2>&1 || { tail -20 "$D/leaf.log"; exit 2; }
tail -5 "$D/leaf.log"
