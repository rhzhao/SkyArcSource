"""Diagnostic-only shader substitutions against the provisional terrain+SEA reference."""
from run import ROOT,D,digest
from pathlib import Path
import json,runpy,shutil,sys
def cases():
    for job in ('PH1','PH2','PH3'):
        script = ROOT/'jobs'/job/'patch.py'
        m=runpy.run_path(str(script))
        for key in m['KEYS']:
            yield job,script,m,key
def emit(job,script,m,key):
    base = D/'proof/M03stable'
    name='Mix'+job+key
    root=D/'proof'/name
    out={}
    for p in sorted(base.glob('*.metal')):
        before=p.read_text()
        after=before if p.name=='post.metal' or (job in ('PH2','PH3') and p.stem=='apple') else m['apply'](before,key)
        assert p.name=='post.metal' or (job in ('PH2','PH3') and p.stem=='apple') or before!=after
        out[p.name]=after
    assert len(out)==7
    if root.exists():
        assert all((root/n).read_text()==v for n,v in out.items())
    else:
        root.mkdir()
        for n,v in out.items():(root/n).write_text(v)
        (root/'diagnostic.json').write_text(json.dumps(dict(key=key,job=job,source=str(script),hash=digest(script),reference='M03stable+SEA',release=False),indent=2))
        (root/'SHA256SUMS').write_text(''.join(f'{digest(root/n)}  {n}\n' for n in out))
    return name
if __name__=='__main__':
    for entry in cases():
        if not sys.argv[1:] or entry[3] in sys.argv[1:]:
            print(emit(*entry))
