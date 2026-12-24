export SKYARC_TRIAL_MODE=motion SKYARC_DUO_VIEWS=16,17,19,20,21,27 SKYARC_VARIANTS="$D/v208" SKYARC_CANDIDATES=A SKYARC_SHIP_MOTION=1
SKYARC_TRIAL_DIR="$D/wings208" "$D/fit208.test" shader_cycle --ignored --nocapture >"$D/wings208.log" 2>&1
python3 -B bench/render024/motion.py "$D/repA/A" "$D/wings208/A" "$D/motion-208" >"$D/motion208.log"
SKYARC_REPLACE_TARGETS=1 SKYARC_CASES=03,06,07,13 SKYARC_CONDITIONS="$D/conditions208" "$D/fit208.test" review_conditions --ignored --nocapture >"$D/conditions208.log" 2>&1
python3 -B bench/render023/verify.py mac "$D/conditions208.csv" "$D/conditions208" >"$D/conditions208.audit"
