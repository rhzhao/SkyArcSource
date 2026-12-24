set -e
export TMPDIR=$D/tmp SKYARC_NATIVE_OUT=$D/build200
. tools/rust-env.sh
bash "$D/compile" dual
"$D/dual.test" --test-threads=1 >"$D/tests200.log" 2>&1 || { tail -32 "$D/tests200.log"; exit 1; }
"$D/dual.test" apple_pipelines --ignored --nocapture >"$D/pipelines200.log" 2>&1 || { tail -28 "$D/pipelines200.log"; exit 1; }
for p in ios mac sim; do
 bash platform/Apple/build-native.sh $p >"$D/${p}200.log" 2>&1 || { tail -30 "$D/${p}200.log"; exit 1; }
 tail -1 "$D/${p}200.log"
done
python3 -B "$D/bin200.py" iPhoneOS MacOSX iPhoneSimulator >"$D/binaries200.log"
