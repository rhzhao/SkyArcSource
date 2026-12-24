import csv,os,hashlib,io
from collections import defaultdict
from pathlib import Path
from PIL import Image
b=Path(os.environ['B'])
sha=lambda z:hashlib.sha256(z).hexdigest()
assert sha((b/'index.csv').read_bytes())=='777534316f0c87a0fa8ad23f8af39ed1d29726fb116283312354b563f639b507'
frames=defaultdict(dict)
for r in csv.DictReader(open(b/'index.csv')):
 s,d,l=r['label'].split('/')
 assert l not in frames[s,d,r['file']]
 frames[s,d,r['file']][l]=r['sha256']
with open('verified.csv','w') as fout,open('equivalence.csv','w') as fg:
 v=csv.writer(fout);v.writerow(['label','file','sha256','rgba_sha256','width','height','alpha_min','alpha_max'])
 g=csv.writer(fg);g.writerow(['series','period','file','equal_RGBA'])
 for (s,d,n),labels in frames.items():
  groups=defaultdict(str)
  for l,h in labels.items():
   z=(b/s/d/l/n).read_bytes(); assert sha(z)==h
   im=Image.open(io.BytesIO(z)); assert im.mode=='RGBA' and im.size==(2853,2007)
   raw=im.tobytes(); rh=sha(raw); groups[rh]+=l
   v.writerow(['/'.join((s,d,l)),n,h,rh,*im.size,*im.getchannel('A').getextrema()])
  g.writerow([s,d,n,' '.join(groups.values())]); fg.flush();fout.flush()
