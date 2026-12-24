from inspect217 import *
import hashlib,struct
with open(J/'manifest.csv','w') as fp:
 w=csv.writer(fp)
 w.writerow(['group','id','path','width','height','sha256'])
 for g in 'sdSDlm':
  ds=paths(g)
  for p in sorted(ds[0].glob('*.png')):
   for d in ds:
    f=d/p.name
    body=f.read_bytes()
    assert struct.unpack('>II',body[16:24])==(2853,2007)
    w.writerow([g,p.stem,str(f),2853,2007,hashlib.sha256(body).hexdigest()])
  if g in 'sdl':
   for d in ds:
    for f in (d/'warmup').glob('*.png'): print(g,d.parent.name,f.name,f.read_bytes()==(d/f.name).read_bytes())
  else:
   for d in ds:
    if not (d/'route218.csv').exists():continue
    q=read(d,'route218')
    print(g,d.parent.name,'batches nonzero',sum(int(x['batches'])!=0 for x in q), 'arm at shot',[q[i-1] for i in [211]][0])
print('A cross-day pose')
for a,b in [('s','d'),('S','D'),('D','m')]:
 x,y=[read(paths(g)[1]) for g in (a,b)]
 print(a,b,[k for k in 't x y z bank yaw pitch speed mach weather'.split() if any(u[k]!=v[k] for u,v in zip(x,y))])
 if a.isupper():
  x,y=[read(paths(g)[1],'nora') for g in (a,b)]
  print(a,b,[k for k in 'cx cy cz agl shot aircraft'.split() if any(u[k]!=v[k] for u,v in zip(x,y))])
