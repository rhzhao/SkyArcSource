set -e
. tools/rust-env.sh
export SKYARC_MOBILE_BUDGET=1 SKYARC_D_BASE=1 SKYARC_VARIANTS="$T/variants" TMPDIR="$T/tmp"
bin=$(sed -n 's/.*Running unittests src\/lib.rs (\(.*\))$/\1/p' "$T/time2.log")
cp "$bin" "$T/cycle196"
for k in A B A2; do
 SKYARC_TRIAL_DIR="$T/motion$k" SKYARC_TRIAL_MODE=motion SKYARC_CANDIDATES="${k:0:1}" SKYARC_DUO_VIEWS=06,20,21,22 "$T/cycle196" shader_cycle --ignored --nocapture >"$T/motion$k.log" 2>&1
done
python3 bench/render022/pixels.py "$T" motion A2 B >"$T/motion-diff.log"
for k in A B; do
 SKYARC_STAGE_TIMES="$T/stage$k.csv" SKYARC_TRIAL_DIR="$T/stage$k" SKYARC_TRIAL_MODE=stages SKYARC_CANDIDATES="$k" SKYARC_DUO_VIEWS=06,07,20,21,22,25 "$T/cycle196" shader_cycle --ignored --nocapture >"$T/stage$k.log" 2>&1
done
