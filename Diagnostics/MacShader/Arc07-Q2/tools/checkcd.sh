#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
export PYTHONDONTWRITEBYTECODE=1
for group in C D;do
 manifest=SHA256SUMS
 if [ "$group" = C ]; then manifest=handoff.sha256;fi
 (cd jobs/$group/r2 && shasum -a 256 -c "$manifest") >logs/$group-r2-seal.txt
done
zsh jobs/C/r2/run.sh --all --native >logs/C-r2-gate.log 2>&1 || { tail -18 logs/C-r2-gate.log;exit 1; }
tail -2 logs/C-r2-gate.log
zsh jobs/C/r2/census/run.sh >analysis/c2-trigger.csv 2>logs/c2-census.log
bash jobs/D/r2/check.sh >logs/D-r2-gate.log 2>&1 || { tail -18 logs/D-r2-gate.log;exit 1; }
tail -4 logs/D-r2-gate.log
for group in C D;do
 manifest=SHA256SUMS
 if [ "$group" = C ]; then manifest=handoff.sha256;fi
 (cd jobs/$group/r2 && shasum -a 256 -c "$manifest") >logs/$group-r2-endseal.txt
done
python3 -B jobs/E1/r2/lineage.py --out archive/lineageCD.tsv jobs/C/r2 jobs/D/r2
MAC_LINEAGE="$PWD/archive/lineageCD.tsv" archive/native03 mac_lineage_files --ignored --nocapture
