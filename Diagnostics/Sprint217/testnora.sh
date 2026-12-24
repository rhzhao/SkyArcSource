set -e
cd "$S"
export CARGO_TARGET_DIR="$D/target" CARGO_NET_OFFLINE=true
. tools/rust-env.sh
export SKYARC_NORA_TRACK="$D/nora/$1.csv"
cargo test -p sky-arc --release --offline --locked --no-default-features --features apple-native --lib continuous_nora -- --nocapture
cd "$D/jobs/NORAroofs"
python3 -B roofs.py track "$SKYARC_NORA_TRACK" --margin 3
