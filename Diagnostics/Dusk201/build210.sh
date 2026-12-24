set -e
export TMPDIR=$D/tmp SKYARC_NATIVE_OUT=$D/build210
. tools/rust-env.sh
bash "$D/compile" fit210
"$D/fit210.test" --test-threads=1 >"$D/tests210.log" 2>&1 || { tail -32 "$D/tests210.log"; exit 1; }
"$D/fit210.test" apple_pipelines --ignored --nocapture >"$D/pipelines210.log" 2>&1 || { tail -28 "$D/pipelines210.log"; exit 1; }
for p in ios mac sim; do
 bash platform/Apple/build-native.sh $p >"$D/${p}210.log" 2>&1 || { tail -30 "$D/${p}210.log"; exit 1; }
 tail -1 "$D/${p}210.log"
done
python3 -B "$D/bin210.py" iPhoneOS MacOSX iPhoneSimulator >"$D/binaries210.log"
