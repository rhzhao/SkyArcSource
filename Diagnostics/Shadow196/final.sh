set -e
export SKYARC_MOBILE_BUDGET=1 SKYARC_CASES=06,07 SKYARC_CONDITIONS="$T/conditions"
test_apple(){ cargo test --offline --locked --release -p sky-arc --lib --no-default-features --features apple-native "$@"; }
test_apple review_conditions -- --ignored --nocapture >"$T/conditions.log" 2>&1
test_apple -- --test-threads=1 > "$T/final-tests.log" 2>&1
bash "$T/test.sh" final
cargo test --offline --locked -p sky-arc --release --lib shaders_are_valid_even_without_a_gpu >"$T/dev-final.log" 2>&1
