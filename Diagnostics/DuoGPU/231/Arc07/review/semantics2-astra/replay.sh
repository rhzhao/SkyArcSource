#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
shasum -a 256 -c input-lock.sha256 supplement.sha256 > /dev/null
out="$(mktemp -d "$TMPDIR/rerun-XXXXXXXX")"
export RERUN="$out"
echo "Replaying in $out"
bash ../../jobs/A3/reply/verify_readonly.sh --out-dir "$out/A3" > "$out/A3.log"
python3 -B frozen/C1/test_n02.py > "$out/C1.log"
python3 -B frozen/C1/test_n02.py --out-dir "$out/C1" >> "$out/C1.log"
python3 -B frozen/C1/wall_audit.py --out-dir "$out/C1" >> "$out/C1.log"
python3 -B gates.py > "$out/gates.json"
python3 -B a3_binding.py > "$out/a3-binding-final.json"
python3 -B c1_integrity.py > "$out/c1-integrity.json"
python3 -B handoff.py > "$out/handoff.json"
python3 -B wall_witness.py > "$out/wall-witness.json"
python3 -B - <<'PY'
import json,os
from pathlib import Path
p=Path(os.environ['RERUN'])
for k in ('A3','C1'):
    ref=Path('repro')/k
    src=p/k
    rel={x.relative_to(ref) for x in ref.rglob('*') if x.is_file()}
    assert rel=={x.relative_to(src) for x in src.rglob('*') if x.is_file()}
    for r in rel:
        if r.name=='checker_selftest.json':
            def norm(a):
                obj=json.loads(a.read_bytes())
                obj['d1_and_a1_b2_first_draft_analysis'].pop('page_capabilities_csv')
                return obj
            assert norm(src/r)==norm(ref/r)
        else:
            assert (src/r).read_bytes()==(ref/r).read_bytes(),r
    print('Verified',k,len(rel),'outputs')
def normalize(obj):
    obj.pop('scratch',None)
    if 'cpp' in obj:
        obj.pop('cpp')
        assert Path(obj.pop('table')).read_bytes()==Path('all81.csv').read_bytes()
    if 'cli' in obj:
        for case in obj['cli'].values():
            # Fresh directories change traceback paths. Preserve the actual verdict and bytes.
            if case['rc']==0: assert 'TEST_N02_READONLY_VERIFY_OK' in case['stdout']
            else: assert 'Manifest SHA mismatch' in case['stderr']
            case.pop('stdout')
            case.pop('stderr')
    return obj
for fn in ('gates.json','a3-binding-final.json','c1-integrity.json','handoff.json','wall-witness.json'):
    assert normalize(json.loads(Path(fn).read_bytes()))==normalize(json.loads((p/fn).read_bytes())),fn
    print('Reproduced',fn)
PY
shasum -a 256 -c input-lock.sha256 supplement.sha256 > /dev/null
echo 'All review findings reproduced and inputs unchanged.'
