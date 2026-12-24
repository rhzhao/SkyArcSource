"""Deterministic sampling, no image manipulation. Lossless view of original BGRA8_sRGB bytes."""
import csv,json,sys,hashlib,random,collections
from pathlib import Path
from PIL import Image
from PIL.PngImagePlugin import PngInfo
M=Path(__file__).resolve().parents[1];A=M/'analysis';B=M/'quality'/'blind'
def sha(v):return hashlib.sha256(v).hexdigest()
def table(path):
 with path.open() as f:return list(csv.DictReader(f))
def csvout(p,rows):
 with p.open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
def choose(tbl,t,s=None):
 options=[x for x in tbl if x['tag']==t and x['layer']=='final']
 if s=='last':return options[-1]
 if s=='peak':return max(options,key=lambda q:(int(q['peak']),int(q['pixels'])))
 if s=='most':return max(options,key=lambda q:(int(q['pixels']),int(q['peak'])))
 if s is None:raise ValueError('serial required')
 return next(x for x in options if x['serial']==str(s))
def source(name,tag,pose):
 pix=table(A/(name+'-pixels.csv'))
 T=choose(pix,tag,pose)
 Ftag=pix[0]['tag']
 ref=[x for x in pix if x['tag']==Ftag and x['serial']==T['serial'] and x['layer']=='final']
 assert Ftag in ('F','XF') and len(ref)>=2
 if tag==Ftag:T=ref[-1]
 assert T['run']!=ref[0]['run']
 def get(x):
  r=M/'runs'/x['run']
  [f]=r.glob(x['serial']+'-*.bgra')
  assert f.stat().st_size==1536*1081*4 and sha(f.read_bytes())==x['img_sha']
  obs=next(q for q in table(r/'observed.csv') if q['serial']==x['serial'] and q['role']=='read')
  return {'path':str(f),'sha':x['img_sha'],'t':obs['t'],'libs':obs['library']}
 a=get(ref[0]);b=get(T);assert a['t']==b['t'] and a['libs']==b['libs']
 return dict(batch=name,tag=tag,pose=int(T['serial']),pixels=int(T['pixels']),peak=int(T['peak']),n32=int(T['n32']),base=a,trial=b)
def plan(path):
 items=[]
 def add(n,t,s):items.append(source(n,t,s))
 add('q1b','F',325)
 add('q1b','B1','most')
 add('q1b','B1','peak')
 add('q1b','Bm','most')
 add('q1b','AP',325)
 add('q1b','P1B','peak')
 add('q1x','X1',550)
 add('q1x','XN',325)
 for g,tag,s in [('a','a_R2C',325),('b','W1',300),('c','C2',550),('d','DB',565),('xi','XI',314),('x','X2',490)]:
  for k in ['0','1']:add('q2'+g+k,tag,s)
 add('q2x1','XF',565)
 add('q2b1','B1','peak')
 add('q2b1','Bm','most')
 add('q2a1','a_R2Eneg',300)
 add('q2x1','X1',575)
 add('q2a1','a_W1',425)
 for j in range(6):add('motionb0','B1',572+j)
 for j in range(6):add('motionx1','X2',322+j)
 rng=random.Random(91257233238734)
 assert len(items)==38
 for i,x in enumerate(items,1):
  x['no']=f'{i:02}';x['swap']=rng.randrange(2) if i<=27 or i==33 else items[i-2]['swap']
  x['group']='甲' if 27<=i<=32 else '乙' if 33<=i<=38 else ''
  x['trial_side']='L' if x['swap'] else 'R'
 assert not path.exists()
 path.write_text(json.dumps(items,ensure_ascii=False,indent=1)+'\n')
 print('locked',len(items),sha(path.read_bytes()))
def materialize(path):
 data=json.loads(path.read_text());B.mkdir(parents=True,exist_ok=True)
 key=[];files=[];seen=set()
 for i,d in enumerate(data,1):
  assert int(d['no'])==i
  item=dict(id=d['no'],series=d['group'],time_sec=round(float(d['base']['t']),4),period=('白天' if d['base']['libs']=='2' else '晴黄昏'))
  for side in ['L','R']:
   obj=d['trial'] if d['trial_side']==side else d['base']
   p=Path(obj['path']);raw=p.read_bytes()
   name=f"{d['no']}-{side}.png";dest=B/name
   assert name not in seen and sha(raw)==obj['sha']
   if not dest.exists():
    view=Image.frombytes('RGBA',(1536,1081),raw,'raw','BGRA')
    info=PngInfo();info.add(b'sRGB',b'\0');view.save(dest,pnginfo=info,compress_level=3)
   with Image.open(dest) as q:
    assert q.size==(1536,1081) and q.mode=='RGBA' and q.tobytes('raw','BGRA')==raw
    assert q.info.get('srgb')==0
   seen.add(name)
   item[side]=name;item[side+'_sha256']=sha(dest.read_bytes())
  files.append(item);key.append({**item,**{k:d[k] for k in ('batch','pose','tag','trial_side','pixels','peak','n32')},'F_path':d['base']['path'],'trial_path':d['trial']['path']})
 assert seen==set(p.name for p in B.glob('*.png'))
 csvout(B/'index.csv',files);csvout(A/'panel-key.csv',key)
 print(len(files),'pairs',len(seen),'PNG fully decoded and checked, BGRA unchanged')
if __name__=='__main__':
 path=A/'panel-plan.json'
 if sys.argv[1]=='plan':plan(path)
 elif sys.argv[1]=='write':materialize(path)
 else:raise ValueError()
