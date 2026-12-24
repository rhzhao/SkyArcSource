set -eu
cd "$W"
. tools/rust-env.sh
export CARGO_TARGET_DIR="$TEMP_ROOT/analysis-target"
cd "$D/ops/ray"
python3 prep.py
cd "$TEMP_ROOT"
cargo run --release --offline --manifest-path "$D/ops/ray/check/Cargo.toml"
