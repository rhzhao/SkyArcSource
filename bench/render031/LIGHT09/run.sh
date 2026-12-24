#!/bin/bash
# LIGHT09 · main-thread command sheet (serial, Mac only). Not run by the sub-agent.
# Usage: bash run.sh <step>    steps: copy build unit dyn q1 q1n q2 png check
# LIGHT09_TAG (default 09) names the private copy D/dynextraLights$TAG and the binary.
set -euo pipefail
V=/Volumes/SkyArcStorage
export D=$V/Diagnostics/Metal217 K=$V/Workspace/SkyArcEngine/bench/render031
J=$D/jobs/LIGHT09
TAG=${LIGHT09_TAG:-09}
NAME=dynextraLights$TAG
ROOT=$D/$NAME
export TMPDIR=$J/tmp
mkdir -p "$TMPDIR" "$J/out"
SER=(python3 -B "$K/serial.py")
LIGHT=apple::scene::dyn_world::rebuild::light::dyn_light_rebuild
DYN=apple::scene::dyn_world::rebuild::dyn_world_rebuild
step=${1:?step}
case $step in
copy)   # fresh private copy of dynloop1; patch refuses anything else and a second apply
  test ! -e "$ROOT"
  cp -c -R "$D/dynloop1" "$ROOT"
  python3 -B "$K/LIGHT09/patch.py" "$ROOT" ;;
build)  # lib tests only (no app): same build script and target dir as DYN
  "${SER[@]}" bash "$K/build.sh" "$NAME" "$NAME" > "$D/logs/build-$NAME" 2>&1
  tail -1 "$D/logs/build-$NAME" ;;
unit)   # CPU only: DYN revision tests + LIGHT09 synthetic tests
  "${SER[@]}" "$D/bin/$NAME" world::revision::tests --test-threads=1 2>&1 | tee "$J/unit.log" ;;
dyn)    # regression: the unchanged DYN test on the patched copy must still pass
  SKYARC_DYN_OUT="$J/out/q1-dyn$TAG" SKYARC_DYN_OVERLAP=1 SKYARC_DYN_TWICE=1 \
    "${SER[@]}" "$D/bin/$NAME" $DYN --ignored --nocapture --exact --test-threads=1 > "$J/q1-dyn$TAG.log" 2>&1 \
    || tail -20 "$J/q1-dyn$TAG.log"
  tail -2 "$J/q1-dyn$TAG.log" ;;
q1)     # q1 1536x1081, hardware RT, Mac profile: all 7 lit cases, T0, twice, A2
  SKYARC_LIGHT_OUT="$J/out/q1-light$TAG" \
    "${SER[@]}" "$D/bin/$NAME" $LIGHT --ignored --nocapture --exact --test-threads=1 > "$J/q1-light$TAG.log" 2>&1 \
    || tail -30 "$J/q1-light$TAG.log"
  tail -2 "$J/q1-light$TAG.log" ;;
q1n)    # same, mobile budget (nocturnal night N pipeline, as DYN suite.sh)
  SKYARC_MOBILE_BUDGET=1 SKYARC_LIGHT_OUT="$J/out/q1n-light$TAG" \
    "${SER[@]}" "$D/bin/$NAME" $LIGHT --ignored --nocapture --exact --test-threads=1 > "$J/q1n-light$TAG.log" 2>&1 \
    || tail -30 "$J/q1n-light$TAG.log"
  tail -2 "$J/q1n-light$TAG.log" ;;
q2)     # q2 2853x2007 with the original spatial upscale; no image files (CSV + mismatch dumps)
  SKYARC_LIGHT_SIZE=q2 SKYARC_LIGHT_NOSAVE=1 SKYARC_LIGHT_OUT="$J/out/q2-light$TAG" \
    "${SER[@]}" "$D/bin/$NAME" $LIGHT --ignored --nocapture --exact --test-threads=1 > "$J/q2-light$TAG.log" 2>&1 \
    || tail -30 "$J/q2-light$TAG.log"
  tail -2 "$J/q2-light$TAG.log" ;;
png)    # PNG and diff masks (needs NumPy + Pillow), new folder only
  python3 -I "$K/LIGHT09/topng.py" "$J/out/${2:-q1-light$TAG}" "$J/png/${2:-q1-light$TAG}" ;;
check)  # light CPU reconciliation of the CSVs, writes readiness.json
  python3 -I "$K/LIGHT09/check.py" "$J/out/${2:-q1-light$TAG}" ;;
*) echo "unknown step $step" >&2; exit 2 ;;
esac
