set -e
export TMPDIR=$T/tmp SKYARC_NATIVE_OUT=$T/build197
. tools/rust-env.sh
for p in mac ios; do
 bash platform/Apple/build-native.sh $p >"$T/$p.log" 2>&1 || { tail -20 "$T/$p.log"; exit 1; }
done
cargo test -p sky-arc --lib --offline --locked --release shaders_are_valid_even_without_a_gpu >$T/dev.log 2>&1
cargo test -p sky-arc --offline --locked --release --no-default-features --features apple-native --lib -- --test-threads=1 >$T/last.log 2>&1
