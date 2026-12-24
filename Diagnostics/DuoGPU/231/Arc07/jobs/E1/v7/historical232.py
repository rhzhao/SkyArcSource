"""Replay 221 signed GS envelope independently against archived 229 FT minus F.
All calculations in memory. Never edit or emit a historical image.
"""
from pathlib import Path
import csv,json,sys
import numpy as np
from cpu232 import HERE,digest
import compare232 as d
ROOT=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/images/b221')

def series():
    index=ROOT/'splitG.csv'
    maps=ROOT/'splitDiff1/maps.csv'
    assert digest(index)=='68dbaeec0c37f996a91464c33d2ab1b2568e42575ca144436ba0fee6fccaafaa'
    assert digest(maps)=='e15ac7a18414150f6ec85080ec908b01a6384fb66e6065d77743513c8dbf344b'
    samples=list(csv.DictReader(index.open()))
    expected={r['shot']:r['signed_map221'] for r in csv.DictReader(maps.open()) if r['period']=='0'}
    evidence=[]
    for name,signed in d.HISTORICAL.items():
        records=[r for r in samples if r['period']=='0' and r['q']=='1' and r['image']==name]
        base=[r for r in records if r['arm']=='A']
        gs=[r for r in records if r['arm']=='GS']
        assert len(base)==5 and len(gs)==1
        paths=[]
        def raw(record):
            path=Path(record['path'])
            assert path.name==name and path.resolve().is_relative_to(ROOT.parents[1]/'frames/b221/images')
            paths.append(dict(path=str(path),sha256=record['sha256']))
            return np.frombuffer(d.decode(path,record['sha256']),dtype='u1')
        first=raw(base[0])
        lo=first.copy();hi=first.copy()
        for item in base[1:]:
            x=raw(item)
            np.minimum(x,lo,out=lo)
            np.maximum(x,hi,out=hi)
        new=raw(gs[0])
        clamped=np.clip(new,lo,hi)
        a,b=clamped.tobytes(),new.tobytes()
        detail=d.delta(a,b)
        assert signed==detail['signed_sha256']==expected[name]
        stats=d.historical_overlap(a,b,detail,name)
        assert stats['new_only_pixels']==stats['old_only_pixels']==0
        assert stats['exact_signed_pixels']==stats['overlap_pixels']==detail['nonzero_pixels']
        assert stats['same_sign_ratio']==(1.0 if detail['nonzero_pixels'] else None)
        evidence.append(dict(shot=name,input_221=paths,old_229=stats,delta_221=detail))
        print('221 GS beyond A envelope vs 229 FT-F',name,detail['nonzero_pixels'],stats['same_sign_channels'],flush=True)
    assert [r['delta_221']['nonzero_pixels'] for r in evidence]==[28,109,442,1488,0]
    return evidence

def partial():
    # A synthetic residual array at historical coordinates, plus one new pixel.
    # First old position matches exactly. Second has inverse signs. Third only
    # changes alpha. All remaining previous differences are deliberately absent.
    name='Nora-01.png'
    idx,old=d.historical_points(name)
    assert len(idx)>3 and not np.any(old[:,3])
    different=next(n for n in range(2853) if n not in idx)
    zeros=np.full((2853*2007,4),128,dtype='u1')
    changed=zeros.copy()
    changed[idx[0]]=zeros[idx[0]]+old[0]
    changed[idx[1]]=zeros[idx[1]]-old[1]
    changed[idx[2],3]+=1
    changed[different,2]-=1
    a,b=zeros.tobytes(),changed.tobytes()
    delta=d.delta(a,b)
    stats=d.historical_overlap(a,b,delta,name)
    n,m=[int(np.count_nonzero(x)) for x in old[:2]]
    assert delta['signed_sha256']!=d.HISTORICAL[name] and delta['nonzero_pixels']==4
    assert stats['overlap_pixels']==3 and stats['new_only_pixels']==1 and stats['old_only_pixels']==25
    assert stats['exact_signed_pixels']==1 and stats['channels']['A']['overlap']==0
    assert stats['same_sign_channels']==n and stats['opposite_sign_channels']==m
    assert stats['same_sign_ratio']==n/(n+m)
    assert stats['overlap_xy']==[[int(k)%2853,int(k)//2853] for k in idx[:3]]
    control=d.historical_overlap(a,b,delta,'Nora-05.png')
    assert control['overlap_pixels']==0 and control['same_sign_ratio'] is None
    print('partial XY control',stats['overlap_pixels'],'same / opposite channels',n,m,flush=True)
    return dict(synthetic=True,partial_01=stats,zero_reference_05=control,
                grant_timing=False,identity_verified=False)

if __name__=='__main__':
    assert sys.argv[1].isalnum()
    out=HERE/'samples'/sys.argv[1]
    with (out/'historical-controls.json').open('x') as f:
        json.dump(dict(signed_221_vs_229=series(),partial=partial()),f,indent=2)
