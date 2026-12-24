export SKYARC_TRIAL_MODE=motion SKYARC_DUO_VIEWS=16,17,19,20,21,27 SKYARC_VARIANTS="$D/v208" SKYARC_CANDIDATES=A SKYARC_SHIP_MOTION=1
SKYARC_TRIAL_DIR="$D/wings208b" "$D/fit208.test" shader_cycle --ignored --nocapture >"$D/wings208b.log" 2>&1
python3 -B bench/render024/motion.py "$D/repA/A" "$D/wings208b/A" "$D/motion-208b" >"$D/motion208b.log"
