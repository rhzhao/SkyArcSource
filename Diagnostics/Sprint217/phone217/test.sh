set -e
cd "${WORKTREE:-$S}"
export CARGO_TARGET_DIR="$D/target" CARGO_NET_OFFLINE=true
. tools/rust-env.sh
base=(--release --locked --offline)
case "$1" in
  native) cargo test "${base[@]}" -p sky-arc --lib --no-default-features --features apple-native;;
  dev) cargo test "${base[@]}" -p sky-arc --features arc49;;
  normal) cargo test "${base[@]}" -p sky-arc;;
  orig) cargo test "${base[@]}" -p sky-arc --lib --no-default-features --features apple-native;;
  flight) cargo test "${base[@]}" -p sky-view -p sky-sim -p sky-aero -p sky-replay --features sky-sim/arc49,sky-view/arc49;;
esac
