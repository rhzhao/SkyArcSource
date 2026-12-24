#!/bin/zsh
# For the main thread, when no other compile is running. CPU only: no Metal, no GPU, no cargo. Writes this folder only, reads r2.
#   run.sh             text cross-check, then compile and run the CPU check
#   run.sh --static    text cross-check only
set -uo pipefail
cd "${0:A:h}"; mkdir -p tmp; export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
python3 -B cross.py > tmp/cross.log 2>&1; r=$?; tail -1 tmp/cross.log
(( r == 0 )) || { grep -vE '^PASS' tmp/cross.log; exit 1; }
[[ "${1:-}" == --static ]] && exit 0
python3 -B cpu.py > tmp/cpu.log 2>&1; r=$?
grep -E '^(FAIL|Traceback)|error:' tmp/cpu.log; tail -1 tmp/cpu.log
(( r == 0 )) && echo 'C/fix PASS' || { echo 'C/fix FAILED, see tmp/cpu.log'; exit 1; }
