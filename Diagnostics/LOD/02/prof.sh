#!/bin/bash
# Unit tests, build, then sample one page build. usage: LOD_HOME=.. prof.sh <page>
. "$(dirname "$0")/env.sh"
(cd $K/sky-lod; CARGO_TARGET_DIR=$L/target/lab cargo test --release --lib 2>&1 | grep -E "^error|test result|FAILED|panicked" -A7 | head -50)
(cd $K/lab; CARGO_TARGET_DIR=$L/target/lab cargo build --release 2>&1 | grep -E "^error" -A8)
cd $L; mkdir -p tmp/prof
target/lab/release/lodlab build data/pages tmp/prof/lod2 $1 > tmp/prof/p.csv & p=$!; sleep 0.5; sample $p 2 -file tmp/prof/p.sample >/dev/null 2>&1; wait $p
head -8 tmp/prof/p.csv; grep -A9 "Sort by top of stack" tmp/prof/p.sample | cut -c1-110
( time target/lab/release/lodlab build data/pages tmp/prof/lod2 $1 >/dev/null ) 2>&1 | tail -2; uptime
