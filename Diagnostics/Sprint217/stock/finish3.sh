export CARGO_TARGET_DIR="$P/target"
. tools/rust-env.sh
cargo test -p sky-arc --locked --offline --release --no-default-features --features apple-native --lib --no-run 2>&1 | tee "$P/replay3b-build.log"
exe=$(sed -n 's/.*Executable unittests src\/lib.rs (\(.*\))$/\1/p' "$P/replay3b-build.log" | tail -1)
test -x "$exe"
cp -c "$exe" "$P/replay3"
