set -e
export SKYARC_MOBILE_BUDGET=1 SKYARC_DUO_VIEWS=06,07,16,19,20,21,22,27,34,35,48,49 SKYARC_DUO_REVIEW="$T/$1"
cargo test -p sky-arc --offline --locked --release --no-default-features --features apple-native --lib duo_pulse -- --ignored --nocapture >"$T/$1.log" 2>&1 || { tail -24 "$T/$1.log"; exit 1; }
tail -6 "$T/$1.log"
