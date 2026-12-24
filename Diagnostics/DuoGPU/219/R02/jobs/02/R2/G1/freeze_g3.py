"""Maintainer helper only. Export pure, standalone line deltas from a reviewed G3 adapter."""
from difflib import SequenceMatcher
from hashlib import sha256
from pathlib import Path
import json
import runpy
import patch


def freeze():
    root = patch.D / 'jobs/02/R2/G3'
    source = root / 'patch.py'
    fingerprint = sha256(source.read_bytes()).hexdigest()
    diagnostic = runpy.run_path(str(source))['diagnostic']
    manifest = json.loads((root/'g3.json').read_text())
    data = {'adapter_sha256':fingerprint, 'lines':{}, 'edits':{}}
    assert set(manifest) == {'A-E','G-E','A-C','G-C'}
    for i,name in enumerate(patch.LIBS,1):
        src = (patch.D/'baseline/A1'/(name+'.metal')).read_text()
        a = src.splitlines(True)
        for plane, hashes in manifest.items():
            s = diagnostic(src, plane[0], 'M5-ID' if plane[-1]=='E' else 'G3-MAT')
            assert sha256(s.encode()).hexdigest()==hashes[str(i)]
            b = s.splitlines(True)
            ops = []
            for kind,lo,hi,start,end in SequenceMatcher(None,a,b).get_opcodes():
                if kind=='equal':
                    continue
                change=''.join(b[start:end])
                key=sha256(change.encode()).hexdigest()
                data['lines'][key]=change
                ops.append([lo,hi,key])
            data['edits'].setdefault(plane,{})[str(i)]=ops
    assert fingerprint == sha256(source.read_bytes()).hexdigest()
    here = Path(__file__).resolve().parent
    (here/'g3.json').write_text(json.dumps(manifest,indent=2)+'\n')
    (here/'g3_deltas.json').write_text(json.dumps(data,indent=1)+'\n')
    print('G3 adapter',fingerprint,'20 frozen deltas from five A1 libraries')


if __name__ == '__main__':
    freeze()
