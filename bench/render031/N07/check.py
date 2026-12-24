"""Read-only N07 cross-check. Uses only the two archived 27 A images in strips."""
from pathlib import Path
import re,hashlib,csv,json,os
from collections import Counter
for v in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[v]='1'
import numpy as np
from PIL import Image
D=Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
K=Path(__file__).resolve().parents[1]
P=D/'proof'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
for p in [K/'SS07/patch.py',K/'SS07/grid.rs',K/'SUN07/patch.py',K/'SUN07/decode.py',D/'solar/static.csv']:
    print(p,sha(p))
assert sha(K/'SS07/grid.rs')==sha(D/'level1/graphics/src/apple/solar31.rs')
for src in sorted((P/'AA').glob('*.metal')):
    a=src.read_text()
    records=[]
    for mode in ['Ssaudit','Ssuse']:
        path=P/mode/src.name
        b=path.read_text()
        records.append(sha(path))
        if src.stem in ('post','apple'):
            assert a==b
            continue
        audit=mode=='Ssaudit'
        assert b.count('ssData [[buffer(8)]]')==10 and b.count('ssCount [[buffer(9)]]')==10*audit
        assert b.count('= town_sun(ssData,')==6 and b.count('= landscape(ssData,')==5
        assert b.count('metal::atomic_fetch_add_explicit(c31')==8*audit
        assert b.count('if (cert31==1) return 1.0f;')==int(not audit)
        assert b.count('if (cert31==2) return 1.0 -')==int(not audit)
        start=b.index('\n// Solar31.')
        stop=b.index('float town_sun(',start)
        if mode=='Ssaudit':
            shared=b[start:stop]
        else:
            assert shared==b[start:stop]
        b=b[:start]+b[stop:]
        b=re.sub(r'^.*(?:ssData \[\[|ssCount \[\[|device const metal::float2\* ssData,|p31 =|cert31 =|if \(cert31==|j31=|c31=|atomic_fetch_add_explicit\(c31).*\n','',b,flags=re.M)
        b=b.replace('(ssData, ssCount, ','(').replace('(ssData, ','(')
        assert b==a,src
    print('remove added code == AA',src.name,*records)
runs=[]
for key in ['Sunprobe','Sunprobe_inv']:
    d=D/'survey'/f'{key}-{key}-1-photo-diagnose'
    m=json.loads((d/'run.json').read_text())
    assert (d/'ok').exists() and m['env']['DIAG_PREGRADE']=='1'
    assert m['libs'][key]=={p.name:sha(p) for p in (P/key).glob('*.metal')}
    assert m['libs'][key]==json.loads((D/'jobs/SUN07/libs'/key[3:]/'diagnostic.json').read_text())['outputs']
    rows=[r for r in csv.DictReader((d/'raw.csv').open()) if r['id']=='27']
    assert len(rows)==4 and all(r['pending']=='false' and r['lib']=='clear_dusk' for r in rows)
    assert [r['arm'] for r in rows]==list('ABBA')
    dif=[r for r in csv.DictReader((d/'diff.csv').open()) if r['id']=='27']
    assert [r['pair'] for r in dif]==['AA','BB','AB','AB2'] and all(int(r['n'])==0 for r in dif)
    assert sha(d/'A/27.png')==sha(d/'B/27.png')
    print(key,'27 A=B',sha(d/'A/27.png'),m['sha256'])
    runs.append((m['sha256'],m['profiles'],m['ids'],[tuple(r[k] for k in 'id ms weather vis lib quality rep slot arm frame serial heat pending sea skip'.split()) for r in rows],Image.open(d/'A/27.png')))
assert runs[0][:-1]==runs[1][:-1]
imgs=[r[-1] for r in runs]
assert all(i.size==(1536,1081) for i in imgs)
# Integer LUT in doubled byte units, independent of the original float decoder.
lut=np.full(256,-1,dtype=np.int16)
for k in range(16):
    lut[20+14*k:26+14*k]=k
hist=Counter()
lookup=['land_terrain','land_architectural','land_other','tree','air','sea','traffic','skin']
stats={s:Counter() for s in lookup}
example={}
for y in range(0,1081,32):
    a,b=[np.asarray(img.crop((0,y,1536,min(y+32,1081))),dtype=np.int16)[:,:,:3] for img in imgs]
    ka,kb=lut[a],lut[255-b]
    same=(a==b).all(2)
    both=~same&(ka>=0).all(2)&(kb>=0).all(2)
    eq=(ka==kb).all(2)
    comp=(abs(a+b-255)<=3).all(2)
    agree=both&eq&comp
    s,t,x=ka.transpose(2,0,1)
    ok=(s>=1)&(s<=8)&np.isin(t,[0,1,3,7,15])&(((x&1)==0)|(t>=7))&((x<8)|(t==15))&((s<=3)|((x&6)==0))&((x&6)!=4)
    valid=agree&ok
    group={'uninstrumented':same,'undecodable':~same&~both,'violation':agree&~ok,'disagree_comp_only':both&eq&~comp,'union':both&~(eq&comp),'strict':valid}
    group.update({'disagree_'+k:both&(ka[:,:,j]!=kb[:,:,j]) for j,k in enumerate(['src','stage','extra'])})
    for k,mask in group.items():hist[k]+=int(mask.sum())
    for label,mask in [('overlap',group['disagree_src']&group['disagree_stage']&group['disagree_extra']),('comp',group['disagree_comp_only']),('shadow_no_diff',valid&(s==2)&(t==7)&(x==1))]:
        if label not in example and mask.any():
            j,i=map(int,np.argwhere(mask)[0])
            example[label]=((i,j+y),a[j,i].tolist(),b[j,i].tolist(),ka[j,i].tolist(),kb[j,i].tolist())
    for n,src in enumerate(lookup,1):
        m=valid&(s==n)
        st,ex=t[m],x[m]
        issued=st>=3
        shadow=(ex&1)>0
        residual=(ex&2)>0
        flags=dict(not_called=st==0,early_out=st==1,any_miss=st==3,any_near=st==7,any_far=st==15,issued=issued,requery=st==15,shadowed=shadow,residual_float=residual,residual_visible=(ex&4)>0,lim_mismatch=ex>=8)
        if n<=3:flags.update(issued_no_residual=issued&~residual,shadowed_no_residual=shadow&~residual,noise_residual_unshadowed=~shadow&residual)
        stats[src].update({k:int(v.sum()) for k,v in flags.items()})
        stats[src]['strict']+=len(st)
hist['pixels']=1536*1081
print('27',hist,'witnesses xy,positive RGB,inverse RGB,decoded+,decoded-',example)
rows=[r for r in csv.DictReader((D/'solar/static.csv').open()) if r['id']=='27']
assert [r['source'] for r in rows]==lookup
for row in rows:
    src=row['source']
    for k,v in row.items():
        if k in ('source','id'):continue
        if v=='':assert k not in stats[src]
        else:assert int(v)==(stats[src][k] if k in stats[src] else hist[k]),(src,k,v)
    print(src,*(stats[src][k] for k in 'strict issued any_miss any_near any_far shadowed residual_float residual_visible shadowed_no_residual'.split()))
for count in [3,8]:
    total=Counter()
    for src in lookup[:count]:total.update(stats[src])
    print('sum',count,total)
print('all 8 rows and frame fields match')
