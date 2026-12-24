#!/bin/zsh
# For the main thread, when no other compile is running. Not run by group C in r2.
# CPU and offline compilers only: no GPU, no cargo, no device. Writes this folder only.
#   run.sh            replay, CPU check, Metal check of the main and helper arms
#   run.sh --all      Metal check of every arm       run.sh --native   also translate for M5 Pro
set -uo pipefail
cd "${0:A:h}"; mkdir -p tmp; export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
python3 -B gen.py --check || exit 1
python3 -B check/refuse.py > tmp/refuse.log 2>&1; r=$?; tail -1 tmp/refuse.log; (( r == 0 )) || exit 1
python3 -B check/cpu.py > tmp/cpu.log 2>&1 & c=$!
python3 -B check/metal.py "$@" > tmp/metal.log 2>&1 & m=$!
bad=0
wait $c || bad=1; tail -1 tmp/cpu.log; grep -E '^(FAIL|Traceback)|error:' tmp/cpu.log
wait $m || bad=1; grep -vE '^$' tmp/metal.log | tail -40
(( bad == 0 )) && echo 'C/r2 PASS' || { echo 'C/r2 FAILED, see tmp/cpu.log and tmp/metal.log'; exit 1; }
