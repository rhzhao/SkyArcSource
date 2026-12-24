"""Strict RGBA structural comparison of sealed 232 captures. No identity or timing pass."""
import csv
import hashlib
import io
from functools import lru_cache
from pathlib import Path
import runpy
import numpy as np
from PIL import Image

COLLECT=runpy.run_path(str(Path(__file__).resolve().with_name('collect232.py')))
require=COLLECT['require']
sha=COLLECT['digest']
HISTORICAL={
    'Nora-01.png':'8cab45d061285802856d1e43c1ca4d71d49071915fa79fdbd9e3c399a61d6e69',
    'Nora-02.png':'906a7d7b5f5a408361f41b30f7dccfd6b23303d1b6b5c3e8ed65f408bc533e96',
    'Nora-03.png':'16318a2bdce90034b123528576052a915bb1fc9a05d1b57da033a4c0b18225f3',
    'Nora-04.png':'ab6ed5eaf946c7d076468f81c91b460beecc2c64769a2575ff985f3dbb61e329',
    'Nora-05.png':'a77283f039d97787494a817d91ea531c4a4e1144b7c7e9cc0dfcaaf22b8d5e91',
}


def decode(path, encoded_sha256, decoded_sha256=None):
    blob=path.read_bytes()
    require(sha(blob)==encoded_sha256,'Changed PNG '+str(path))
    with Image.open(io.BytesIO(blob)) as image:
        require(image.mode=='RGBA' and image.size==(2853,2007),'RGBA8 shape changed')
        raw=image.tobytes()
    if decoded_sha256:
        require(sha(raw)==decoded_sha256,'Decoded hash changed')
    return raw


@lru_cache(maxsize=1)
def zero_sha():
    return hashlib.sha256(bytes(2853*2007*4*2)).hexdigest()


def delta(a,b):
    """Right minus left. Preserve signs and all four channels, including alpha."""
    require(len(a)==len(b)==2853*2007*4,'Wrong packed RGBA length')
    if a==b:
        return dict(nonzero_pixels=0,maximum=0,alpha_pixels=0,bounds=None,
                    channel_min=[0]*4,channel_max=[0]*4,signed_sha256=zero_sha())
    d=np.subtract(np.frombuffer(b,dtype='u1'), np.frombuffer(a,dtype='u1'),dtype='<i2')
    d=d.reshape(2007,2853,4)
    changed=np.any(d!=0,axis=2)
    rows=np.flatnonzero(np.any(changed,axis=1))
    cols=np.flatnonzero(np.any(changed,axis=0))
    return dict(nonzero_pixels=int(np.count_nonzero(changed)),maximum=int(np.abs(d).max()),
                alpha_pixels=int(np.count_nonzero(d[:,:,3])),
                bounds=[int(cols[0]),int(rows[0]),int(cols[-1]),int(rows[-1])],
                channel_min=d.min(axis=(0,1)).tolist(),channel_max=d.max(axis=(0,1)).tolist(),
                signed_sha256=hashlib.sha256(memoryview(d)).hexdigest())


def replay(root):
    """Reproduce the archived 229 signed FT-F control independently of the 232 collector."""
    import json
    a,b=(root/f'runs/r5-day-{arm}' for arm in ('F','FT'))
    checks=json.loads((root/'results/r5-day-F_r5-day-FT.json').read_text())['shots']
    require([x[0] for x in checks]==list(HISTORICAL),'Wrong archived shot set')
    records=[]
    for name,sha_a,sha_b,n in checks:
        raw0=decode(a/'data'/name,sha_a)
        raw1=decode(b/'data'/name,sha_b)
        detail=delta(raw0,raw1)
        require(detail['nonzero_pixels']==n and detail['signed_sha256']==HISTORICAL[name],
                'Historical negative changed '+name)
        records.append(dict(name=name,**detail))
    require([r['nonzero_pixels'] for r in records]==[28,109,442,1488,0] and
            [r['maximum'] for r in records]==[3,6,12,19,0], 'Archived control counts')
    return records


def replay_track(folder):
    keys={'flight.csv':'id period scene city t x y z speed mach bank yaw pitch streaming quality rt fx w h out_w out_h weather',
          'nora.csv':'serial id t uploads charged_bytes planar cx cy cz agl gear shot aircraft throttle'}
    out=[]
    for name,columns in keys.items():
        cols=columns.split()
        with (folder/'data'/name).open() as stream:
            out.append([tuple(row[k] for k in cols) for row in csv.DictReader(stream,strict=True)])
    return out


def compare(folders, **options):
    """Day order F, candidate, F. Dusk order F, candidate. No output files."""
    folders=list(map(Path,folders))
    require(len(folders) in (2,3),'Use a complete day triplet or dusk pair')
    runs=[COLLECT['extra'](f,**options) for f in folders]
    period=runs[0]['period']
    arms=['F',options.get('candidate','FN')]+(['F'] if period==0 else [])
    require([v['arm'] for v in runs]==arms and len(set(r['run'] for r in runs))==len(arms)
            and all(r['mode']=='nora-photos' and not r['exclude'] for r in runs),
            'Bad arm order, reused run or unstable capture')
    baseline=runs[0]
    for k in ('os','pin','synthetic','build','connection','period','validator_sha256','bundle_sha256','heat','battery'):
        require(all(r[k]==baseline[k] for r in runs), 'Unmatched '+k)
    tracks=[replay_track(f) for f in folders]
    require(all(t==tracks[0] for t in tracks),'Mismatched telemetry, stream or uploads')
    traces=[r['capture232']['frames'] for r in runs]
    expected=123 if period==0 else 5
    require(all(len(t)==expected for t in traces),'Incomplete frame set')
    result={'period':period,'repeat_F_checked':period==0,'synthetic':baseline['synthetic'],'runs':[v['run'] for v in runs], 'identity_verified':False,
            'grant_timing':False,'blocked':baseline['capture232']['blocked'],'pairs':[]}
    for j in ([2,1,0] if period==0 else [1]):
        left,right=(0,j) if j else (2,1)
        details=[]
        for i in range(expected):
            ref,probe=traces[left][i],traces[right][i]
            require(all(ref[k]==probe[k] for k in ('index','serial','marker','files','binding_sha256')),
                    f"Camera, city order or binding mismatch {ref['index']}")
            name=ref['files'][0]
            values=[]
            for f,frame in ((folders[left],ref),(folders[right],probe)):
                values.append(decode(f/'data'/name,frame['encoded_sha256'],frame['decoded_sha256']))
            d=delta(*values)
            history=(d['nonzero_pixels']>0 and period==0 and HISTORICAL.get(name)==d['signed_sha256'])
            details.append(dict(index=ref['index'],serial=ref['serial'],files=ref['files'],
                                encoded_equal=ref['encoded_sha256']==probe['encoded_sha256'],
                                historical_nonzero_match=history,**d))
        equal=not any(d['nonzero_pixels'] for d in details)
        result['pairs'].append(dict(left=left,right=right,decoded_equal=equal,frames=details))
        if period==0 and j==2 and not equal:
            result['comparison']='indeterminate, repeated F output changed'
            return result
    result['comparison']='identical decoded RGBA only' if all(p['decoded_equal'] for p in result['pairs']) else 'different decoded RGBA'
    return result
