import difflib,hashlib,json,re,struct,subprocess,random
from pathlib import Path
import candidate as c
J=Path(__file__).resolve().parent
R=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R2')
CHECK='/Volumes/SkyArcStorage/Temp/DuoGPU/223/Solar01/mslcheck'
def refused(f):
    try:f()
    except ValueError:return True
    raise AssertionError('accepted bad input')
def struct_of(s,n):return re.search(r'struct '+n+r' \{\n(.*?)\};',s,re.S).group(1)
def fields(s,n):return {l:(t,(q or '').strip(', ')) for t,l,q in re.findall(r'(\S+) \w+ \[\[user\((loc\d)\)(, \w+)?\]\]',struct_of(s,n))}
W={'float':1,'metal::float2':2,'metal::float3':3,'metal::float4':4}
out={}
for lib in c.PINS:
    src=(R/(lib+'.metal')).read_text()
    for name,f in (('main',c.transform),('exact',c.transform_exact)):
        dst=f(src,lib);assert dst==f(src,lib)
        refused(lambda:f(src+' ',lib));refused(lambda:f(dst,lib));refused(lambda:f(src.replace('loc5','loc6',1),lib))
        refused(lambda:f(src,'clear_dusk' if lib=='daylight' else 'daylight'))
        folder=J/('out' if name=='main' else 'out_exact');folder.mkdir(exist_ok=True)
        p=folder/(lib+'.metal');p.write_text(dst)
        d=list(difflib.unified_diff(src.splitlines(True),dst.splitlines(True),'F','C2-'+name,n=0))
        (folder/(lib+'.diff')).write_text(''.join(d))
        vs=fields(dst,'facade_vsOutput')
        for fs in ('facade_fsInput','facade_clip_fsInput'):
            x=fields(dst,fs);assert {k:v[0] for k,v in x.items()}=={k:v[0] for k,v in vs.items()}
        x=fields(dst,'facade_fsInput')
        count=lambda q:sum(W[t] for t,m in x.values() if (m=='flat')==q)
        r=subprocess.run([CHECK,str(p)],capture_output=True,text=True)
        out[lib+'/'+name]=dict(sha=hashlib.sha256(dst.encode()).hexdigest(),changed=sum(l[0] in '+-' and l[:3] not in('+++','---') for l in d),perspective=count(False),flat=count(True),mslcheck=r.returncode,log=(r.stdout+r.stderr)[-300:])
for lib in ('hardware','nocturnal','night'):
    s=(R/(lib+'.metal')).read_text();assert c.transform(s,lib) is s
# Float32 model of generic perspective interpolation. A model, not the AGX formula.
f=lambda x:struct.unpack('f',struct.pack('f',x))[0]
def interp(v,b,q):
    n=d=0.
    for a,l,w in zip(v,b,q):
        m=f(l*w);d=f(d+m);n=f(n+f(a*m))
    return f(n/d)
rnd=random.Random(228);N=200000;stats={}
def bary():
    a,b=sorted((rnd.random(),rnd.random()));return [f(a),f(b-a),f(1-b)],[f(1/rnd.uniform(5,9000)) for _ in range(3)]
for k in (32.,37.,49.,51.,54.):
    stats['constant %g inexact'%k]=sum(interp([k]*3,*bary())!=k for _ in range(N//5))/(N//5)
bad=0;worst=0.
for _ in range(N):
    eye=f(rnd.uniform(-3000,3000));centre=rnd.uniform(-4000,4000)
    p=[f(centre+rnd.uniform(-20,20)) for _ in range(3)];b=bary()
    e=abs(interp(p,*b)-f(interp([f(x-eye) for x in p],*b)+eye));bad+=e>0;worst=max(worst,e)
stats['p rebuilt from local+eye differs']=bad/N;stats['worst metres']=worst
out['model']=stats
(J/'selftest.json').write_text(json.dumps(out,indent=1));print(json.dumps(out,indent=1))
