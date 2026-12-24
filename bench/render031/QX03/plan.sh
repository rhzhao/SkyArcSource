#!/bin/bash
# QX03 run plan. MAIN THREAD ONLY (serial GPU via serial.py inside G02/trial.sh).
# Not run by the QX03 sub-task. Mirrors G02/arms.sh; every mode is a \w+ tag.
#
# Needs: EXE  = bench build whose graphics/src/apple/rqueue.rs is K/QX03/probe.rs
#        G02_SRC = output of `python3 -I -B K/QX03/prepare.py <new .metal>`
# Optional: K, D (defaults below), DATA (default 1:1:time = Arc07 clear dusk, q1;
#           1:2:time for q2), SENT (default 30: perf arms get _sentN, sentinel +
#           audit outside timing on every N-th encode; SENT=0 = plain Q03 form).
#
#   bash QX03/plan.sh check     verify ladder, forced overflow, negative controls, null A/A
#   bash QX03/plan.sh ladder    3 palindrome rounds of A A16 Ac Ap B C (4 directions per pair per round)
#   bash QX03/plan.sh stats     intake of every QX03 run of this DATA, then stats.py
set -euo pipefail
: "${EXE:?set EXE}" "${G02_SRC:?set G02_SRC}"
export EXE G02_SRC
export K="${K:-/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render031}"
export D="${D:-/Volumes/SkyArcStorage/Diagnostics/Metal217}"
DATA="${DATA:-1:1:time}"
SENT="${SENT:-30}"
cd "$K"
unset Q03_OPTS
sfx=""; [[ "$SENT" != 0 ]] && sfx="_sent${SENT}"
function arm() {
  local tag=$1; shift
  for m in "$@"; do
    ix=$((ix+1))
    local i; i=$(printf %02d "$ix")
    local path="$D/nora/Capture02-${DATA//:/-}-${tag}${i}${m}"
    if [[ ! -f "$path/ok" ]]; then bash G02/trial.sh "$m" "${tag}${i}${m}" "$DATA"; fi
    python3 -I -B QX03/intake.py "$path" || { echo "QX03 intake rejected $path"; exit 1; }
  done
}
ix=0
case "${1:-}" in
  check)
    arm x0 q_ladder q_ladder_cap3 q_ladder_tg32 q_null q_null
    arm x0 q_B_verify_dup q_B_verify_lost q_B_verify_oob q_C_verify_swap
    arm x0 q_Ac_sent10_spoil q_A16_sent10_spoil q_B_sent10_swap
    ;;
  ladder)
    f=(q_A q_A16 q_Ac q_Ap q_B q_C)
    for z in 1 2 3; do
      seq=()
      if [[ $z == 2 ]]; then order=(5 4 3 2 1 0 0 1 2 3 4 5); else order=(0 1 2 3 4 5 5 4 3 2 1 0); fi
      for o in "${order[@]}"; do seq+=("${f[$o]}${sfx}"); done
      arm "x$z" q_null "${seq[@]}" q_null
    done
    ;;
  stats)
    runs=("$D"/nora/Capture02-"${DATA//:/-}"-x[0-9][0-9][0-9]q_*)
    perf=(); census=()
    for r in "${runs[@]}"; do
      case "$r" in
        *_verify*|*ladder*) census+=("$r");;
        *spoil*|*swap*|*q_null) ;;
        *) perf+=("$r");;
      esac
    done
    python3 -I -B QX03/intake.py --same-build "${runs[@]}"
    python3 -I -B QX03/stats.py --census "$(IFS=,; echo "${census[*]}")" "${perf[@]}"
    ;;
  *) echo "usage: plan.sh check|ladder|stats"; exit 2;;
esac
