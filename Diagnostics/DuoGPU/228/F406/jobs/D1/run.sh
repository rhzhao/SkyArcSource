#!/bin/zsh
set -euo pipefail
cd "${0:A:h}"
[[ "$PWD" == "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1" ]] || exit 1
export TMPDIR="$PWD" PYTHONDONTWRITEBYTECODE=1
python3 prepare.py
python3 summarize.py
shasum -a 256 -c repeat.sha256
