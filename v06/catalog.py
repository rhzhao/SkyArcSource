import json,struct,zlib,csv,re
from pathlib import Path
a=Path('.build/graphics/assets')
g=json.load(open(a/'facades.json'))['groups']
raw=zlib.decompress((a/'facades-runtime.bin').read_bytes()[20:])
keys=[(k+'.'+str(i),b,c,d,e) for k,rows in g.items() if not k.startswith('house-') for i,b,c,d,e in rows]
p=0;bad=[]
for j,(name,b,c,d,e) in enumerate(keys):
 n,m,h,t,w=struct.unpack_from('<5I',raw,p);p+=20+16*n+4*m
 if (m//3,h,t,w)!=(c,e,b,d):bad.append((j,name,m//3,h,t,w,c,e,b,d))
print('mismatches',len(bad),bad[:3])
print('bounds',len(keys),p,len(raw))
assert not bad and p==len(raw)
import hashlib
rows=[]; labels={}; parts=[]; towers=[]
for r in list(csv.reader(open(a/'day-owners.csv')))[1:]:
 name=r[1]
 if name.startswith('kit@'): kind=1
 elif name.startswith('plot@'): kind=4 if r[-1]=='3' else 2
 elif name.startswith(('strand-','bay-')): kind=2
 elif name.startswith('tower-'):kind=3
 elif name.startswith('sand-shop.'):kind=4
 else: continue
 x,y,z,u,t,v=map(float,r[2:8]);cx,cz=map(float,name.split('@')[1].split('/')) if '@' in name else ((x+u)/2,(z+v)/2)
 id=len(rows)+1;labels[name]=id
 rows.append([id,name,kind,cx,cz,y,t,u-x,v-z])
 if '@' not in name:
  parts.extend((int(k),id) for k in r[-1].split())
 if kind==3:towers.append((id,x,z,u,v,t))
def link(x,y,z):
 candidates=[(abs(y-h)+.1*((x-(l+r)/2)**2+(z-(b+t)/2)**2)**.5,i) for i,l,b,r,t,h in towers if l-1<x<r+1 and b-1<z<t+1 and abs(y-h)<15]
 return min(candidates,default=(0,0))[1]
def write(name,lines):
 Path('.build/graphics/src/'+name).write_text(''.join(','.join(map(str,l))+'\n' for l in lines))
write('sites05.csv',rows)
write('parts05.csv',parts)
write('skins05.csv',[(labels.get(k[0],0),) for k in keys])
for file,count in [('obstruction',4),('civic_towers',7)]:
 write(file+'.csv',[(link(*v[:3]),) for v in struct.iter_unpack('<%df'%count,(a/(file+'.bin')).read_bytes())])
print('sites',len(rows),'parts',len(parts),'unique',len(dict(parts)))
