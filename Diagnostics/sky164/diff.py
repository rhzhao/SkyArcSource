from PIL import Image
import numpy as np,hashlib,sys,csv
from pathlib import Path
base=Path(sys.argv[2] if len(sys.argv)>2 else 'reports/apple163/frames/163')
run=Path('/tmp/sky164')/sys.argv[1]
def same(a,b):return np.abs(np.asarray(Image.open(a).convert('RGBA'),dtype='int16')-np.asarray(Image.open(b).convert('RGBA'),dtype='int16'))
def sha(a):return hashlib.sha256(a.read_bytes()).hexdigest()
rows=[]
for p in sorted(run.glob('*.png')):
 q=base/p.name
 h,j=sha(p),sha(q)
 x=same(p,q) if h!=j else np.zeros((1,1,4))
 rows.append([p.stem,j,h,int(x.max()),np.count_nonzero(x.any(axis=-1)),float(x.mean()),np.count_nonzero(x>1)])
print(sys.argv[1],len(rows),'identical raw',sum(row[1]==row[2] for row in rows),'same pixels',sum(row[3]==0 for row in rows),'changed pixels',sum(row[4] for row in rows),'worst',[(r[0],r[3],r[4],round(r[5],6)) for r in sorted(rows,key=lambda r:-r[3]) if r[3]][:10])
with open(str(run)+'-compare.csv','w') as f:
 c=csv.writer(f);c.writerow(['id','before_sha256','after_sha256','max_delta','changed_pixels','mae','channels_over_1']);c.writerows(rows)
