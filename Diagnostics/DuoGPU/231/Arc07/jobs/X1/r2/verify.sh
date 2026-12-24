#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export TMPDIR="$PWD/tmp"
shasum -a 256 -c handoff.sha256 >/dev/null
python3 -B prepare.py
python3 -B audit.py --cpu | cmp - cpu.json
python3 -B audit.py --read "$PWD/../../../maclab/x1r2-01" | cmp - mac01.json
python3 -B witness.py | cmp - witnesses.json
python3 -B - <<'PY'
import re
from pathlib import Path
links=re.findall(r'\]\(([^)]+)\)', Path('report.md').read_text())
for link in links:
    assert Path(link).is_file(),link
print('X1-R2 CPU, 17 controller raw files, comparisons, scalar witnesses and report links verified.')
PY
