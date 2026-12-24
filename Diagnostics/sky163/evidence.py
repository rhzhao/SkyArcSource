from pathlib import Path
import csv, json, shutil, hashlib, re
import numpy as np
from PIL import Image
D=Path('/tmp/sky163')
out=Path('reports/apple163')
checks=out/'checks'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def img(p):
 with Image.open(p) as v:
  a=np.asarray(v.convert('RGB'),dtype='float32')
  assert a.shape==(640,1024,3) and a.max()-a.min()>26,p
  return a
for folder in ['159','162','163','mobile','app','eco','raster']:
 (out/'frames'/folder).mkdir(exist_ok=True)
source={int(p.stem):p for p in (D/'dev').glob('*/*.png')}
main=list(range(1,41))
extras=list(range(45,49))
assert sorted(source)==main+extras
names=['港湾与远岛','湖滨游乐园','东岸湖面','机场与机库','河口沙滩','外湾山脊','湖西体育公园','老城与街树']
periods=['白天','黄昏','落日','夜间']
ui=['Mac 主菜单','Duo 模拟器主菜单','Mac 黄昏地图','Duo 模拟器黄昏地图']
logs={'master':True,'phone':True,'fallback':False,'eco':False}
slots=[3,9,15,19,20,25,33,35,39,45,46,47,48]
for run,rt in logs.items():
 log=(D/('log-'+run)).read_text()
 ids=main+extras if rt else slots
 expect=[f'view {i:02} • RT={str(rt).lower()} period={(i-1)//8 if i<=32 else (i-33)//2 if i<=40 else (1 if i%2 else 2)} ' for i in ids]
 assert [s[:s.index('GPU+blit')] for s in log.splitlines() if s.startswith('view ')]==expect
 assert 'test result: ok.' in log and 'status=Error' not in log
for n in ['mac2.log','simlog/duo2.log']:
 raw=(D/n).read_text()
 assert [int(x) for x in re.findall('Apple tour (\\d+)',raw)]==list(range(29))
 assert 'Apple tour complete' in raw and 'status=Error' not in raw
 assert ('rt=true' in raw)==('mac2' in n)
assert (D/'verify').read_text().count(': OK')==449
for n in ['applegpu','appletest','devtest','mac2.log','simlog/duo2.log','macmap2.log','simlog/duomap2.log','idle.txt','log-master','log-phone','log-fallback','log-eco','log-pass1','log-pass2','log-pass3','log-final','log0','verify']:
 log=(D/n).read_text()
 lines=[s for s in log.splitlines() if n.endswith(('.log','.txt')) or n=='verify' or s.startswith(('test ','A1 RT','SkyArc','Apple frame','view ','Metal ','Terrain worker')) or 'tiles,' in s or 'Metal API Validation Enabled' in s]
 (checks/Path(n).name).write_text('\n'.join(lines)+'\n')
coords=(out/'poses.txt').read_text().splitlines()
more=(out/'extra.txt').read_text().splitlines()
cases=[]
rounds=['base','pass1','pass2','pass3','final','master','phone']
rows=[]
for i in range(1,49):
 nr=f'{i:02}'; file=nr+'.png'
 if i<=32: label=names[(i-1)%8];period=periods[(i-1)//8];pos=coords[(i-1)%8].split()[1:]
 elif i<=40: label='掠海外视角' if i%2 else '驾驶舱';period=periods[(i-33)//2];pos=[]
 elif i<=44: label=ui[i-41];period='白天' if i<=42 else '黄昏';pos=[]
 else: label='高山湖' if i<=46 else '东岸塔楼';period=periods[1 if i%2 else 2];pos=more[i-45].split()[1:]
 group={'n':nr,'name':label,'time':period,'pos':pos,'src':{}}
 def copy(p,key):
  dest=out/'frames'/key/p.name
  assert dest.name[:2]==nr
  shutil.copyfile(p,dest)
  assert sha(p)==sha(dest)
  group['src'][key]=str(dest.relative_to(out))
 if 41<=i<=44:
  p,=D.glob(nr+'-*.png')
  copy(p,'app')
 else:
  copy(source[i],'159')
  if i<=32:copy(D/'base'/file,'162')
  copy(D/'master'/file,'163')
  copy(D/'phone'/file,'mobile')
  if i in slots:
   copy(D/'eco'/file,'eco')
   copy(D/'fallback'/file,'raster')
  ref=img(source[i])
  vals=[]
  for folder in rounds:
   path=D/folder/file
   if not path.exists(): vals.append('');continue
   delta=np.abs(ref-img(path))
   vals.append(f'{delta.mean():.5f}')
   if folder=='master':pct=round((delta>25).mean()*100,4)
  group['mae']=float(vals[-2])
  rows.append([nr,label,period,*vals,pct])
 cases.append(group)
with open(out/'metrics.csv','w') as f:
 c=csv.writer(f,lineterminator='\n')
 c.writerow(['id','view','period','A0_162','pass1','pass2','pass3','pass4','A1_163','A1_mobile_on_mac','A1_abs_delta_over25_percent'])
 c.writerows(rows)
(out/'views.js').write_text('const views='+json.dumps(cases,ensure_ascii=False,indent=1)+';\n')
for first,last in [(1,32),(1,8),(9,16),(17,24),(25,32),(33,40),(45,48),(1,48)]:
 sample=[r for r in rows if first<=int(r[0])<=last]
 print(first,last,' '.join(f'{np.mean([float(r[i]) for r in sample]):.3f}' if all(r[i] for r in sample) else 'n/a' for i in range(3,11)))
print('max',max((row[-3],row[0]) for row in rows))
stats=[]
with open(checks/'samples.csv','w') as f:
 wr=csv.writer(f,lineterminator='\n');wr.writerow(['build','view','repeat','wall_ms','metal_gpu_ms'])
 for b in [159,162,163]:
  samples=list(csv.reader(open(D/f'time-{b}.csv')))
  assert [(int(s[0]),int(s[1])) for s in samples]==[(k,v) for k in [3,15,20,25] for v in range(1,121)]
  for s in samples:wr.writerow([b]+s+([] if len(s)==4 else ['']))
  for j in [3,15,20,25]:
   for phase,select in [('first',slice(0,60)),('steady',slice(60,120))]:
    times=[float(v[2]) for v in samples if int(v[0])==j][select]
    params=np.percentile(times,[50,95,99,100])
    stats.append([str(b),f'{j:02}',phase,*[f'{v:.2f}' for v in params],sum(t>1000/60 for t in times),sum(t>1000/30 for t in times)])
with open(out/'timings.csv','w') as f:
 c=csv.writer(f,lineterminator='\n');c.writerow(['build','id','phase','p50_ms','p95_ms','p99_ms','max_ms','over_16_67ms','over_33_33ms']);c.writerows(stats)
print('images',sum(len(c['src']) for c in cases))
