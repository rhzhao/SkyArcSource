"""Build the offline, machine-readable evidence subset. Never contacts a device or launches a benchmark."""
import csv,hashlib,io,os,json,sys,itertools,collections,subprocess
from pathlib import Path
import numpy as np
from PIL import Image
if not __debug__ or not sys.dont_write_bytecode:raise RuntimeError("require -B without -O")
D=Path(__file__).resolve().parents[2]
P=Path('/Volumes/SkyArcStorage/Deliveries/DuoGPU231')
E=P/'evidence';I=P/'originals'
assert D==Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07')
assert all(x.is_dir()and x.resolve()==x for x in (D,P,E,I))
seen={}
def h(b):return hashlib.sha256(b).hexdigest()
def read(p,sha=None):
 assert p.resolve()==p and p.is_file() and not p.is_symlink()
 b=p.read_bytes();d=h(b)
 assert sha is None or sha==d,p
 if p.is_relative_to(D):assert seen.setdefault(str(p.relative_to(D)),d)==d
 return b
def output(f,b):
 assert f.resolve()==f and P in f.parents
 if f.exists():assert read(f)==b,f
 else:
  with f.open('xb')as t:t.write(b)
def copy(p,f,sha=None):
 b=read(p,sha)
 if not f.exists():
  assert f.resolve()==f and P in f.parents
  subprocess.run(['/bin/cp','-c',str(p),str(f)],check=True)
 assert f.stat().st_ino!=p.stat().st_ino and read(f)==b
 return b
def rows(b):
 r=csv.reader(io.StringIO(b.decode()),strict=True)
 k=next(r);values=list(r)
 assert len(k)==len(set(k)) and all(len(q)==len(k)for q in values)
 return [dict(zip(k,v))for v in values]
def csvout(f,seq):
 st=io.StringIO();w=csv.DictWriter(st,fieldnames=list(seq[0]));w.writeheader();w.writerows(seq);output(f,st.getvalue().encode())
def convert(x):
 if x=='':return None
 try:
  i=int(x)
  if abs(i)>9007199254740991:return x
  return i
 except ValueError:
  try:return float(x)
  except ValueError:return x
def short(tab,fields,strings=('name','id','group','source','mode','window','challenge','serial_id','stage','channel','condition')):
 return [{k:v if k in strings else convert(v)for k,v in r.items() if k in fields.split()} for r in tab]
def filt(tab,**kw):return [x for x in tab if all(x[k]==v for k,v in kw.items())]
def fromfile(label,name,key):
 return rows(copy(D/label,E/name,key))
def install():
 sr=D/'analysis/screen11'
 manifest=json.loads(read(sr/'final-proof.json','9a00fb103ecd7bd911b4de3bb77e75c01ba6a8eee57bf9741969a5cb4c290cf3'))
 result={}
 for p,v in manifest['files'].items():
  raw=read(sr/p,v)
  if p.endswith('.csv'):
   result[p[:-4]]=rows(raw);output(E/p,raw)
  if p=='drift.json':
   q=json.loads(raw);assert q['ranked']==[]and q['can_claim_gain']is False;output(E/p,raw)
 rc=fromfile('analysis/screen11-reconcile.csv','reconcile.csv','627d91ea42fd2a3e2ae43f5226b2c64af0e58213280a9c2a956b49c5bf733ec6')
 assert len(rc)==788 and all(r['agree']=='True' for r in rc)
 led=result['ledger'];assert len(led)==11 and all(int(r['remaining'])==19-i for i,r in enumerate(led))
 assert led[-1]['status']=='ordinary'and led[-1]['args']==''and min(float(q['cooldown_s']) for q in led[1:])>=180
 tr=result['trials'];assert [int(r['name'][:2])for r in tr]==[2,3,4,5,6,7,9]
 assert all((q['build'],q['battery'],q['link'])==('231','2','wired')for q in tr)
 assert all(q['thermal']==('1' if q['mode']=='f'else'0')for q in tr)
 assert all((q['causal'],q['rank_eligible'])==('False','False')for q in result['screen'])
 assert len(result['cuts'])==28 and all({int(r['cut_ms'])for r in filt(result['cuts'],name=q['name'])}=={0,500,1000,2000} for q in tr)
 stage=fromfile('analysis/metal/swept4/stage.csv','stages.csv','12d60daef0f4e3ee334b0a166395effa957841a6342857f6e2333a3119a367e8')
 rt=fromfile('analysis/metal/swept4/device-rt.csv','counters.csv','00ad21195b4a807c49ac9aceefccc60ddc85d0a85f7712b7e946735ac5bf10b5')
 r={'ledger':short(led,'name start end cooldown_s mode status remaining args'),'trials':short(tr,'name mode build thermal battery link flight_rows first_t first_shown first_gpu first_cpu first_submit_to_show first_preroll_gpu first_preroll_cpu end_footprint')}
 r['cuts']=short(result['cuts'],'name cut_ms frames intervals elapsed_s fps p95_ms p99_ms longest_ms worst first_min_t uploads charged_bytes gpu_p50_ms')
 r['windows']=short(result['windows']+result['early'],'name window frames shows t0 t1 fps p95 p99 max_interval slow_sec med_gpu p95_gpu p50_cpu p50_encode p50_drawable uploads charged pending planar skips footprint_max peak_max metal_alloc face_tris face_draws')
 r['bins']=short([t for t in result['bins']if t['window']=='town'],'name lo hi n ms')
 r['stages']=short([t for t in stage if t['stage']in ('Survey and flight','Planar reflection')],'stage channel window frames observed observed_median_ms')
 r['rt']=short([t for t in rt if t['stage']=='Survey and flight'and t['condition'] in ('single','opposite')],'stage window condition frames used device_rt_pct_weighted phase_median_pct')
 for q in tr:
  for k in ('town','dome','east','route','preroll','begin0','begin1','first60'):assert len(filt(r['windows'],name=q['name'],window=k))==1
 return r
def blind():
 base=D/'maclab/blind'
 refs=rows(read(base/'index.csv','f1762b404f46173b26935e86a15b3db08a38ad4878d15dbce799c9f1ae97067d'))
 pairs=fromfile('analysis/blind1/paired.csv','blind.csv','64c14c7cd7bffddbae573da1a6edb4a76594550502651626180bed00f00785a0')
 groups=fromfile('analysis/blind1/by_kind.csv','blind-series.csv','5f09a943918659c20371855bf069478199cf1a0c6693d1d76d0441e11bbf8b6b')
 points=fromfile('analysis/blind1/signed.csv','signed.csv','960b546a14f2a9099b9a5389e1eaef4ae4773131e0778662007bdce95fd52ff2')
 assert [z['id']for z in refs]==[z['id']for z in pairs]==[f'{i:03d}'for i in range(1,271)]
 gallery=[];table=[];unique=set();unique_points=0;unique_bad=0
 lookup=collections.defaultdict(list)
 for q in points:lookup[q['id']].append(tuple(int(q[f])for f in ('x','y','dR','dG','dB','dA')))
 for q,r in zip(refs,pairs):
  i=q['id'];w,y=int(q['width']),int(q['height']);pics=[];digests=[]
  assert int(r['votes'])==3 and r['group']==q['group']and r['seq']==q['seq']
  for arm in ('L','R'):
   name=q[arm];ext='.png'if int(i)<=30 else '.bgra'
   assert name==i+'-'+arm+ext
   p=base/name
   if ext=='.png':
    b=copy(p,I/name,q[arm+'_sha'])
    with Image.open(io.BytesIO(b))as img:
     assert img.size==(w,y);img.load();rgba=img.convert('RGBA').tobytes()
    u=np.frombuffer(rgba,'u1').reshape(y,w,4);digest=h(rgba)
   else:
    b=read(p,q[arm+'_sha']);bgra=np.frombuffer(b,'u1').reshape(y,w,4)
    u=bgra[:,:,[2,1,0,3]];digest=hashlib.sha256(np.ascontiguousarray(u)).hexdigest()
   digests.append(digest);pics.append(u)
   table.append(dict(id=i,side=arm,path='originals/'+name if ext=='.png' else p.as_posix(),width=w,height=y,sha256=h(b),rgba_sha256=digest))
  canon=tuple(sorted(digests));dup=canon in unique
  sign=1 if r['challenge']=='R'else -1
  if digests[0]!=digests[1]:
   delta=(pics[1].astype('i2')-pics[0])*sign
   ys,xs=np.nonzero(np.any(delta,axis=2))
   coords=[(int(b),int(a),*map(int,delta[a,b]))for a,b in zip(ys,xs)]
   assert not delta[:,:,3].any()and int(np.abs(delta).max())==int(r['peak'])
  else:coords=[];assert int(r['peak'])==0
  assert len(coords)==int(r['pixels']) and coords==lookup[i]
  assert dup==bool(int(r['repeat_content'])),(i,dup)
  if not dup:unique_points+=len(coords);unique_bad+=int(len(coords)>0)
  unique.add(canon)
  if int(i)<=30:
   gallery.append(dict(id=i,source=r['source'],serial=int(r['serial']),test=r['challenge'],width=w,height=y,count=len(coords),peak=int(r['peak']),points=coords,duplicate=dup,shaL=q['L_sha'],shaR=q['R_sha']))
 assert len(gallery)==30 and len(lookup)==270 and len(points)==4212
 assert sum(1 for t in pairs if int(t['pixels']))==17
 assert (len(unique),unique_bad,unique_points)==(139,15,4201)
 csvout(E/'images.csv',table)
 return dict(blind=short(groups,'test pairs different pixels repeat_pixels'),gallery=gallery,unique=[len(unique),unique_bad,unique_points])
if __name__=='__main__':
 tables=install();print('7 trials, 11 starts, 28 cutoffs and 788 checks')
 tables.update(blind());print('540 files, 30 still pairs preserved. Unique:',tables['unique'])
 output(E/'core.json',json.dumps(tables,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode())
 output(E/'core-source.sha256',''.join(f'{v}  {k}\n'for k,v in sorted(seen.items())).encode())

