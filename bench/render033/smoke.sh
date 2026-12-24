#!/bin/bash
set -euo pipefail
tag="$1"
bin=$(sed -n 's/^ *Running unittests .* (\(.*\))$/\1/p' "$H/logs/cpu-$tag.log"|tail -1)
test -x "$bin"
export S07_POINTS="$H/tests/mobile-f32x3.bin"
run_probe(){
  local name="$1" expected="$2";shift 2
  local output="$H/logs/smoke-$tag-$name.log"
  test ! -f "$output" || return 0
  S07_ARGS="$*" S07_WANT="$expected" "$bin" phone_s07_smoke --ignored --nocapture --test-threads=1 > "$output" 2>&1 || fail=1
  grep -E '07 |panicked|left:|right:|test result' "$output"|cut -c1-700
}
fail=0
run_probe dusk 2 --solar07 dusk --solar07-budget-mib 768
run_probe day 1 --solar07 day --solar07-budget-mib 768
run_probe tiny 0 --solar07 day --solar07-budget-mib 10
run_probe bad 0 --solar07 day --solar07-budget-mib abc
run_probe both 0 --solar07 both --solar07-budget-mib 768
run_probe ordinary 0
exit "$fail"
