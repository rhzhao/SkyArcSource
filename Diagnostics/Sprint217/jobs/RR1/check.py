from pathlib import Path
import csv,hashlib,runpy,json,collections
D=Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
K=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030')
h=lambda s:hashlib.sha256(s).hexdigest()
for file in sorted((D/'baseline').glob('*.metal')):
 p=file.name
 assert (D/'proof/AA'/p).read_bytes()==file.read_bytes()
 b=(D/'proof/M03stable'/p).read_bytes()
 print(p,'A',h(file.read_bytes()),'B',h(b))
 if p in ('apple.metal','post.metal'):continue
 for module in ['RA','RB']:
  apply=runpy.run_path(str(K/module/'patch.py'))['apply']
  c=apply(b.decode()).encode()
  print(module,h(c))
  if p=='hardware.metal':
   print('matching jobs', [j.parent.name for j in (D/'run').glob('*/inputs.json') if h(c) in j.read_text()])
for dr in sorted((D/'run').glob('Checked-*-2-*')):
 if not (dr/'ok').exists():continue
 rows=list(csv.DictReader((dr/'raw.csv').open()))
 print(dr.name,len(rows),collections.Counter(r['lib'] for r in rows),sorted(set(r['id'] for r in rows)))
 for i in ['27','20','21','28']:
  ms=sorted({int(r['ms']) for r in rows if r['id']==i})
  if ms: print(i,len(ms),min(ms),max(ms))
for dr in sorted((D/'nora').glob('*/run.json')):
 print(dr.parent.name,json.loads(dr.read_text())['route'],collections.Counter(r['lib'] for r in csv.DictReader((dr.parent/'raw.csv').open())))
import statistics
med=statistics.median
for variant in ['clean','repeat3']:
 for name in ['AA','BBXvsXBB','Checked']:
  path=D/'run'/f'{name}-time-2-{variant}'
  assert (path/'ok').is_file()
  rows=list(csv.DictReader((path/'raw.csv').open()))
  for i in ['27','20','21','28']:
   blocks=[]
   for rep in range(4):
    rr=[r for r in rows if r['id']==i and int(r['rep'])==rep]
    assert len(rr)==32
    s=[med([float(r['gpu_ms']) for r in rr if int(r['slot'])==k]) for k in range(4)]
    heat=set(r['heat'] for r in rr)
    if len(heat)!=1 or any(max(s[x],s[y])/min(s[x],s[y])>=1.1 for x,y in [(0,3),(1,2)]):continue
    blocks.append((rep,next(iter(heat)),round((s[0]+s[3]-s[1]-s[2])*.5*(-1)**rep,4)))
   print(variant,name,i,blocks)
