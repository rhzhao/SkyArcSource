set -e
export TMPDIR=$D/tmp SKYARC_NATIVE_OUT=$D/build203
. tools/rust-env.sh
bash "$D/compile" dual
"$D/dual.test" --test-threads=1 >"$D/tests203.log" 2>&1 || { tail -32 "$D/tests203.log"; exit 1; }
"$D/dual.test" apple_pipelines --ignored --nocapture >"$D/pipelines203.log" 2>&1 || { tail -28 "$D/pipelines203.log"; exit 1; }
for p in ios mac sim; do
 bash platform/Apple/build-native.sh $p >"$D/${p}203.log" 2>&1 || { tail -30 "$D/${p}203.log"; exit 1; }
 tail -1 "$D/${p}203.log"
done
python3 -B "$D/bin203.py" iPhoneOS MacOSX iPhoneSimulator >"$D/binaries203.log"
