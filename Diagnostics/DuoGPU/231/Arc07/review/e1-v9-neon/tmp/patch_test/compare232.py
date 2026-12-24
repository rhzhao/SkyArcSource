"""Strict RGBA structural comparison of sealed 232 captures. No identity or timing pass."""
import csv
import hashlib
import io
from functools import lru_cache
from pathlib import Path
import numpy as np
from PIL import Image

COLLECT_SHA='6d9ef66d9bb5e4ee6291f87399042126f272e2d09b22e75360c072aa8c55e50d'

def frozen_collect():
    path=Path(__file__).resolve().with_name('collect232.py')
    if not path.is_file() or path.is_symlink() or path.stat().st_nlink!=1:
        raise ValueError('Missing or linked v9 collector')
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=COLLECT_SHA:
        raise ValueError('Changed v9 collector')
    module={'__file__':str(path),'__name__':'_arc07_collect_v9'}
    exec(compile(raw,str(path),'exec'),module)
    return module

COLLECT=frozen_collect()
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


HISTORY_ROOT=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406')

@lru_cache(maxsize=5)
def historical_points(name,root=HISTORY_ROOT):
    """Sparse old FT-F positions. Revalidate source and decoded signed payload before use."""
    import json
    assert name in HISTORICAL
    rows=json.loads((root/'results/r5-day-F_r5-day-FT.json').read_text())['shots']
    require([r[0] for r in rows]==list(HISTORICAL),'Wrong archived shot set')
    _,f,ft,n=next(x for x in rows if x[0]==name)
    a=decode(root/'runs/r5-day-F/data'/name,f)
    b=decode(root/'runs/r5-day-FT/data'/name,ft)
    d=np.subtract(np.frombuffer(b,dtype='u1'),np.frombuffer(a,dtype='u1'),dtype='<i2').reshape(-1,4)
    idx=np.flatnonzero(np.any(d,axis=1))
    require(len(idx)==n and hashlib.sha256(memoryview(d)).hexdigest()==HISTORICAL[name],
            'Historical signed source changed '+name)
    val=d[idx].copy()
    idx.flags.writeable=False
    val.flags.writeable=False
    return idx,val

def coincidence(idx,old,now,changed,by_channel):
    """Denominators exclude channels zero on either side. A zero denominator gives null."""
    require(old.shape==now.shape==(len(idx),4),'Malformed historical comparison')
    both=(old!=0)&(now!=0)
    same=both&(np.sign(old)==np.sign(now))
    equal=both&(old==now)
    touched=np.any(now,axis=1)
    xy=int(np.count_nonzero(touched))
    def ratio(a,b):
        return a/b if b else None
    def channel(j):
        overlap=int(np.count_nonzero(both[:,j]))
        aligned=int(np.count_nonzero(same[:,j]))
        return dict(old_nonzero=int(np.count_nonzero(old[:,j])),new_nonzero=int(by_channel[j]),
                    overlap=overlap,same_sign=aligned,opposite_sign=overlap-aligned,
                    exact_signed=int(np.count_nonzero(equal[:,j])),same_sign_ratio=ratio(aligned,overlap))
    total=int(np.count_nonzero(both))
    aligned=int(np.count_nonzero(same))
    return dict(old_nonzero_pixels=len(idx),new_nonzero_pixels=changed,overlap_pixels=xy,
                old_only_pixels=len(idx)-xy,new_only_pixels=changed-xy,
                overlap_over_old=ratio(xy,len(idx)),overlap_over_new=ratio(xy,changed),
                overlapping_channels=total,same_sign_channels=aligned,opposite_sign_channels=total-aligned,
                same_sign_ratio=ratio(aligned,total),exact_signed_channels=int(np.count_nonzero(equal)),
                exact_signed_pixels=int(np.count_nonzero(np.all(old==now,axis=1)&touched)),
                channels={c:channel(j) for j,c in enumerate('RGBA')},
                overlap_xy=[[int(k)%2853,int(k)//2853] for k in idx[touched]])

def historical_overlap(a,b,detail,name,root=HISTORY_ROOT):
    idx,old=historical_points(name,root)
    right=np.frombuffer(b,dtype='u1').reshape(-1,4)
    left=np.frombuffer(a,dtype='u1').reshape(-1,4)
    now=np.subtract(right[idx],left[idx],dtype='<i2')
    changed=detail['nonzero_pixels']
    counts=np.count_nonzero(right!=left,axis=0) if changed else [0]*4
    return dict(source='229 day FT minus F',shot=name,signed_sha256=HISTORICAL[name],
                **coincidence(idx,old,now,changed,counts))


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
        metrics=historical_overlap(raw0,raw1,detail,name,root)
        require(metrics['overlap_pixels']==metrics['exact_signed_pixels']==n and
                metrics['same_sign_ratio']==(1.0 if n else None), 'Historical sign control '+name)
        records.append(dict(name=name,historical_overlap=metrics,**detail))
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
    separation=COLLECT['CLOCK']['ordered'](runs)
    tracks=[replay_track(f) for f in folders]
    require(all(t==tracks[0] for t in tracks),'Mismatched telemetry, stream or uploads')
    traces=[r['capture232']['frames'] for r in runs]
    expected=123 if period==0 else 5
    require(all(len(t)==expected for t in traces),'Incomplete frame set')
    result={'period':period,'repeat_F_checked':False,'F_pair_compared':period==0,'synthetic':baseline['synthetic'],'runs':[v['run'] for v in runs], 'identity_verified':False,
            'grant_timing':False,'blocked':baseline['capture232']['blocked'],'pairs':[]}
    result.update(assessment='indeterminate',separation=separation,chronology=[r['chronology'] for r in runs],
                  device_repeat_authenticated=False,clock_replay_screened=True,source_authenticated=False,
                  install_permitted=False,ledger_sha256=options['ledger_sha256'],
                  ledger=COLLECT['CLOCK']['audit_ledger'](options['debits'],options['ledger_sha256']))
    result['blocked']=list(result['blocked'])+[
        'independent authenticated launch, source and repeated-F evidence',
        'same-build integrated simulation reference for 14 Uniforms words',
        'dynamic epoch changes after first capture and in-place resource edits']
    result['fan_warnings']=[dict(run=r['run'],alerts=r['uniforms_v9']['fan_warnings']) for r in runs]
    result['fan_trend_calibrated']=False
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
            overlap=historical_overlap(*values,d,name) if period==0 and name in HISTORICAL else None
            details.append(dict(index=ref['index'],serial=ref['serial'],files=ref['files'],
                                encoded_equal=ref['encoded_sha256']==probe['encoded_sha256'],
                                historical_nonzero_match=history,historical_overlap=overlap,**d))
        equal=not any(d['nonzero_pixels'] for d in details)
        result['pairs'].append(dict(left=left,right=right,decoded_equal=equal,frames=details))
        if period==0 and j==2 and not equal:
            result['comparison']='indeterminate, repeated F output changed'
            return result
    result['comparison']='identical decoded RGBA only' if all(p['decoded_equal'] for p in result['pairs']) else 'different decoded RGBA'
    return result
