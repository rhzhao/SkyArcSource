#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
zsh jobs/A/fix/run.sh >logs/A-fix-replay.log 2>&1 || { tail -12 logs/A-fix-replay.log;exit 1; }
tail -3 logs/A-fix-replay.log
# Unmodified commands under bash/zsh, serial execution. The original zsh associative array captured the literal "$!".
sed -e '/^typeset -A job/,$d' -e 's@^cd .*; mkdir -p tmp;@cd jobs/B/r2; mkdir -p tmp;@' jobs/B/r2/check.sh >tools/b-serial.zsh
sed -n -E '/ \& job\[/ {s/ \& job\[.*$//;p;}' jobs/B/r2/check.sh >>tools/b-serial.zsh
test "$(grep -c '2>\&1' tools/b-serial.zsh)" = 4
zsh tools/b-serial.zsh
tail -1 jobs/B/r2/tmp/cpu.log; tail -1 jobs/B/r2/tmp/native.log
grep 'test result' jobs/B/r2/tmp/route.log
for group in A B;do
 (cd jobs/$group/r2 && shasum -a 256 -c SHA256SUMS)>logs/$group-r2-endseal.txt
done
python3 -Bu jobs/E1/r2/lineage.py --out archive/lineageAB.tsv jobs/A/r2 jobs/B/r2
MAC_LINEAGE="$PWD/archive/lineageAB.tsv" archive/native03 mac_lineage_files --ignored --nocapture
