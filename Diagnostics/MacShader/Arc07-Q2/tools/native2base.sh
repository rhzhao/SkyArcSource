#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
export PYTHONDONTWRITEBYTECODE=1
for group in A B; do
 ( cd jobs/$group/r2; shasum -a 256 -c SHA256SUMS ) >logs/$group-r2-seal.txt
done
zsh jobs/A/r2/run.sh >logs/A-r2-gate.log 2>&1 || { tail -18 logs/A-r2-gate.log; exit 1; }
tail -3 logs/A-r2-gate.log
zsh jobs/B/r2/check.sh >logs/B-r2-gate.log 2>&1 || { tail -16 logs/B-r2-gate.log; exit 1; }
tail -4 logs/B-r2-gate.log
for group in A B; do
 ( cd jobs/$group/r2; shasum -a 256 -c SHA256SUMS ) >logs/$group-r2-endseal.txt
done
python3 -Bu jobs/E1/r2/lineage.py --out archive/lineageAB.tsv jobs/A/r2 jobs/B/r2
MAC_LINEAGE="$PWD/archive/lineageAB.tsv" archive/native03 mac_lineage_files --ignored --nocapture
