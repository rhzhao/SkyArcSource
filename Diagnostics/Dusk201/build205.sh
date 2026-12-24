set -e
export TMPDIR=$D/tmp SKYARC_NATIVE_OUT=$D/build205
. tools/rust-env.sh
bash "$D/compile" fit205
"$D/fit205.test" --test-threads=1 >"$D/tests205.log" 2>&1 || { tail -32 "$D/tests205.log"; exit 1; }
"$D/fit205.test" apple_pipelines --ignored --nocapture >"$D/pipelines205.log" 2>&1 || { tail -28 "$D/pipelines205.log"; exit 1; }
for p in ios mac sim; do
 bash platform/Apple/build-native.sh $p >"$D/${p}205.log" 2>&1 || { tail -30 "$D/${p}205.log"; exit 1; }
 tail -1 "$D/${p}205.log"
done
python3 -B "$D/bin205.py" iPhoneOS MacOSX iPhoneSimulator >"$D/binaries205.log"
