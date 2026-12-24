#!/bin/bash
set -eu
p="$D/phone217"
cd "$p/src217"
export WORKTREE="$PWD"
shasum -a 256 -c "$p/src.sha256" > "$p/check-final-source.log"
for mode in normal dev orig flight native;do
  log="$p/check-final-$mode.log"
  test ! -e "$log"
  bash "$p/test.sh" "$mode" > "$log" 2>&1 || { tail -15 "$log"; exit 1; }
  grep 'test result:' "$log"
done
. tools/rust-env.sh
export CARGO_TARGET_DIR="$D/target" CARGO_NET_OFFLINE=true
cargo test --release --locked --offline -p sky-view -p sky-sim -p sky-aero -p sky-replay > "$p/check-final-base.log" 2>&1
grep 'test result:' "$p/check-final-base.log"
