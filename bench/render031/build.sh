#!/bin/bash
set -euo pipefail
V=/Volumes/SkyArcStorage
export D=$V/Diagnostics/Metal217 K=$V/Workspace/SkyArcEngine/bench/render031
export TMPDIR=$V/Temp/Metal217 CARGO_TARGET_DIR=$D/target
cd "$D/${2:-lab}"
. tools/rust-env.sh
export CARGO_NET_OFFLINE=true
name="${1:?}"
[[ $name =~ ^[a-zA-Z0-9_]+$ && ! -e $D/bin/$name ]]
# Reusing the dependency cache is fine, but Cargo may otherwise treat
# a *different checkout* with earlier mtimes as fresh. Force a fresh crate
# by using an isolated target for each app, including the event marker.
if [[ "${3:-}" == app ]];then
  export CARGO_TARGET_DIR="$D/target-apps/$name"
fi
args=(test -p sky-arc --locked --offline --release --no-default-features --features apple-native --lib --no-run)
if [[ "${3:-}" == "app" ]];then args=(build -p sky-arc --locked --offline --release --no-default-features --features apple-native --bin sky-apple); fi
cargo "${args[@]}" 2>&1 |tee "$D/logs/build-$name.log"
if [[ "${3:-}" == "app" ]]; then exe="$CARGO_TARGET_DIR/release/sky-apple";else exe=$(sed -n 's/.*Executable unittests src\/lib.rs (\(.*\))$/\1/p' "$D/logs/build-$name.log"|tail -1);fi
test -x "$exe"
if ! grep -q 'Compiling sky-arc ' "$D/logs/build-$name.log";then
  echo 'Missing checkout-specific Rust compilation. Refusing to register the executable.' >&2; exit 1
fi
cp -c "$exe" "$D/bin/$name"
shasum -a 256 "$D/bin/$name" |tee -a "$D/bin/INDEX"
