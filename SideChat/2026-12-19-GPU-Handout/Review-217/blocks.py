"""Recount existing SkyArc 217 masks without launching the game or executing candidate code.
Usage: python3 -B blocks.py NEW_OUTPUT_DIR [ABSOLUTE_STORAGE_ROOT]
Requires numpy and Pillow. Outputs only new CSV files. Pixel counts are not hardware ray counts.
"""
import csv, json, hashlib, sys
from pathlib import Path
import numpy as np
from PIL import Image
from collections import Counter

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def rows(p):
    with p.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))
def emit(p,records):
    with p.open("x",encoding="utf-8",newline="") as f:
        w = csv.DictWriter(f,fieldnames=list(records[0]))
        w.writeheader()
        w.writerows(records)
def rgb(path):
    with Image.open(path) as im:
        assert im.size==(1536,1081)
        return np.asarray(im.convert('RGB')).astype(np.int16)

def decode(p,q):
    # Equivalent strict complement selection to cbd_read.py, with separate rejected pixels.
    a=rgb(p); b=rgb(q)
    code=(a-15)//14
    good=((np.abs(a+b-255)<=3)&(np.abs(a-22-code*14)<=2)).all(axis=-1)
    g,k,flags=code.transpose(2,0,1)
    valid=good&(g>=1)&(g<=11)&(k>=0)&((k<=4)|((k>=7)&(k<=9)))&(flags>=0)&(flags<=15)
    assert not (valid & (k==0) & (flags!=0)).any()
    unclear=(~valid)&(a!=b).any(axis=-1)
    return np.where(valid,g,0),k,flags,unclear

def measure(idx,s,groups,kind,flags,unclear,ref):
    h,w=groups.shape
    # Identify exactly the two direct glass families, excluding lake, sky, tower, etc.
    on=((groups==3)|(groups==4))&(kind!=0)
    y,x=on.nonzero()
    gid=groups[y,x]
    hit=kind[y,x]%5
    fl=flags[y,x]
    opaque=fl&1>0
    tested=fl&8>0
    assert len(x)==ref['queries']
    for name,v in [('terrain',hit==4),('aircraft',hit==2),('city',hit==3),('miss',hit==1),
                   ('tested_relief',tested),('opaque_hit',opaque),('accepted_city',(fl&4)>0)]:
        assert int(v.sum())==ref[name],(idx,name)
    cols=(w+s-1)//s
    key=(y//s)*cols+x//s
    n=cols*((h+s-1)//s)
    def count(bins):
        return np.bincount(bins,minlength=n)
    q=count(key)
    uy,ux=unclear.nonzero()
    uncertain=count((uy//s)*cols+ux//s)>0
    full=(q==s*s)&((count(key[gid==3])==0)|(count(key[gid==4])==0))
    assert not (uncertain&full).any()
    result=dict(frame=idx,time_s=round(idx/30,5),side_px=s,screen_unclassified=int(unclear.sum()),
                samples=len(x),active_blocks=int((q>0).sum()),full_blocks=int(full.sum()),
                full_samples=int(q[full].sum()),uncertain_samples=int(q[uncertain].sum()),
                terrain_win=int((hit==4).sum()),city_win=int((hit==3).sum()),aircraft_win=int((hit==2).sum()),
                initial_city_then_terrain=int(((hit==4)&((fl&4)>0)).sum()),terrain_test=int(tested.sum()))
    for label,yes in [('miss',hit==1), ('no_opaque_city',~opaque), ('terrain_test_miss',tested&(hit!=4))]:
        # All eligible facade32/37 pixels in one block satisfy the same predicate.
        match=(q>0)&(q==count(key[yes]))
        result[label]=int(yes.sum())
        result[label+'_subset_samples']=int(q[match&~uncertain].sum())
        result[label+'_full_blocks']=int((match&full).sum())
        result[label+'_full_samples']=int(q[match&full].sum())
        assert result[label+'_full_samples']<=result[label+'_subset_samples']<=result[label]
    return result

def main():
    out=Path(sys.argv[1]); out.mkdir(parents=True,exist_ok=True)
    volume=Path(sys.argv[2] if len(sys.argv)>2 else '/Volumes/SkyArcStorage')
    root=volume/'Diagnostics/Sprint217/stock'
    tables=volume/'Deliveries/Sprint217/Evidence/Track'
    assert sha(root/'cbd-mask.csv')==sha(tables/'cbd-mask.csv')
    dirs=[root/'nora'/(c+'-1-1-strip-mask') for c in ['MixCBD2','MixCBD2R']]
    files=sorted(x.name for x in dirs[0].glob('frame-*.png'))
    assert len(files)==81 and files==sorted(x.name for x in dirs[1].glob('frame-*.png'))
    runs=[]; checks=[]
    for d in dirs:
        meta=json.loads((d/'run.json').read_text())
        assert (d/'ok').is_file() and meta['aircraft']=='Arc07'
        for file,digest in meta['libs'].items():
            assert sha(root/'proof'/d.name.split('-')[0]/file)==digest
        raw=rows(d/'raw.csv')
        assert len(raw)==690 and all(x['lib']=='clear_dusk' and x['period']=='1' and x['quality']=='1' for x in raw)
        runs.append((meta['route'],meta['exe'],[tuple(v for k,v in row.items() if k not in ('gpu_ms','encode_ms','pending','allocated')) for row in raw]))
    assert runs[0]==runs[1]
    masks=rows(tables/'cbd-mask.csv')
    assert len(masks)==81*12
    results=[]
    for name in files:
        idx=int(name[6:10])
        assert raw[61+idx-1]['frame']==str(idx)
        before=[d/name for d in dirs]
        checks.append(dict(frame=idx,positive=sha(before[0]),inverse=sha(before[1])))
        array=decode(*before)
        source=[r for r in masks if int(r['frame'])==idx]
        ref=Counter()
        assert len(source)==12 and len(set(r['group'] for r in source))==12
        for r in source:
            if r['group'] in ('facade32','facade37'):
                ref.update({k:int(v) for k,v in r.items() if k not in ('frame','t','group')})
        assert int(array[-1].sum())==sum(int(r['unclassified']) for r in source)
        for s in (4,8,16):
            results.append(measure(idx,s,*array,ref))
    emit(out/'blocks.csv',results);emit(out/'pairs.csv',checks)
    scopes=[('all_81',0,630),('port',185,215),('dome',258,288),('lake',429,459),('east',489,519),('exit',534,564),('E085_anchor',504,505)]
    summary=[]
    for tag,lo,hi in scopes:
        for side in (4,8,16):
            sel=[r for r in results if lo<=r['frame']<hi and r['side_px']==side]
            summary.append(dict(window=tag,side_px=side,frames=len(sel),frame_ids=' '.join(str(r['frame']) for r in sel),
                                **{k:sum(r[k] for r in sel) for k in list(results[0])[3:]}))
    emit(out/'summary.csv',summary)
    print('Verified',len(files),'input pairs, exported',len(results),'frame-size records.')
    for r in summary:
        if r['side_px']==8 or r['window']=='E085_anchor':
            print(r)
if __name__=='__main__':
    main()
