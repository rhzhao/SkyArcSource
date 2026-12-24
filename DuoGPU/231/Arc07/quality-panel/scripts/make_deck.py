# Fixed allocation before reading or writing any picture. Keep IDs and deck order stable.
from pathlib import Path
import os,csv,json,hashlib,random,shutil,subprocess,itertools,collections
from PIL import Image
import numpy as np
Q=Path(os.environ['Q']); P=Path(os.environ['P']); out=Path(os.environ['OUT']); D=Q.parent
def sha(f): return hashlib.sha256(Path(f).read_bytes()).hexdigest()
def rows(f):
 with open(f,encoding='utf-8-sig') as fd:return list(csv.DictReader(fd))
def save(f,data):
 with open(f,'w',encoding='utf-8-sig',newline='') as fh:
  w=csv.DictWriter(fh,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
def js(f,x):f.write_text(json.dumps(x,ensure_ascii=False,indent=1))
# 18 distinct comparisons, 2 nulls, 2 repeated renders, 2 swapped repeats. Balance within each group.
bundles=[
 [11,27,305,16,292,334,309,'a'],
 [3,13,296,272,279,1,'b',12],
 [26,293,-334,8,344,306,318,-27]
]
controls={16:'same',12:'same',309:'noise',272:'noise'}
rng=random.Random(10037)
ids=[];choices={}
for block in bundles:
 sides=list('XXXYYY');rng.shuffle(sides)
 for src in block:
  num=f'{1+len(ids):02d}'
  if type(src)==int and src<0:
   src= -src;prev=choices[src]
   k='repeat';pick='Y' if prev[1]=='X' else 'X';origin=prev[0]
  else:
   k=controls.get(src,'case');origin=''
   pick=sides.pop() if k=='case' else rng.choice('XY')
   assert src not in choices;choices[src]=(num,pick)
  ids.append(dict(id=num,src=src,kind=k,origin=origin,selected=pick,X=f'{num}-X.png',Y=f'{num}-Y.png'))
 assert not sides
alloc=Q/'private/allocation.json'
if alloc.exists():assert ids==json.loads(alloc.read_text())
else:js(alloc,ids)
index=json.load(open(D/'web-review/qa/enriched.json'))
photos={(int(t['id']),t['side']):t for t in rows(P/'evidence/all-photos.csv')}
past=P.parent/'DuoGPU219/quality'; old=rows(past/'still_comparisons.csv'); known={r['sha256'] for r in rows(past/'blind.csv')}
desk={'211':'港铁','325':'绿穹顶','490':'湖心','565':'东岸越顶','610':'高楼越顶','534':'湖心至东岸','550':'湖心至东岸','575':'东岸至高楼'}
def one(arr):
 assert len(arr)==1,arr[:2];return arr[0]
def lineage(path,num):
 d=path.parent; meta={}
 if path.suffix=='.bgra':
  name=path.stem.split('-')
  assert 'Arc07' in (d/'platform.txt').read_text().splitlines()
  hit=one([r for r in rows(d/'observed.csv') if int(r['serial'])==int(name[0]) and int(r['rep'])==int(name[1]) and r['role']=='read'])
  meta['camera']=round(float(hit['py'])+float(hit['eye_y']),3)
  meta['pose']=tuple(hit[k] for k in ('serial','t','eye_x','eye_y','eye_z','px','py','pz'))
  meta['model']=str(d/'platform.txt')
  return meta
 assert 'aircraft=Arc07' in (d.parent/'launch.log').read_text()
 meta['model']=str(d.parent/'launch.log')
 shot=path.stem[-2:]
 if path.stem.startswith('Nora'):
  hit=one([r for r in rows(d/'nora.csv') if r['shot']=='1' and r['id']==shot])
  assert hit['aircraft']=='Arc07'
  meta['camera']=float(hit['cy']);meta['pose']=tuple(hit[k] for k in ('serial','t','cx','cy','cz'))
 else:
  meta['camera']=None
  hit=one([r for r in rows(d/'flight.csv') if r['id']==shot])
  meta['pose']=tuple(hit[k] for k in ('id','t','x','y','z','pitch','bank','yaw'))
  meta['flight_y']=float(hit['y'])
 assert all(row['quality']=='1' for row in rows(d/'flight.csv'))
 return meta
def old_source(key):
 n,period={'a':('01','0'),'b':('03','1')}[key]
 c=one([x for x in old if x['table']=='wall219' and x['period']==period and x['image']=='Nora-'+n+'.png' and x['arm']=='F'])
 a=one([x for x in old if x['table']=='wall219' and x['period']==period and x['image']==c['image'] and x['run']==c['reference']])
 assert a['sha256']==c['base_sha'] and a['sha256'] in known and c['sha256'] in known
 return dict(source='219 F 初稿',test='R',period='白天' if period=='0' else '黄昏',platform='iPhone',left='同包 A',right='219 F 初稿',serial={'01':'211','03':'490'}[n],place={'01':'港铁','03':'湖心'}[n],width=2853,height=2007,count=int(c['changed']),peak=int(c['peak']),shaL=a['sha256'],shaR=c['sha256'],rawL=a['path'],rawR=c['path'],id='219 F · Nora '+n)
groups={11:['P1B'],1:['P1B'],'a':['F219'],'b':['F219'],334:['X2'],344:['X2'],13:['FT','FH','FB','GS'],8:['FT','FH','FB','GS'],27:['FT','FH','GS'],279:['FB'],305:['GS'],306:['GS'],3:['TILE'],26:['TILE'],318:['D3'],292:['V'],293:['V'],296:['V']}
# Verify complete two-sided byte matches for every cross-family alias.
def pair(g):
 k=g['test'];return g['sha'+('R' if k=='L' else 'L')],g['sha'+k]
aliases={}
for src,other in {13:[277,282,299],8:[278,283,300],27:[284,301],305:[],306:[]}.items():
 g=index[src-1];v=pair(g)
 for key in other:assert pair(index[key-1])==v,key
 aliases[src]=[index[key-1]['id'] for key in other]
 hist=[r for r in old if r['table'] in ('glass219','splitGlass','splitG') and (r['base_sha'],r['sha256'])==v]
 assert len(hist)==3,src
 for z in hist:
  assert sha(z['path'])==v[1]
  ref=one([x for x in old if x['table']==z['table'] and x['run']==z['reference'] and x['image']==z['image']])
  assert sha(ref['path'])==v[0]
  assert 'aircraft=Arc07' in (Path(z['path']).parent.parent/'launch.log').read_text()
manifest=[]; deck=[]; pairs={};linked=[]
for item in ids:
 src=item['src']; num=item['id']; kind=item['kind']
 g=old_source(src) if isinstance(src,str) else index[src-1]
 sides={'X':g['test'],'Y':'R' if g['test']=='L' else 'L'}
 if item['selected']=='Y':sides['X'],sides['Y']=sides['Y'],sides['X']
 paths=[];frames=[];scene=[];finger=[];labels=[]
 for side,lr in sides.items():
  if isinstance(src,str):
   f=raw=Path(g['raw'+lr]);rawsha=g['sha'+lr]
  else:
   r=photos[src,lr];f=P/r['png'];raw=Path(r['original']);rawsha=r['original_sha256']
   assert r['png_sha256']==g['sha'+lr]
  h=sha(f);assert h==g['sha'+lr] and sha(raw)==rawsha
  meta=lineage(raw,num);scene.append(meta)
  target=out/'photos'/item[side]
  if not target.exists():
   subprocess.run(['cp','-c',str(f),str(target)],check=True)
  assert sha(target)==h
  with Image.open(target) as im:
   assert im.size==(g['width'],g['height']) and im.format=='PNG'
   a=np.array(im.convert('RGBA'))
   assert a[:,:,3].min()==255
   fh=hashlib.sha256(a.tobytes()).hexdigest()
   if not isinstance(src,str):assert fh==r['rgba_sha256']
   frames.append(a)
  lab=g['left' if lr=='L' else 'right'];labels.append(lab)
  manifest.append(dict(id=num,side=side,file='photos/'+item[side],sha256=h,rgba=fh,width=g['width'],height=g['height'],archive=g['id'],LR=lr,source=str(f),raw=str(raw),raw_sha256=rawsha,model_evidence=meta['model'],arm=lab))
  paths.append('photos/'+item[side]);finger.append(fh)
 assert scene[0]['pose']==scene[1]['pose'],(src,scene)
 key=tuple(sorted(finger))
 if kind=='repeat':
  assert pairs[key]==item['origin'] and [r['rgba'] for r in manifest if r['id']==pairs[key]]==finger[::-1]
 else:
  assert key not in pairs,(num,pairs.get(key));pairs[key]=num
 delta=np.max(np.abs(frames[0].astype(np.int16)-frames[1].astype(np.int16)),axis=2)
 n=int(np.count_nonzero(delta)); peak=int(delta.max())
 assert (n,peak)==(g['count'],g['peak']),(src,n,peak)
 assert (kind=='same')==(n==0)
 y,x=np.unravel_index(np.argmax(delta),delta.shape)
 if n and isinstance(src,int):
  xp,yp=g['points'][g['peakIndex']][:2]
  assert delta[yp,xp]==peak
  x,y=xp,yp
 px=[int(x),int(y)] if n else None
 arch=g['id']+(' · 同对 '+', '.join(aliases[src]) if aliases.get(src) else '')
 z=scene[0]
 assert str(g['serial'])==str(z['pose'][0]) or g['source']=='221 V', (src,z)
 name=g['place'] if g['place'] and not g['place'].startswith('Nora') else desk[str(g['serial'])]
 deck.append(dict(id=num,kind=kind,origin=item['origin'],target=item['selected'] if kind in ('case','repeat') else None,src=arch,device=g['platform'],period=g['period'],where=name,camera=z['camera'],alt=z.get('flight_y'),mode=('定点' if g['source']=='221 V' else 'Nora'),labels=labels,groups=groups.get(src,[]),n=n,peak=peak,xy=px,w=g['width'],h=g['height'],raw=paths,sha=[r['sha256'] for r in manifest[-2:]],tags=aliases.get(src,[])))
 print(num,kind,src,name,n,peak,z['camera'],flush=True)
assert len(deck)==24 and len(pairs)==22
save(Q/'private/manifest.csv',manifest)
js(Q/'private/deck.json',deck)
print(collections.Counter((x['kind'],x['device']) for x in deck))
print('bytes',sum((out/r['file']).stat().st_size for r in manifest))

