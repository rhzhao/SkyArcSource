"""Offline checks of archived source, run inputs and small CSVs. No renderer."""
from pathlib import Path
from statistics import median
from hashlib import sha256
from collections import Counter
import csv, json, re, difflib
a=Path(__file__).resolve().parent
d=a.parents[1]
s=d/'stock'
b=s/'proof/M03stable'
m=s/'proof/MixS11'
x=d/'jobs/FX12/roofB'
def sha(p):return sha256(p.read_bytes()).hexdigest()
def rows(p):
    with p.open() as f:return list(csv.DictReader(f))
def manifest(p):return {f.name:sha(f) for f in sorted(p.glob('*.metal'))}
def tree(p):return {str(f.relative_to(p)):sha(f) for f in p.rglob('*') if f.is_file()}
src0,src1=tree(b/'src'),tree(m/'src')
assert src1==tree(m/'S11') and src0.keys()==src1.keys()
delta=sorted(k for k in src0 if src0[k]!=src1[k])
assert delta==['graphics/shaders/common.wgsl','graphics/shaders/scene.wgsl']
assert [k for k in src0 if sha(s/'frozen'/k)!=src0[k]]==[delta[1]]
df=''.join(''.join(difflib.unified_diff((b/'src'/k).read_text().splitlines(True),(m/'src'/k).read_text().splitlines(True),'a/'+k,'b/'+k)) for k in delta)
assert df==(m/'patch.diff').read_text()
author=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030/S11/patch.py')
assert sha(author)==(m/'authors.txt').read_text().split()[0]
assert all(src0[k] in author.read_text() for k in delta)
base,cand,aa=manifest(b),manifest(m),manifest(s/'proof/AA')
assert len(base)==7 and base.keys()==cand.keys()==aa.keys()
for p,mf in [(b,base),(m,cand)]:
    assert mf=={n:v for v,n in (l.split() for l in (p/'SHA256SUMS').read_text().splitlines())}
    assert (p/'daylight.metal').read_text().replace('g.sun.w','0.24f').replace('g.climate.x','0.0f').replace('g.atmosphere.x','0.0f')==(p/'clear_dusk.metal').read_text()
libs={}
for name in base:
    old,new=[(p/name).read_text() for p in (b,m)]
    found={}
    for k,pat in dict(entries=r'^(?:vertex|fragment|kernel)\s+\w+\s+\w+\(',bindings=r'\[\[(?:texture|sampler|buffer)\(\d+\)\]\]',rt_calls=r'\w+\.intersect\([^;]+;',uniform_reads=r'g\.(?:sun\.w|climate\.x|atmosphere\.x)',half=r'\b(?:packed_)?half\d?\b',derivatives=r'metal::(?:dfdx|dfdy|fwidth)\(').items():
        q1,q2=[re.findall(pat,t,re.M) for t in (old,new)]
        assert (Counter(q1)==Counter(q2) if k=='uniform_reads' else q1==q2),(name,k)
        found[k]=len(q1)
    assert not found['half']
    assert (old==new)==(name=='post.metal')
    if old!=new:
        assert 'aerial_clouds(' in old and 'aerial_clouds(' not in new
        assert 'metal::smoothstep(3290.0, 5180.0' in new and '>= 5180.0' in new
        assert new.count('fog_share(')==3 and new.count('fog_apply(')==4 and new.count('terra_far(')==2
        assert '0.5, 12.0, g,' in new and '0.5, 12.0, g,' in old
        night=re.search(r'bool at_night\(.*?\) \{(.*?)\n\}',new,re.S).group(1)
        found['at_night']=night.strip()
        found['FogShare']=re.search(r'struct FogShare \{(.*?)\};',new,re.S).group(1).strip()
        assert 'packed_float3' in found['FogShare']
        funcs={q[2]:q[3] for q in re.finditer(r'^(?:(vertex|fragment|kernel) )?(?:\w+::)?\w+ (\w+)\([^;{]*\) \{(.*?)^\}',new,re.M|re.S)}
        entries=re.findall(r'^(?:vertex|fragment|kernel) \w+ (\w+)\(',new,re.M)
        assert set(entries)<=funcs.keys()
        graph={k:set(re.findall(r'\b(\w+)\(',body)) & funcs.keys() for k,body in funcs.items()}
        def reachable(key,target,seen):
            if key==target:return True
            if key in seen:return False
            seen.add(key)
            return any(reachable(q,target,seen) for q in graph[key])
        for key in ('fog','terra_far'):
            found[key+'_syntactic_callers']=[e for e in entries if reachable(e,key,set())]
    libs[name]=dict(m03=base[name],s11=cand[name],**found)
def fixed(name,control,target):
    root=s/'run'/name
    meta=json.loads((root/'inputs.json').read_text())
    assert meta['control']==control and meta['sources']==target and meta['aircraft']=='Arc07'
    assert meta['left_sea']==meta['right_sea']==1 and (root/'ok').is_file()
    raw=rows(root/'raw.csv')
    assert all(int(r['serial'])==n for n,r in enumerate(raw,1))
    result={}
    for cam,ms in [('27','2500'),('20','2000'),('21','3600'),('28','7850')]:
        rec=[r for r in raw if r['id']==cam]
        assert len(rec)==128 and all((r['ms'],r['weather'],r['vis'],r['lib'],r['quality'],r['heat'],r['pending'],r['sea'],r['skip'])==(ms,'0','0','hardware','2','1','false','1','0') for r in rec)
        blocks=[]
        for j,order in enumerate(['ABBA','BAAB']*2):
            block=[r for r in rec if int(r['rep'])==j]
            assert [(int(r['slot']),r['arm'],int(r['frame'])) for r in block]==[(i,o,k) for i,o in enumerate(order) for k in range(3,11)]
            assert all(float(r['gpu_ms'])>0 and float(r['encode_ms'])>0 for r in block)
            slots=[median(float(r['gpu_ms']) for r in block if int(r['slot'])==i) for i in range(4)]
            drift=max(abs(v-w)/min(v,w) for v,w in zip(slots,slots[::-1]))
            left,right=[median(x for x,k in zip(slots,order) if k==v) for v in 'AB']
            blocks.append(dict(rep=j,order=order,left=left,right=right,gain=left-right,drift=drift,valid=drift<.1,slots=slots))
        good=[v for v in blocks if v['valid']]
        def percentile(arm,p):
            vals=sorted(float(r['gpu_ms']) for r in rec if r['arm']==arm and blocks[int(r['rep'])]['valid'])
            t=(len(vals)-1)*p
            j=int(t)
            return vals[j]+(vals[j+1]-vals[j])*(t-j)
        gain=median(v['gain'] for v in good)
        left=median(v['left'] for v in good)
        result[cam]=dict(t_ms=ms,blocks=blocks,valid=len(good),orders=sorted(set(v['order'] for v in good)),left_ms=left,paired_ms=gain,pct=100*gain/left,max_abs=max(abs(v['gain']) for v in good),all_positive=all(v['gain']>0 for v in good),p95=[percentile(v,.95) for v in 'AB'],p99=[percentile(v,.99) for v in 'AB'])
    return dict(path=str(root),binary=meta['binary'],raw_sha=sha(root/'raw.csv'),cases=result)
ctrl=fixed('BBXvsXBB-time-2-c2',base,base)
trial=fixed('BBXvsXMixS11-time-2-first',base,cand)
assert ctrl['binary']==trial['binary']
for i,t in trial['cases'].items():
    c=ctrl['cases'][i]
    t['threshold']=max(.5,.03*t['left_ms'],c['max_abs'])
    t['sufficient']=all(v['valid']>=3 and len(v['orders'])==2 for v in [c,t])
    t['screen']=t['sufficient'] and t['all_positive'] and t['paired_ms']>t['threshold']
roof={}
for label,libs_ref in [('A-1-1-strip-later',aa),('A-1-1-strip-roof',aa),('SEA-1-1-strip-late',aa),('M03stable-1-1-strip-roof',base),('B-1-1-strip-roof',base)]:
    root=s/'nora'/label
    meta=json.loads((root/'run.json').read_text())
    row=next(v for v in rows(root/'raw.csv') if v['frame']=='488')
    assert meta['aircraft']=='Arc07' and meta['libs']==libs_ref and (root/'ok').exists()
    assert row['skip']=='0' and row['pending']=='0' and row['planar']=='1'
    roof[label]=dict(exe=meta['exe'],route=meta['route'],lib=meta['libs']['clear_dusk.metal'],frame=sha(root/'frame-0488.png'),pose=[row[k] for k in 'serial id t x y z cx cy cz lib quality period'.split()],proof=row['proof'])
for k in ['exe','route','pose']:assert all(v[k]==next(iter(roof.values()))[k] for v in roof.values())
sha488=[v['frame'] for v in roof.values()]
assert sha488[0]==sha488[1]==sha488[2]!=sha488[3]==sha488[4]
rx=next(r for r in rows(x/'frames.csv') if r['frame']=='488')
assert rx['A_sha256']==sha488[0] and rx['B_sha256']==sha488[-1]
print(json.dumps(dict(source_count=len(src0),delta={k:[src0[k],src1[k]] for k in delta},author=sha(author),patch=sha(m/'patch.diff'),metal=libs,ctrl=ctrl,trial=trial,roof=roof),indent=2))
