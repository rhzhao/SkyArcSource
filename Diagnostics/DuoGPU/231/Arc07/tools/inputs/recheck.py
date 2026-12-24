"""Fixed-input audit only. 7 groups, no timed ranking. No output into original trees."""
import sys,csv,hashlib,io,itertools,json
from pathlib import Path
from decimal import Decimal
D=Path(__file__).resolve().parents[2]
if not __debug__ or not sys.dont_write_bytecode: raise RuntimeError('use python3 -B')
sys.path.insert(0,str(D/'tools/lab5'))
def sealed(path,key):
 p=D/path
 assert p.resolve(strict=True)==p and p.stat().st_nlink==1
 data=p.read_bytes()
 assert hashlib.sha256(data).hexdigest()==key
 return data
sealed('tools/lab5/history.py','db603f6009c8850fe256b171e0535766daf02be2951d21469e4b326fb48d404f')
from history import windows,logcheck,R
manifest=sealed('analysis/inputs01/inputs.sha256','18e463d1fa6b83b8dd51a68515a7fdc8e4d87631b9ec08f4553fa58cf998ef46')
pins={}
for line in manifest.decode().splitlines():
 h,name=line.split('  ',1)
 assert name not in pins and Path(name).as_posix()==name and not Path(name).is_absolute() and '..' not in Path(name).parts
 pins[name]=h
assert len(pins)==5268
for k,h in pins.items():sealed(k,h)
def load(n,h):return R.rows(sealed('analysis/inputs01/'+n+'.csv',h))
frames=load('frames','eb6c59a4f716270f6adc6150bf1080690122a50508812da63d5a7122095a8c8a')
fields=load('fields','d5090b238e241b112f180e497f847d86a3bff9c9fd1715cddeb2709b5d8060f8')
pairs=load('pairs','bb7901c378331fe9c1210993cc51775612991469ffe2fe35a7be87baa1c59d1d')
points=load('points','3dedd1502dfff9babd1bf69ac8d2e1c289c4d0130d54c3a88d05d67586e640c6')
summary=load('summary','ed369fadd979d55a85b903cc072924c914af2bfd51995429846a87c4676f0e63')
assert [len(x)for x in (frames,fields,pairs,points,summary)]==[711,5211,1077,310,6]
negative=[]
def reject(label,fn):
 try:fn()
 except AssertionError:negative.append(label);return
 raise RuntimeError(label)
runs=[];prior=Decimal(0)
for n in ['stage1-a','stage1-b','stage1-c','i01','i02','i03','i04']:
 def get(p):return sealed(p,pins[p])
 host=get(f'maclab/{n}/platform.txt');log=get(f'logs/{n}.log');logcheck(host,log)
 observed=R.rows(get(f'maclab/{n}/observed.csv'));finish=windows(observed,prior)
 f=[z for z in frames if z['run']==n]
 assert [[t[k]for k in ('serial','rep','uploads','charged')]for t in observed]==[[t[k]for k in ('serial','rep','uploads','bytes')]for t in f]
 reject(n+'-arc',lambda:logcheck(host,log.replace(b'Arc07',b'Arc49')))
 reject(n+'-repeat',lambda:windows(observed,finish))
 reject(n+'-swap',lambda:windows(observed[::-1],prior))
 for i in (0,len(f)//2,len(f)-1):
  for k,v in [('gpu_start','Infinity'),('gpu_ms','0.000001'),('gpu_end',observed[i]['gpu_start']),('cpu_ms','-1')]:
   wrong=[dict(x)for x in observed];wrong[i][k]=v
   reject(n+f'-{i}-{k}',lambda:windows(wrong,prior))
 runs.append(dict(run=n,frames=len(f),start=observed[0]['gpu_start'],end=str(finish),obs=pins[f'maclab/{n}/observed.csv']))
 prior=finish
index={}
for z in fields:
 key=z['run']+'_'+z['rep'],z['serial']
 r=index.setdefault(key,{})
 assert z['tag']not in r and pins[z['path']]==z['sha256']
 r[z['tag']]=z['sha256']
assert len(index)==711
traces={(r['run']+'_'+r['rep'],r['serial']):r for r in frames}
agg={};live=[]
for a in pairs:
 s=a['serial'];left=(a['left'],s);right=(a['right'],s)
 l,r=index[left],index[right]
 key=(a['kind'],*left,right[0])
 assert key not in agg
 agg[key]=1
 common=l.keys()&r.keys()
 inputs=common-{'main','planar','post','mainZ','planarZ'}
 assert len(inputs)==int(a['readable_inputs']) and len(inputs)in (0,8)
 assert not a['different_inputs']and all(l[k]==r[k]for k in inputs)
 for k in ('main','planar','post','mainZ','planarZ'):
  if k in common:
   assert (l[k]!=r[k])==(int(a[k])!=0)
   if int(a[k]):
    p=[z for z in points if z['left']==left[0] and z['right']==right[0] and z['serial']==s and z['tag']==k]
    assert len(p)==int(a[k])
  else:assert a[k]==''
 if a['kind']=='same-scene' and all(traces[x]['rep']!='0' for x in (left,right)):
  assert all(traces[x][k]=='0' for x in (left,right)for k in ('uploads','bytes','leaf_rerender'))
  live.append(a)
assert len(live)==72 and {a['serial']for a in live if int(a['main'])}=={'322','558'}
assert sum(int(q['main'])for q in live if q['left']=='i02_2'and q['right']=='i02_3')==7
assert sum(int(q['post'])for q in live if q['left']=='i02_2'and q['right']=='i02_3')==22
assert not any(int(a[k]or 0)for a in live for k in ('planar','mainZ','planarZ'))
assert len(negative)==105
out=D/'analysis/inputs-audit1';assert out.resolve()==out
out.mkdir()
for name,data in [('windows',runs),('no-upload-no-leaf-refresh',live),('negative',[dict(case=s,verdict='refused')for s in negative])]:
 R.store(out/(name+'.csv'),data)
print('Verified',len(pins),'files',len(index),'frames',len(pairs),'pairs',len(live),'no-upload pairs',len(negative),'controls')
