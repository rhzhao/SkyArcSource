set -eu
cd "$W"
. tools/rust-env.sh
export CARGO_TARGET_DIR="$TEMP_ROOT/analysis-target"
cd "$D/ops/ray"
if ! grep -q 'name = "falls"' check/Cargo.toml; then 
  printf '\n[[bin]]\nname = "falls"\npath = "src/falls.rs"\n' >>check/Cargo.toml
fi
if ! grep -q 'fn eastern_probe' check/src/world.rs; then
  printf '\npub fn eastern_probe() -> Mesh { let mut m=Mesh::default(); eastern_water(&mut m); m }\n' >>check/src/world.rs
fi
cp falls.rs check/src/falls.rs
cd "$TEMP_ROOT"
cargo run --bin falls --release --offline --manifest-path "$D/ops/ray/check/Cargo.toml"
