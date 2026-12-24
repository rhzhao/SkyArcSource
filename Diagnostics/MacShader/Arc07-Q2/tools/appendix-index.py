"""Export a compact, neutral image list for independent, post-timing viewing."""
from pathlib import Path
import hashlib,csv
from persistence import read,P
Q=P.parent/'quality/detail'
rows=read('motion-key.csv')
assert [r['id'] for r in rows]==[f'{i:02}'for i in range(39,68)]
out=[]
for x in rows:
 t=dict(id=x['id'],series='short' if 39<=int(x['id'])<=41 else 'still',time_sec=x['time'],period=x['period'])
 for k in 'LR':
  t[k]=x[k]
  assert t[k]==x['id']+'-'+k+'.png'
  t[k+'_sha256']=hashlib.sha256((Q/x[k]).read_bytes()).hexdigest()
  assert t[k+'_sha256']==x[k+'_png_sha']
 out.append(t)
with (Q/'index.csv').open('w',newline='')as f:
 w=csv.DictWriter(f,fieldnames=out[0]);w.writeheader();w.writerows(out)
assert len(list(Q.glob('*.png')))==58
print('29 numbered pairs verified')
