#!/bin/bash
# O09 · main-thread sheet (serial, Mac only). The O09 sub-agent ran none of it.
# Usage: bash run.sh clone | build | equiv | orig | arms <name> <order> | aa | depth
# Every run writes a NEW D/jobs/O09/out/<name> (the test refuses an existing one).
set -euo pipefail
V=/Volumes/SkyArcStorage
export D=$V/Diagnostics/Metal217 K=$V/Workspace/SkyArcEngine/bench/render031
J=$D/jobs/O09
export TMPDIR=$J/tmp SKYARC_MOBILE_BUDGET=1
T=apple::scene::dyn_world::rebuild::dyn_world_rebuild
go() { # go <name> ; environment already set by the caller
  local v=$J/out/$1
  test ! -e "$v"
  mkdir -p "$J/out"
  export SKYARC_DYN_OUT=$v SKYARC_DYN_SIZE=q2
  (cd "$K" && python3 -B serial.py "$D/bin/dynextra09" $T --ignored --nocapture --exact --test-threads=1) \
    > "$J/$1.log" 2>&1 || true
  # Judge by failures.txt, pairs.csv, evdiff.csv and the log, never the exit code.
  test -f "$v/failures.txt" && tail -3 "$J/$1.log"
}
step=${1:?step}
case $step in
clone) test ! -e "$D/dynextra09"
       cp -cR "$D/dynloop1" "$D/dynextra09"
       python3 -B "$K/O09/patch.py" "$D/dynextra09" ;;
build) cd "$K" && python3 -B serial.py bash build.sh dynextra09 dynextra09 > "$J/build.log" 2>&1
       tail -1 "$J/build.log" ;;
# 1. No O09 variable: must behave as dynloop1 (same checks and dumps as q2-loop2).
equiv) DYN_CYCLES=48 SKYARC_DYN_OVERLAP=1 SKYARC_DYN_TWICE=1 SKYARC_DYN_NOSAVE=1 go q2-equiv01 ;;
# 2. rt2 draw order (no loops) with evidence and raw stage buffers at any mismatch.
orig)  DYN_CYCLES=0 SKYARC_DYN_OVERLAP=1 SKYARC_DYN_TWICE=1 SKYARC_DYN_NOSAVE=1 \
       SKYARC_DYN_DEEP=1 go q2-orig01 ;;
# 3. Arms, no original overlap. Alternate orders across processes, same thermal level:
#    bash run.sh arms q2-arms01 solo,same,towers ; bash run.sh arms q2-arms02 towers,same,solo
arms)  DYN_CYCLES=0 SKYARC_DYN_NOSAVE=1 SKYARC_DYN_ARMS=${3:?order} SKYARC_DYN_ARM_CYCLES=48 \
       SKYARC_DYN_DEEP=1 go "${2:?name}" ;;
# 4. A/A noise floor with identical evidence overhead.
aa)    DYN_CYCLES=0 SKYARC_DYN_NOSAVE=1 SKYARC_DYN_ARMS=solo,solo,solo go q2-aa01 ;;
# 5. Main/mirror depth stored (changes store traffic): its own process only.
depth) DYN_CYCLES=0 SKYARC_DYN_NOSAVE=1 SKYARC_DYN_ARMS=solo SKYARC_DYN_KEEP_DEPTH=1 \
       SKYARC_DYN_DEEP=1 go q2-depth01 ;;
*) echo "unknown step $step" >&2; exit 2 ;;
esac
