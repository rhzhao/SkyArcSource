from pathlib import Path
import json,sys,runpy
from cpu232 import both
out=Path('samples/pilot')
v=runpy.run_path(str(out/'duo-nora.py'))
old=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/frames/b221/images')
t=json.load((out/'traffic-summary.json').open()); rows=[json.loads(x) for x in (out/'camera_cpu.jsonl').read_text().splitlines()]
errors=[0]*192
counts=[0]*192
mismatch=[]
paths=sorted(old.glob('ep*/0*-GP-*/data/**/*.gp219.json'))
for path in paths:
 a=json.load(path.open()); b=a['inputs']; g=b['globals']; k=a['serial']-61
 p=1 if '01-GP' in str(path) else 0
 main=both(rows[k+60],p)[0]
 if t['stats'][str(k)]!=b['traffic']: mismatch.append([k,t['stats'][str(k)],b['traffic']])
 for j,(x,y) in enumerate(zip(v['floats232'](main,192),v['floats232'](g,192))):
  errors[j]=max(errors[j],abs(x-y))
  counts[j]+=int(x!=y)
print('paths',len(paths),'mismatch traffic',len(mismatch),mismatch[:4])
print('errors',[(j,round(errors[j],8),counts[j]) for j in list(range(32,92))+list(range(112,120))+list(range(144,148))+list(range(168,184))+list(range(188,192)) if counts[j]])
print(a.keys(),b['sources']['bindings']['draws'][0].keys(),b['sources']['bindings']['draws'][1].keys())
