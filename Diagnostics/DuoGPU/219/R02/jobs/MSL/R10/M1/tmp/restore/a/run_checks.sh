#!/bin/bash
# 重跑 M1 R10 的负控、自测、单母本链和两个最小复现。只写本目录的 evidence/ 和 tmp/。
set -uo pipefail
cd "$(dirname "$0")"
M="$PWD"
A="${1:-/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1}"
export TMPDIR="$M/tmp" PYTHONDONTWRITEBYTECODE=1
run="tmp/run-$(date +%Y%m%d-%H%M%S)"; mkdir -p "$run"
python3 -B negctl.py "$A" > evidence/negctl.log 2>&1; echo "negctl exit=$? (应为 0) $(tail -1 evidence/negctl.log)"
python3 -B msl219.py selftest "$A" > evidence/selftest.log 2>&1; echo "selftest exit=$? (应为 0)"
python3 -B msl219.py specialize "$A" > evidence/specialize.log 2>&1; echo "specialize exit=$? (应为 0，四条链逐字节复现 A1)"
python3 -B apply219.py template_patch.py split "$A" "$run/split" --json "$run/demo-split.json" > evidence/demo-split.log 2>&1; echo "demo-split exit=$? (应为 0，写出五库)"
python3 -B apply219.py repro/bad_patch.py on "$A" "$run/bad" --json "$run/demo-bad.json" > evidence/demo-bad.log 2>&1; echo "demo-bad exit=$? (应为 1，不写文件)"
test ! -e "$run/bad" && echo "bad 未落盘"
