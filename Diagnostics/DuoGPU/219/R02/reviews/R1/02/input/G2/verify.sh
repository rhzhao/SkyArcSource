#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p tmp
. ./env.sh
python3 -B check.py > static.log
rustfmt --edition 2021 --check cases.rs gb219.rs host_fixture.rs
rustfmt --edition 2021 --emit stdout tmp/trace.rs > tmp/trace_fmt.rs
rustc --edition 2021 -D warnings cases.rs -o tmp/cases
rustc --edition 2021 -D warnings tmp/host.rs -o tmp/host
tmp/cases > cases.log 2> counts.log
tmp/host >> cases.log 2>> counts.log
cat static.log cases.log
