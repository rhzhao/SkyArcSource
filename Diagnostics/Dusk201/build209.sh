set -e
export TMPDIR=$D/tmp SKYARC_NATIVE_OUT=$D/build209
. tools/rust-env.sh
bash "$D/compile" fit209
"$D/fit209.test" --test-threads=1 >"$D/tests209.log" 2>&1 || { tail -32 "$D/tests209.log"; exit 1; }
"$D/fit209.test" apple_pipelines --ignored --nocapture >"$D/pipelines209.log" 2>&1 || { tail -28 "$D/pipelines209.log"; exit 1; }
for p in ios mac sim; do
 bash platform/Apple/build-native.sh $p >"$D/${p}209.log" 2>&1 || { tail -30 "$D/${p}209.log"; exit 1; }
 tail -1 "$D/${p}209.log"
done
python3 -B "$D/bin209.py" iPhoneOS MacOSX iPhoneSimulator >"$D/binaries209.log"
