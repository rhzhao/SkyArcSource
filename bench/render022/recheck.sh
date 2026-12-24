set -eu
export SKYARC_MOBILE_BUDGET=1 SKYARC_D_BASE=1 SKYARC_VARIANTS="$T/variants" TMPDIR="$T/tmp"
for k in A B A2 B2; do
 SKYARC_TRIAL_DIR="$T/check$k" SKYARC_TRIAL_MODE=motion SKYARC_CANDIDATES="${k:0:1}" SKYARC_DUO_VIEWS=06,07,20,21,22,27 "$T/current" shader_cycle --ignored --nocapture >"$T/check$k.log" 2>&1
done
python3 bench/render022/pixels.py "$T" check A2 B B2 >"$T/recheck.log"
