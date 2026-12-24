#!/bin/zsh
# For the main thread, when no other compile is running. CPU only: no Metal, no GPU, no cargo. Writes this folder only.
#   run.sh             static checks, then compile and run      run.sh --static    no compiler
# Exit 0 cause confirmed on the CPU, 1 a control failed, 2 controls hold but the cause is open.
set -uo pipefail
cd "${0:A:h}"; mkdir -p tmp; export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
python3 -B run.py "$@" > tmp/run.log 2>&1; r=$?
grep -E '^(FAIL|YES|NO|INFO|RUN|Traceback)|error:' tmp/run.log; tail -1 tmp/run.log; exit $r
