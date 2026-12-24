import csv,json,shutil,hashlib,numpy as np,plistlib,re,sys
from pathlib import Path
from PIL import Image
D=Path(__file__).resolve().parents[1]
O=Path('/Volumes/SkyArcStorage/Deliveries/Arc07-TreeShadows-234'); R=O/'records'
def load(p):return json.loads(p.read_text())
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(2**20),b''):h.update(b)
 return h.hexdigest()
def savecsv(p,rs):
 with p.open('w',newline='') as s:
  f=csv.DictWriter(s,fieldnames=list(rs[0]));f.writeheader();f.writerows(rs)
def getcsv(p):
 with p.open() as f:return list(csv.DictReader(f))
def outjson(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
data=load(D/'checks/report_data.json')
imgs={int(p['id']):p for p in data['photos']}
assert list(imgs)==[*range(1,17),*range(21,37),*range(41,57),*range(61,65)]
assert {p['name'] for p in imgs.values()}=={f.name for f in (O/'photos').glob('*.png')}
for k,p in imgs.items():
 f=O/'photos'/p['name']
 view='return' if k>=61 else ['nora','park','near','handover'][((k-1)%20)//4]
 assert f.name==f'{k:02d}-{view}.png' and sha(f)==p['sha256']==sha(D/'shots'/p['tag']/p['name'])
 with Image.open(f) as pic:assert pic.size==(1536,1081) and pic.mode=='RGBA';pic.load()
def get(k):
 with Image.open(O/'photos'/imgs[k]['name']) as im:return np.asarray(im,dtype=np.int16)[:,:,:3]
cmp=[]
def compare(a,b):
 new,old,phone=get(a+20),get(a+40),get(a)
 selected=(old-new).sum(2)>=24
 dif=np.abs(new-phone)
 n=int(selected.sum())
 assert n==data['changes'][a-1]['darker8']
 return dict(phone=f'{a:02}',mac_new=a+20,mac_old=a+40,mac_darker8=n,phone_equal=int(((dif.max(2)==0)&selected).sum()),phone_within_1=int(((dif.max(2)<=1)&selected).sum()),phone_darker8_vs_mac_old=int((((old-phone).sum(2)>=24)&selected).sum()),mae_all=round(float(dif.mean()),4))
for k in range(1,17):cmp.append(compare(k,imgs[k]))
savecsv(R/'crosscheck.csv',cmp)
spots=[(2,1191,452,'湖岸草地'),(4,1261,407,'远景草地'),(6,713,428,'橙树旁'),(6,810,512,'白广场'),(8,531,591,'左下树林'),(10,690,246,'近处冠影'),(12,741,327,'近处影尖'),(14,839,494,'广场短影'),(16,934,325,'草地长影'),(16,957,345,'道路长影'),(16,1003,385,'广场长影')]
spots.sort();samples=[]
for i,x,y,label in spots:
 def lum(k):
  a=get(k)[y-1:y+2,x-1:x+2];return round(float((a@np.array([.2126,.7152,.0722])).mean()),2)
 samples.append(dict(label=label,x=x,y=y,phone=f'{i:02}',phone_luma=lum(i),mac_new=i+20,mac_new_luma=lum(i+20),mac_old=i+40,mac_old_luma=lum(i+40)))
savecsv(R/'points.csv',samples)
print('Verified 52 photos, samples',[(p['label'],p['mac_old_luma'],p['mac_new_luma'],p['phone_luma']) for p in samples])
review=R/'review';review.mkdir(exist_ok=True)
for f in (D/'jobs/review').glob('*.md'):shutil.copyfile(f,review/f.name)
for name in ['approved.json','final2-main.patch','manifest-production.sha256','versions.log','manifest-source.sha256','final2.json']:
 shutil.copyfile(D/'checks'/name,R/name)
for name in ['extended-1.log','extended-1.json']:shutil.copyfile(D/'logs'/name,R/name)
assert '58 passed; 0 failed' in (R/'extended-1.log').read_text()
for m in ['motion.csv','motion.log','run.json']:shutil.copyfile(D/'motion-1'/m,R/m)
motion=getcsv(R/'motion.csv');assert len(motion)==422
for n,p in enumerate(motion):
 assert (int(p['period']),int(p['step']))==divmod(n,211)
 assert int(p['library'])==n//211+2 and int(p['distance_m'])==280+2*(n%211)
 assert int(p['forced_redraws'])>=1 and all(int(p[k])==0 for k in ['changed_rgb','peak_rgb','alpha_changes'])
assert sum(int(m['leaf_redraws'])==0 for m in motion)==356
for m in ['run.json','extended-1.json']:
 b=load(R/m);assert b['exit']==0 and b['overlap']==[]
for p in ['graphics/src/apple/scene.rs','graphics/src/apple/review.rs','graphics/src/apple/park_motion.rs']:
 assert (D/'sweep'/p).is_file()
assert sum(': OK' in row for row in (D/'checks/publish-verified.txt').read_text().splitlines())==729
installs=[];approval=load(R/'approved.json')
dev=load(D/'duo/target.json')['identity']
for num in [233,234]:
 install=load(D/'duo'/f'install-{num}')
 assert install['before']['identity']==dev==install['after']['identity'] and install['installedOnly'] and install['installer']==approval['installer'] and install['unsigned']==approval['bundle'][str(num)]['sha']
 assert install['after']['app']==dict(bundleIdentifier='org.skyarc.flightlab',bundleVersion=str(num),version='0.10.39')
 assert sha(Path(install['path'])/'SkyArcApple')==install['unsigned']
 assert sha(next((D/'duo').glob(f'install-{num}-*.log')))==install['log']
 installs.append({k:install[k] for k in ('signed','unsigned','installer','installedOnly')}|dict(old=install['before']['app'],new=install['after']['app'],readback=install['after']['at'],sameDevice=True,usb=install['after']['usb']))
runs=[]
assert len(list((D/'duo').glob('launch-*')))==4
for i in range(1,5):
 t=load(D/'duo'/f'launch-{i}');e=load(D/'duo'/f'export-{i}');c=load(D/'duo'/f'close-{i}');l=D/'duo'/f'console-{i}.log'
 assert e['label']==t['label'] and t['signed']==installs[0]['signed'] and sha(l)==c['sha'] and c['overlap']==[] and t['at']<e['observed']<c['at']
 lines=l.read_text();assert 'Tree233 complete '+e['label']+' Arc07' in lines and lines.index('Tree233 complete')<lines.index('App terminated due to signal 15')
 assert e['gpuSamples']==61 and len(e['files'])==7
 runs.append(dict(slot=i,build=233,started=t['at'],label=t['label'],exported=e['observed'],closed=c['at'],GPU=e['gpuSamples'],overlap=c['overlap'],exit=c['consoleExit'],reason='完成并导出后，由主机关闭驻留式对照程序（SIGTERM）',files=e['files']))
outjson(R/'device.json',dict(installs=installs,runs=runs,installedOnly234=True))
for row in data['timing']:
 tag=row['tag']
 if row['platform']!='Duo':
  x=load(D/'logs'/(tag+'.json'));assert x['exit']==0 and x['overlap']==[]
 a=getcsv(R/(tag+'-flight.csv'));assert len(a)==61
 for metric in ['gpu','wall']:
  vals=np.array([float(x[metric+'_ms']) for x in a])
  assert all(abs(row[metric+'_'+col]-v)<1e-5 for col,v in [('p50',np.median(vals)),('p95',np.percentile(vals,95)),('mean',np.mean(vals)),('max',np.max(vals))])
for item in data['paired']:
 a,b=get(int(item['dev'])),get(int(item['a1'])); dif=np.abs(a-b)
 assert item['changed']==int(np.any(dif,2).sum()) and item['ge32']==int((dif.max(2)>=32).sum())
print('12 timings recomputed, 16 pairs, 422 comparisons, 58 tests, four phone runs, two installs verified.')
data.update(cross=cmp,spots=samples)
outjson(D/'checks/final-data.json',data)
