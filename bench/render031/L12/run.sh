#!/bin/bash
# L12 · main-thread command sheet (serial, Mac only). Not run by the sub-agent.
# Usage: bash run.sh <step> [out-name]
#   steps: copy build unit dyn light lamp lampn lamp2 png check regress
# L12_TAG (default 12) names the private copy D/dynextraLights$TAG and the binary.
set -euo pipefail
V=/Volumes/SkyArcStorage
export D=$V/Diagnostics/Metal217 K=$V/Workspace/SkyArcEngine/bench/render031
J=$D/jobs/L12
TAG=${L12_TAG:-12}
NAME=dynextraLights$TAG
ROOT=$D/$NAME
export TMPDIR=$J/tmp
mkdir -p "$TMPDIR" "$J/out"
SER=(python3 -B "$K/serial.py")
LAMP=apple::scene::dyn_world::rebuild::light::dyn_lamp_rebuild
LIGHT=apple::scene::dyn_world::rebuild::light::dyn_light_rebuild
DYN=apple::scene::dyn_world::rebuild::dyn_world_rebuild
step=${1:?step}
case $step in
copy)   # fresh private copy of dynextraLights09; patch refuses anything else and a second apply
  test ! -e "$ROOT"
  cp -c -R "$D/dynextraLights09" "$ROOT"
  python3 -B "$K/L12/patch.py" "$ROOT" ;;
build)  # lib tests only (no app), same build script and target dir as DYN/LIGHT09
  "${SER[@]}" bash "$K/build.sh" "$NAME" "$NAME" > "$D/logs/build-$NAME" 2>&1
  tail -1 "$D/logs/build-$NAME" ;;
unit)   # CPU only: DYN + LIGHT09 + L12 revision tests (the L12 ones read real terrain)
  "${SER[@]}" "$D/bin/$NAME" world::revision::tests --test-threads=1 2>&1 | tee "$J/unit.log" ;;
dyn)    # regression: the unchanged DYN test on the patched copy must still pass
  SKYARC_DYN_OUT="$J/out/q1-dyn$TAG" SKYARC_DYN_OVERLAP=1 SKYARC_DYN_TWICE=1 \
    "${SER[@]}" "$D/bin/$NAME" $DYN --ignored --nocapture --exact --test-threads=1 > "$J/q1-dyn$TAG.log" 2>&1 \
    || tail -20 "$J/q1-dyn$TAG.log"
  tail -2 "$J/q1-dyn$TAG.log" ;;
light)  # regression: LIGHT09 on the patched copy; expect the same two failures and identical frames
  SKYARC_LIGHT_OUT="$J/out/q1-light$TAG" \
    "${SER[@]}" "$D/bin/$NAME" $LIGHT --ignored --nocapture --exact --test-threads=1 > "$J/q1-light$TAG.log" 2>&1 \
    || tail -8 "$J/q1-light$TAG.log"
  python3 -B "$K/L12/check.py" regress "$D/jobs/LIGHT09/out/q1-light09" "$J/out/q1-light$TAG" ;;
lamp)   # q1 1536x1081, hardware RT, Mac profile: 5 lamp cases, rebuilds, A2
  SKYARC_LAMP_OUT="$J/out/q1-lamp$TAG" \
    "${SER[@]}" "$D/bin/$NAME" $LAMP --ignored --nocapture --exact --test-threads=1 > "$J/q1-lamp$TAG.log" 2>&1 \
    || tail -30 "$J/q1-lamp$TAG.log"
  tail -2 "$J/q1-lamp$TAG.log" ;;
lampn)  # same, mobile budget (night N pipeline, mobile RT cap and tiers)
  SKYARC_MOBILE_BUDGET=1 SKYARC_LAMP_OUT="$J/out/q1n-lamp$TAG" \
    "${SER[@]}" "$D/bin/$NAME" $LAMP --ignored --nocapture --exact --test-threads=1 > "$J/q1n-lamp$TAG.log" 2>&1 \
    || tail -30 "$J/q1n-lamp$TAG.log"
  tail -2 "$J/q1n-lamp$TAG.log" ;;
lamp2)  # q2 2853x2007 with the original spatial upscale; no image files
  SKYARC_LAMP_SIZE=q2 SKYARC_LAMP_NOSAVE=1 SKYARC_LAMP_OUT="$J/out/q2-lamp$TAG" \
    "${SER[@]}" "$D/bin/$NAME" $LAMP --ignored --nocapture --exact --test-threads=1 > "$J/q2-lamp$TAG.log" 2>&1 \
    || tail -30 "$J/q2-lamp$TAG.log"
  tail -2 "$J/q2-lamp$TAG.log" ;;
png)    # chosen-view evidence sheets (A | case | diff, night and dusk), needs NumPy + Pillow
  python3 -B "$K/L12/evidence.py" "$J/out/${2:-q1-lamp$TAG}" "$J/png/${2:-q1-lamp$TAG}" ;;
check)  # light CPU reconciliation of the CSVs, writes readiness.json
  python3 -B "$K/L12/check.py" lamp "$J/out/${2:-q1-lamp$TAG}" ;;
*) echo "unknown step $step" >&2; exit 2 ;;
esac
