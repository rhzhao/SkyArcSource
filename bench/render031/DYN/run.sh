#!/bin/bash
# DYN · main-thread command sheet (serial, Mac only). Not run by the sub-agent.
# Usage: bash run.sh <step>   steps: copy build unit gpu raster q2 png app
set -euo pipefail
V=/Volumes/SkyArcStorage
D=$V/Diagnostics/Metal217 K=$V/Workspace/SkyArcEngine/bench/render031
J=$D/jobs/DYN
export TMPDIR=$J/tmp
step=${1:?step}
case $step in
copy)  # independent copy of D/lab, then patch it (patch refuses masters)
  cp -c -R "$D/lab" "$D/dyn"
  python3 -B "$K/DYN/patch.py" "$D/dyn" ;;
build) # lib tests and the app, through the shared build script
  bash "$K/build.sh" dyn dyn
  bash "$K/build.sh" dynapp dyn app ;;
unit)  # CPU only: compaction, ranges, tower page, arbiter
  "$D/bin/dyn" world::revision::tests --test-threads=1 2>&1 | tee "$J/unit.log"
  "$D/bin/dyn" apple::scene::dyn_world::superseded_revisions_never_install --exact 2>&1 | tee -a "$J/unit.log" ;;
gpu)   # q1 hardware RT, clear dusk + day: A, rollback, overlap, S0, B..E, A2, B2
  SKYARC_DYN_OUT="$J/out/q1-rt" SKYARC_DYN_OVERLAP=1 SKYARC_DYN_TWICE=1 \
    "$D/bin/dyn" apple::scene::dyn_world::rebuild::dyn_world_rebuild \
    --ignored --nocapture --exact --test-threads=1 2>&1 | tee "$J/q1-rt.log" ;;
raster) # RT off path: district depth texture is compared as well
  SKYARC_RASTER=1 SKYARC_DYN_OUT="$J/out/q1-raster" \
    "$D/bin/dyn" apple::scene::dyn_world::rebuild::dyn_world_rebuild \
    --ignored --nocapture --exact --test-threads=1 2>&1 | tee "$J/q1-raster.log" ;;
q2)
  SKYARC_DYN_SIZE=q2 SKYARC_DYN_CASES=towers,remove SKYARC_DYN_OUT="$J/out/q2-rt" \
    "$D/bin/dyn" apple::scene::dyn_world::rebuild::dyn_world_rebuild \
    --ignored --nocapture --exact --test-threads=1 2>&1 | tee "$J/q2-rt.log" ;;
png)
  python3 -I "$K/DYN/topng.py" "$J/out/q1-rt" "$J/png/q1-rt" ;;
app)   # visual live switch only, never timed. Unset SKYARC_DYN_LIVE = 217 default.
  SKYARC_DYN_LIVE=towers,baseline,remove,baseline,move,towers-moved SKYARC_DYN_EVERY=12 \
    "$D/bin/dynapp" 2>&1 | tee "$J/app-live.log" ;;
*) echo "unknown step $step" >&2; exit 2 ;;
esac
