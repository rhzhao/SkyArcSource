set -e
export TMPDIR=$D/tmp SKYARC_NATIVE_OUT=$D/build208
. tools/rust-env.sh
bash "$D/compile" fit208
"$D/fit208.test" --test-threads=1 >"$D/tests208.log" 2>&1 || { tail -32 "$D/tests208.log"; exit 1; }
"$D/fit208.test" apple_pipelines --ignored --nocapture >"$D/pipelines208.log" 2>&1 || { tail -28 "$D/pipelines208.log"; exit 1; }
for p in ios mac sim; do
 bash platform/Apple/build-native.sh $p >"$D/${p}208.log" 2>&1 || { tail -30 "$D/${p}208.log"; exit 1; }
 tail -1 "$D/${p}208.log"
done
python3 -B "$D/bin208.py" iPhoneOS MacOSX iPhoneSimulator >"$D/binaries208.log"
