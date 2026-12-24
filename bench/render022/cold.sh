set -eu
. tools/rust-env.sh
export TMPDIR=$T/tmp SKYARC_MOBILE_BUDGET=1 SKYARC_CASES=06,07
test_apple(){ cargo test --offline --locked --release -p sky-arc --lib --no-default-features --features apple-native "$@"; }
for id in plain warm fine; do
 export SKYARC_CONDITIONS="$T/$id"
 unset SKYARC_FINE_CASTERS SKYARC_PREFLIGHT
 if [ "$id" != plain ]; then export SKYARC_PREFLIGHT=town-all; fi
 if [ "$id" = fine ]; then export SKYARC_FINE_CASTERS=1; fi
 test_apple review_conditions -- --ignored --nocapture >"$T/$id.log" 2>&1 || { tail -18 "$T/$id.log"; exit 1; }
 grep -E 'PRIME|PREP|triangles|result:' "$T/$id.log"
done
unset SKYARC_FINE_CASTERS SKYARC_PREFLIGHT
test_apple -- --test-threads=1 >"$T/tests.log" 2>&1
