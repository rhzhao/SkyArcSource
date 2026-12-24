from pathlib import Path
import os, sys, csv, runpy
from hashlib import sha256
from verify import rows,diff,pixels
d=Path(os.environ['D'])
t=d.parents[1]/'Deliveries/0.10.23'
s,= (d/'sequence200').glob('photos-200-*/data')
h=runpy.run_path('platform/Apple/duo-flight.py')
assert h['validate'](s,'photos',h['expected']('photos'))==56
a=rows(d/'phone-pairs.csv')
table={r['id']:r for r in a if r['build']=='200' and r['weather']=='0' and r['rep']=='1'}
out=[]
links=['# Build 200 · 01–56 连续切换时段','', 'iPhone Duo 均衡、晴朗、硬件光追。保留 01–56 原号。画面取自 MetalFX 放大之后、叠加界面之前。','', '| 编号 | 时段 | 航段 | 图像 |', '|---|---|---|---|']
for r in rows(s/'flight.csv'):
 n=r['id']; im=s/(n+'.png')
 b=table.get(n)
 p=('白天','黄昏','暮光','夜间')[int(r['period'])]
 links.append(f"| {n} | {p} | {r['scene']} | [{n} 原图]({im.as_uri()}) |")
 if b is not None:
  ref=d/'phone200'/b['run']/'data'
  q,=rows(ref/'flight.csv')
  for k in 'id period t x y z speed mach bank pitch yaw quality rt fx w h out_w out_h weather'.split():assert r[k]==q[k],(n,k)
  score=diff(pixels(im),pixels(ref/(n+'.png')))
 elif n=='01':score=diff(pixels(im),pixels(s/'warmup/01.png'))
 else:score=['']*5
 out.append([n,p,r['scene'],sha256(im.read_bytes()).hexdigest(),b['run'] if b else ('warmup' if n=='01' else ''),*score])
(t/'Sequence.md').write_text('\n'.join(links)+'\n')
with (t/'Data/sequence.csv').open('w') as f:
 w=csv.writer(f);w.writerow('id period scene sha256 reference changed gt8 peak x y'.split());w.writerows(out)
for r in out:
 if r[4]:print(r[0],*r[5:])
