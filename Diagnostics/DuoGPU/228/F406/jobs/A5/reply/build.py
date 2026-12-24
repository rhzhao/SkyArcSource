"""Writes the arm files, their MSL and diffs, all inside reply/. Tests the contract."""
import sys,json,hashlib,difflib,importlib.util
from pathlib import Path
Q=Path(__file__).resolve().parent; F=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R2')
WHAT={'S3':'foam grain gate beside its consumer; recommended first','S3early':'foam grain gate at the submitted position','S124':'broad gradient, streak, mirror blur','S56':'sun lobes and RT miss blend','L':'lake and river branch, part == 7','ALLsubmitted':'all nine items, equals the submitted A5'}
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
def load(p):
    s=importlib.util.spec_from_file_location('arm_'+p.parent.name,p); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
def rejects(f,*a):
    try: f(*a); return False
    except (ValueError,TypeError): return True
core=(Q/'core.txt').read_text(); src={l:(F/(l+'.metal')).read_text() for l in ('daylight','clear_dusk','hardware','night','nocturnal')}; out={}
for arm,w in WHAT.items():
    d=Q if arm=='S3' else Q/'arms'/arm; d.mkdir(parents=True,exist_ok=True); (d/'candidate.py').write_text(core.replace('@ARM@',arm).replace('@WHAT@',w))
    m=load(d/'candidate.py'); r=out[arm]={'libs':{}}
    assert [n for n in dir(m) if not n.startswith('_') and callable(getattr(m,n))]==['transform']
    for l in ('daylight','clear_dusk'):
        s=src[l]; t=m.transform(s,l); assert t==m.transform(s,l)!=s
        (d/(l+'.metal')).write_text(t); x=list(difflib.unified_diff(s.splitlines(True),t.splitlines(True),'F/'+l,arm+'/'+l)); (d/(l+'.diff')).write_text(''.join(x))
        other='clear_dusk' if l=='daylight' else 'daylight'
        for a in ((s+' ',l),(t,l),(s,other),('',l),(s.replace('_e274','_e27x'),l),(None,l),(s.encode(),l),(s,None)): assert rejects(m.transform,*a),(arm,l,a[1])
        # nothing outside sea_fs and the part==7 block may change
        a0,b0=m._span(s,'metal::float4 landscape(\n'); a1,b1=m._span(t,'metal::float4 landscape(\n'); A,B=s[a0:b0],t[a1:b1]
        i,j=A.index('if (s_22.part == 7.0) {'),A.index('return _e1022;'); i2,j2=B.index('if (s_22.part == 7.0) {'),B.index('return _e1022;')
        assert A[:i]==B[:i2] and A[j:]==B[j2:]; h='fragment sea_fsOutput sea_fs(\n'; a2,b2=m._span(s,h); a3,b3=m._span(t,h); assert s[:a0]==t[:a1] and s[b0:a2]==t[b1:a3] and s[b2:]==t[b3:]
        if arm=='L': assert s[a2:b2]==t[a3:b3]
        elif arm!='ALLsubmitted': assert A==B
        r['libs'][l]={'in':sha(s),'out':sha(t),'bytes':len(t.encode())-len(s.encode()),'added':sum(k[0]=='+' for k in x)-1,'removed':sum(k[0]=='-' for k in x)-1}
        if arm=='ALLsubmitted': assert t==(Q.parent/(l+'.metal')).read_text(); r['equals_submitted']=True
    for l in ('hardware','night','nocturnal','anything'):
        s=src.get(l,'x'); assert m.transform(s,l) is s
    r['passthrough']=['hardware','night','nocturnal']; r['rejected_inputs']=16
(Q/'pins.json').write_text(json.dumps(out,indent=1)); print(json.dumps({a:{l:(v['out'][:12],v['added'],v['removed']) for l,v in r['libs'].items()} for a,r in out.items()},indent=0))
