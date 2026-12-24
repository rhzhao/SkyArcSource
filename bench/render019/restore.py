"""Read-only double repeat comparison of the numbered 188/190 post-FX RGB files."""
from pathlib import Path
import hashlib, os
import numpy as np
from PIL import Image
from evidence import read, write, X, DEST


def measure():
    paths = []
    for version, root in [(188, Path(os.environ["E"])), (190, X)]:
        for run in ("release", "replay"):
            path, = (root / "phone" / run).glob(f"photos-{version}-*/data")
            paths.append(path)
    rows = [read(p / "flight.csv") for p in paths]
    assert all([x['id'] for x in samples] == [f'{i:02}' for i in range(1, 57)] for samples in rows)
    keys = "id scene t period x y z speed mach bank yaw pitch quality rt fx w h out_w out_h low_power interrupted mist_test full_mirror status streaming".split()
    result = []
    for samples in zip(*rows):
        assert all(len({r[k] for r in samples}) == 1 for k in keys)
        ref = samples[0]
        assert ref['status']=='4' and ref['streaming']==ref['interrupted']=='0'
        assert ref['rt']==ref['fx']==ref['quality']=='1'
        files = [p / (ref['id'] + '.png') for p in paths]
        sha = [hashlib.sha256(p.read_bytes()).hexdigest() for p in files]
        unique = {}
        def pixels(idx):
            if sha[idx] not in unique:
                with Image.open(files[idx]) as im:
                    assert im.size==(int(ref['out_w']),int(ref['out_h']))
                    unique[sha[idx]] = np.asarray(im.convert("RGB"))
            return unique[sha[idx]]
        out = dict(id=ref['id'], scene=ref['scene'], period=ref['period'], time=ref['t'],
                   altitude_m=ref['y'], baseline_self=0, new_self=0)
        for key,a,b in [('baseline_self',0,1),('new_self',2,3)]:
            if sha[a]!=sha[b]:
                out[key] = int(np.any(pixels(a)!=pixels(b),axis=2).sum())
        prior=None
        for i in (2,3):
            count=extra=peak=repeatable=0
            high=None
            if sha[i] not in sha[:2]:
                lo = np.minimum(pixels(0),pixels(1))
                hi = np.maximum(pixels(0),pixels(1))
                a = pixels(i).astype(np.int16)
                d = np.maximum(np.maximum(lo-a,a-hi),0).max(axis=2)
                count,extra,peak = int((d>0).sum()),int((d>8).sum()),int(d.max())
                high=d>8
                if prior is not None:
                    repeatable=int((prior & high).sum())
            prior=high
            out.update({f"shot{i-1}_outside":count,f"shot{i-1}_gt8":extra,f"shot{i-1}_peak":peak})
        out["both_gt8"]=repeatable
        for k,d in zip(('188a','188b','190a','190b'),sha):
            out[k] = d
        result.append(out)
    write(DEST/'restore.csv',result)
    for r in result:
        if r['baseline_self'] or r['new_self'] or r['shot1_outside'] or r['shot2_outside']:
            print(list(r.values())[:14])


if __name__ == '__main__':
    assert __debug__
    measure()
