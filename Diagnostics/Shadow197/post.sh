set -e
. tools/rust-env.sh
export TMPDIR=$T/tmp SKYARC_MOBILE_BUDGET=1 SKYARC_CASES=06,07
bin=$(sed -n 's/.*Executable unittests src\/lib.rs (\(.*\))$/\1/p' "$T/lib197.log")
cp "$bin" "$T/cycle197"
"$T/cycle197" --test-threads=1 >$T/tests197.log 2>&1
SKYARC_CONDITIONS=$T/new "$T/cycle197" review_conditions --ignored --nocapture >$T/new.log 2>&1
SKYARC_PREFLIGHT=town-all SKYARC_CONDITIONS=$T/newwarm "$T/cycle197" review_conditions --ignored --nocapture >$T/newwarm.log 2>&1
SKYARC_DUO_VIEWS=06,07,16,19,20,21,22,27,34,35,48,49 SKYARC_DUO_REVIEW=$T/final "$T/cycle197" duo_pulse --ignored --nocapture >$T/final.log 2>&1
python3 bench/render022/check.py "$T" new newwarm
