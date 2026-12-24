set -eu
. tools/rust-env.sh
export SKYARC_MOBILE_BUDGET=1 SKYARC_D_BASE=1 SKYARC_VARIANTS="$T/variants" TMPDIR="$T/tmp"
run_sweep(){
 export SKYARC_TRIAL_DIR="$T/$1" SKYARC_TRIAL_MODE=$2 SKYARC_CANDIDATES=$3 SKYARC_DUO_VIEWS=$4
 cargo test -p sky-arc --offline --locked --release --no-default-features --features apple-native --lib shader_cycle -- --ignored --nocapture >"$T/$1.log" 2>&1 || { tail -22 "$T/$1.log"; exit 1; }
 tail -3 "$T/$1.log"
}
run_sweep "$@"
