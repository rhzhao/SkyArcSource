"""Re-anchor reviewed shader deltas on the fixed 217 fleet + M03stable layout.
Inputs are pinned independently of the authors' 216 checks. Never patch a binary.
"""
from pathlib import Path
import hashlib, json, re, runpy, sys,traceback
from run import D,ROOT,digest
assert ROOT!=D
B=D/'proof/M03stable'
OLD=ROOT/'proof/M03stable'
PIN='f5e8354e147647c4874cdb1325f52a67e3660409a91940034ed9836710b740df'
assert digest(B/'SHA256SUMS')==PIN
libs={p.name:p.read_text() for p in sorted(B.glob("*.metal"))}
def sums(data):
 return ''.join(hashlib.sha256(s.encode()).hexdigest()+'  '+k+'\n' for k,s in sorted(data.items()))
assert (B/'SHA256SUMS').read_text()==sums(libs) and len(libs)==7
assert all(digest(p)==h for h,n in (l.split() for l in (OLD/'SHA256SUMS').read_text().splitlines()) for p in [OLD/n])
def make(name):
 key,_,variant=name.partition(':')
 path=(Path(__file__).parent if key[0]=='M' else ROOT/'jobs')/key/'patch.py'
 if key in ['RA','RB']:
  path=ROOT/'jobs/RC/bridge.py'
  m=runpy.run_path(str(path))
  out={k:v.decode() for k,v in m['build'](key,'B3',root=B,pin=PIN).items()}
  assert all(m['build']('OFF','B3',root=B,pin=PIN)[k].decode()==libs[k] for k in libs)
 else:
  code=path.read_text()
  # Replace the entire old library ID literal, never subexpressions or line numbers.
  for n in libs:code=code.replace(digest(OLD/n),digest(B/n))
  if key=='PH1':
   # Both of the two unmodified cockpit discard blocks precede final tonemapping.
   code=code.replace('_e1673 = at_night(', '_e1725 = at_night(').replace('_e1714 = color;', '_e1787 = color;')
  m={'__name__':'fleet','__file__':str(path)}
  exec(compile(code,str(path),'exec'),m)
  out={}
  for k,orig in libs.items():
   if k=='post.metal' or (k=='apple.metal' and key!='PH1'):out[k]=orig;continue
   fn=m['apply']
   text=fn(orig,variant) if key.startswith('PH') else fn(orig,keys=[variant]) if variant else fn(orig)
   assert text!=orig
   if name=='PH1:aircraft': assert text.count('discard_fragment();')==orig.count('discard_fragment();')+2
   out[k]=text
 outkey='Mix'+key+variant
 assert out.keys()==libs.keys()
 for n,src in out.items():
  for pat in [r'\[\[(?:texture|sampler|buffer)\(\d+\)\]\]',r'^(?:vertex|fragment|kernel)\s+\S+\s+\w+\(',r'tracer.intersect\(',r'opaque.intersect\(']:
   assert re.findall(pat,src,re.M)==re.findall(pat,libs[n],re.M),(n,pat)
 folded=out['daylight.metal'].replace('g.sun.w','0.24f').replace('g.climate.x','0.0f').replace('g.atmosphere.x','0.0f')
 assert folded==out['clear_dusk.metal']
 dst=D/'proof'/outkey
 if dst.exists():
  assert all((dst/n).read_text()==src for n,src in out.items())
 else:
  dst.mkdir()
  for n,src in out.items():(dst/n).write_text(src)
  (dst/'SHA256SUMS').write_text(sums(out))
  (dst/'source.json').write_text(json.dumps(dict(key=name,author=str(path),author_sha=digest(path),adapter=digest(Path(__file__)),pin=PIN,diagnostic=key.startswith('PH'),release=False),indent=2))
 print(outkey,flush=True)
if __name__=='__main__':
 failed=[]
 for key in sys.argv[1:]:
  keys=[key]
  if key in ('PH1','PH2','PH3'):keys=[key+':'+x for x in runpy.run_path(str(ROOT/'jobs'/key/'patch.py'))['KEYS']]
  for k in keys:
   try:make(k)
   except Exception:traceback.print_exc();failed.append(k)
 if failed:sys.exit(str(failed))
