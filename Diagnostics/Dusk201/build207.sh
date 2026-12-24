set -e
export TMPDIR=$D/tmp SKYARC_NATIVE_OUT=$D/build207
. tools/rust-env.sh
bash "$D/compile" fit207
"$D/fit207.test" --test-threads=1 >"$D/tests207.log" 2>&1 || { tail -32 "$D/tests207.log"; exit 1; }
"$D/fit207.test" apple_pipelines --ignored --nocapture >"$D/pipelines207.log" 2>&1 || { tail -28 "$D/pipelines207.log"; exit 1; }
for p in ios mac sim; do
 bash platform/Apple/build-native.sh $p >"$D/${p}207.log" 2>&1 || { tail -30 "$D/${p}207.log"; exit 1; }
 tail -1 "$D/${p}207.log"
done
python3 -B "$D/bin207.py" iPhoneOS MacOSX iPhoneSimulator >"$D/binaries207.log"
