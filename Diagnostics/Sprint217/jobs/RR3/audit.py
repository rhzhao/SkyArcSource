from pathlib import Path
import hashlib,re
D=Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
S=D.parents[1]/'Workspace/SkyArcEngine'
K=S/'bench/render030'
B=D/'proof/M03stable'
T=D/'target/release/build/sky-arc/43fc1ceebe20abd7/out'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(base,manifest):
 data=manifest.read_text().splitlines()
 for line in data:
  h,name=line.split(None,1)
  assert sha(base/name)==h,base/name
 print('verified',base,manifest,len(data))
for d in ('baseline','proof/AA','regenerated'):check(D/d,D/'A1.sha256')
check(B,B/'SHA256SUMS')
check(K/'RA',K/'RA/SHA256SUMS')
check(K/'RB',D/'jobs/RB/K.SHA256SUMS')
for f in ['fglass.spv','fglass_probe.macos.metal','fglass_probe.ios.metal']:
 assert sha(K/'RA/gen'/f)==sha(D/'jobs/RA/out/repro'/f)
for a,b in [('q_wave.spv','q_wave.spv'),('q_probe.ios.metal','ios/q_probe.metal'),('q_probe.metal','macos/q_probe.metal')]:
 assert sha(K/'RB/gen'/a)==sha(D/'jobs/RB/build/b3'/b)
print('repro RA RB spv macos ios match')
for f in ['graphics/external_aircraft.rs','graphics/native_shaders.rs','graphics/src/apple/route.rs']:
 for d in (D/'frozen',D/'lab',S):
  print(d/f,sha(d/f))
for p in [D/'crew.py',D/'crewui.py',K/'run.py',K/'replay.rs',K/'nora.py',K/'nora.rs',K/'MA/patch.py',K/'MB/patch.py',D/'lab/graphics/src/apple/route/nora.rs',S/'graphics/src/apple/route/nora.rs']:
 print(p,sha(p))
def fun(s,n):return re.findall(r'^metal::float3 '+n+r'\(\n.*?^\}',s,re.M|re.S)
def mask(s,kind):
 if kind=='RA':
  s=re.sub(r'^// render030 RA .*?^\}\n\n','',s,flags=re.M|re.S)
  return s.replace(fun(s,'facade_glass')[0],'@')
 s=re.sub(r'^// render030 RB .*?\n','',s,flags=re.M)
 for n in ('packet','swell'):s=s.replace(fun(s,n)[0],'@')
 return s
for p in sorted(B.glob('*.metal')):
 a,b,t=(x/p.name for x in [D/'baseline',B,T])
 print(p.name,'A B T',sha(a),sha(b),sha(t))
 if p.stem in ['post','apple']:continue
 texts=[x.read_text() for x in (a,b,t)]
 for n in ('facade_glass','packet','swell'):
  f=[fun(s,n) for s in texts]
  assert all(len(x)==1 for x in f)
  print(n,'B==A,B==T',f[1]==f[0],f[1]==f[2])
 for k,j in [('RA','selftest/patched'),('RB','out/r217')]:
  f=D/'jobs'/k/j/p.name
  s=f.read_text()
  assert mask(s,k)==mask(texts[1],k)
  assert all(s.count(key)==texts[1].count(key) for key in ['g.sun.w','g.atmosphere.x','g.climate.x','tracer.intersect(','g.seat.z','[[texture(','[[buffer(','[[sampler('])
  print(k,sha(f),'outside unchanged, seat B,T,patched',*[x.count('g.seat.z') for x in (texts[1],texts[2],s)])
 for k in ('MA','MB'):
  code=(K/k/'patch.py').read_text()
  assert sha(b) in code and sha(t) not in code
def norm(s):
 s=re.sub(r'\b_e\d+\b','_e',s)
 return re.sub(r'\b([A-Za-z][A-Za-z0-9]*(?:_[A-Za-z][A-Za-z0-9]*)*)_\d+\b',r'\1',s)
for p in sorted(B.glob('*.metal')):
 if p.stem in ['post','apple']: continue
 for n in ['packet','swell']:
  assert len(set(norm(fun((x/p.name).read_text(),n)[0]) for x in (D/'baseline',B,T)))==1
print('all five normalized packet/swell match across A B T')
