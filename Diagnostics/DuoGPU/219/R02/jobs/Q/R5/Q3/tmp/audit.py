import csv,hashlib,collections,os
from pathlib import Path
from PIL import Image
B=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/images/blind/05')
index=B/'index.csv'
rows=list(csv.DictReader(index.open()))
groups=collections.defaultdict(list)
files={}
for r in rows:
 l,f,h=r.values()
 assert (l,f) not in files and '..' not in (l+f) and not l.startswith('/') and not f.startswith('/')
 files[l,f]=B/l/f
 groups[l].append(f)
if __name__=='__main__':
 print(hashlib.sha256(index.read_bytes()).hexdigest(),len(files))
 for l,F in groups.items(): print(l,len(F),' '.join(F))
 counts=collections.Counter()
 for r in rows:
  l,f,h=r.values()
  p=files[l,f]
  assert hashlib.sha256(p.read_bytes()).hexdigest()==h,(l,f)
  with Image.open(p) as i: counts[i.size,i.mode,tuple(i.info.keys())]+=1
 print(counts)
 for f in dict.fromkeys(r['file'] for r in rows):
  g=collections.defaultdict(list)
  for r in rows:
   if r['file']==f:g[r['sha256']].append(r['label'])
  print(f,' '.join('/'.join(''.join(x[0] for x in l.split('/')) for l in G) for G in g.values()))
