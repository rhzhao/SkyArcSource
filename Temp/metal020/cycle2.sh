set -e
$CG -- --test-threads=1 > "$Y/dev20v2.log" 2>&1
SKYARC_TWILIGHT_REVIEW=1 SKYARC_DEV_OUT="$Y/devTW2" SKYARC_VIEWS=01,02,03,04,05,06,07 $CG dev_render_review -- --ignored --nocapture --test-threads=1 > "$Y/devTW2.log" 2>&1
$CG $AP -- --test-threads=1 > "$Y/apple-4.log" 2>&1
SKYARC_TWILIGHT_REVIEW=1 SKYARC_REVIEW="$Y/macTW2" SKYARC_VIEWS=01,02,03,04,05,06,07 $CG $AP review_a1 -- --ignored --nocapture --test-threads=1 > "$Y/macTW2.log" 2>&1
