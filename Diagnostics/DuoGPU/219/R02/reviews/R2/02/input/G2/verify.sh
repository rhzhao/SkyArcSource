#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p tmp
. ./env.sh
python3 -B check.py > static.log
rustfmt --edition 2021 --check cases.rs gb219.rs generation.rs sve_cases.rs sve219.rs
rustfmt --edition 2021 --config skip_children=true --emit stdout tmp/replay_trace.rs tmp/sve_trace.rs > tmp/trace_fmt.rs
rustc --edition 2021 -D warnings cases.rs -o tmp/cases
rustc --edition 2021 -D warnings sve_cases.rs -o tmp/sve_cases
tmp/cases > cases.log 2> counts.log
tmp/sve_cases >> cases.log 2>> counts.log
for mode in replay sve; do
    rustc --edition 2021 -D warnings "tmp/host_$mode.rs" -o "tmp/host_$mode"
    "tmp/host_$mode" >> cases.log 2>> counts.log
done
cat static.log cases.log
