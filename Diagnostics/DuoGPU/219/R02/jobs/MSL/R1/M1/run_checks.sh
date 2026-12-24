#!/bin/bash
# 重跑 M1 自测与两个最小复现。只写本目录的 evidence/ 和 tmp/。
set -uo pipefail
cd "$(dirname "$0")"
M="$PWD"
A="${1:-/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1}"
export TMPDIR="$M/tmp" PYTHONDONTWRITEBYTECODE=1
run="tmp/run-$(date +%Y%m%d-%H%M%S)"
python3 -B msl219.py selftest "$A" > evidence/selftest.log 2>&1; echo "selftest exit=$? (应为 0)"
python3 -B apply219.py template_patch.py split "$A" "$run/split" --json evidence/demo-split.json > evidence/demo-split.log 2>&1; echo "demo-split exit=$? (应为 0，写出五库)"
python3 -B apply219.py repro/bad_patch.py on "$A" "$run/bad" --json evidence/demo-bad.json > evidence/demo-bad.log 2>&1; echo "demo-bad exit=$? (应为 1，不写文件)"
test ! -e "$run/bad" && echo "bad 未落盘"
