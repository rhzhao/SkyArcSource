from pathlib import Path
import csv,hashlib,struct
I=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/images/blind/03')
J=Path(__file__).parent
assert hashlib.sha256((I/'index.csv').read_bytes()).hexdigest()=='850ef04203fe3cfb13e02e0732170969b6610e416bf445ce70bfe272a0a5bd0c'
rows=list(csv.DictReader((I/'index.csv').open()))
pairs={}
for r in rows:
 scene,t,a=r['label'].split('/')
 f=int(r['file'][6:10])
 pairs.setdefault((scene,t),{}).setdefault(f,{})[a]=I/r['label']/r['file']
if __name__=='__main__':
 assert len(rows)==480 and len(pairs)==8
 assert all(len(g)==30 and list(g)==list(range(min(g),min(g)+30)) and all(set(z)=={'K','L'} for z in g.values()) for g in pairs.values())
 H={}
 for r in rows:
  p=I/r['label']/r['file']
  b=p.read_bytes()
  assert struct.unpack('>IIBB',b[16:26])==(2853,2007,8,6)
  H[p]=hashlib.sha256(b).hexdigest()
  assert H[p]==r['sha256'],p
 for g,v in pairs.items():
  print(g,sum(H[z['K']]==H[z['L']] for z in v.values()),*[len(set(H[z[a]] for z in v.values())) for a in 'KL'])
 print('verified',len(H))
