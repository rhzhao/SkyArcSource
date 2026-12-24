set -e
export TMPDIR=$D/tmp SKYARC_NATIVE_OUT=$D/build198
. tools/rust-env.sh
cargo test -p sky-arc --lib --offline --locked --release shaders_are_valid_even_without_a_gpu >"$D/dev.log" 2>&1 || { tail -20 "$D/dev.log"; exit 1; }
bash "$D/compile" ship
"$D/ship.test" --test-threads=1 >"$D/tests.log" 2>&1 || { tail -32 "$D/tests.log"; exit 1; }
"$D/ship.test" apple_pipelines --ignored --nocapture >"$D/pipelines.log" 2>&1 || { tail -28 "$D/pipelines.log"; exit 1; }
for p in ios mac sim; do
 bash platform/Apple/build-native.sh $p >"$D/$p.log" 2>&1 || { tail -20 "$D/$p.log"; exit 1; }
 tail -1 "$D/$p.log"
done
