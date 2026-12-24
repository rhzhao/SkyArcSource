set -e
export TMPDIR=$D/tmp SKYARC_NATIVE_OUT=$D/build199
. tools/rust-env.sh
bash "$D/compile" next
"$D/next.test" --test-threads=1 >"$D/tests199.log" 2>&1 || { tail -32 "$D/tests199.log"; exit 1; }
"$D/next.test" apple_pipelines --ignored --nocapture >"$D/pipelines199.log" 2>&1 || { tail -28 "$D/pipelines199.log"; exit 1; }
for p in ios mac sim; do
 bash platform/Apple/build-native.sh $p >"$D/${p}199.log" 2>&1 || { tail -30 "$D/${p}199.log"; exit 1; }
 tail -1 "$D/${p}199.log"
done
python3 -B "$D/bin199.py" iPhoneOS MacOSX iPhoneSimulator >"$D/binaries199.log"
