#!/bin/bash
set -euo pipefail
key="$H/cache/key-$1"
mkdir "$key"
export TMPDIR="$key" OUT="$key"
shasum -a 256 graphics/src/world/proxy{,_replay}.rs "$B"/proxy/{scenario.rs,measure.rs,oracle/*.rs,metal/*.rs} >"$key/shasums"
rustc --edition 2021 --test -O graphics/src/world/proxy.rs -o "$key/proxy_unit"
rustc --edition 2021 --test -O "$B/proxy/scenario.rs" -o "$key/proxy_scenario"
"$key/proxy_unit" >"$key/unit.txt"
"$key/proxy_scenario" >"$key/scenario.txt" || { tail -24 "$key/scenario.txt"; exit 1; }
bash "$B/proxy/oracle/run.sh" > "$key/oracle.log"
SKYARC_PROXY_OUT="$key/kovik" cargo test --locked -p sky-arc --release --lib kovik_proxy_replay -- --include-ignored --nocapture > "$key/kovik.log" 2>&1 || { tail -12 "$key/kovik.log";exit 1; }
for run in "$2" "$3"; do bash "$H/ops/check-proxy.sh" "$run"; done
cmp "$H/cache/metal$2/rays.csv" "$H/cache/metal$3/rays.csv"
shasum -a 256 "$H/cache/metal$2/rays.csv" "$H/cache/metal$3/rays.csv" >> "$key/shasums"
grep -hE '(^SUMMARY |test result:)' "$key/"{unit.txt,scenario.txt,oracle.log,kovik.log} "$H/cache/metal$3/check.log"
