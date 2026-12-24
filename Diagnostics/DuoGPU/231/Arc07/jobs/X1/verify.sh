#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export TMPDIR="$PWD/tmp"
case "${1:-}" in
  ''|--air) ;;
  *) echo 'Usage: ./verify.sh [--air]' >&2; exit 2 ;;
esac
shasum -a 256 -c handoff.sha256 > /dev/null
echo "Verified $(wc -l < handoff.sha256 | tr -d ' ') frozen files."
python3 -B provenance.py | cmp - evidence/provenance.json
python3 -B extract.py | cmp - evidence/extract.log
python3 -B abi_probe.py | cmp - evidence/abi.json
echo "Verified source assets, sample, original index streams, packed fetches and ID counterexamples."
python3 -B test_x1.py
python3 -B x1.py --no-x1
python3 -B x1.py --x1
python3 -B evidence.py
if [[ "${1:-}" == --air ]]; then
  python3 -B audit_air.py --verify
fi
python3 -B - <<'PY'
import csv, re
from pathlib import Path
report=Path('report.md').read_text()
links=re.findall(r'\]\(([^)]+)\)', report)
for link in links:
    if not link.startswith('https://'):
        assert Path(link).is_file(), link
images=[path for path in links if path.endswith('.png')]
assert images==['evidence/'+r['path'] for r in csv.DictReader(open('evidence/images.csv'))]
assert len(images)==8
print('Verified local report links and the image manifest, 01–08.')
PY
