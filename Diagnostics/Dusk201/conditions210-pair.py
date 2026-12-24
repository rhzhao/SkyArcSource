import csv,os,sys
from pathlib import Path
sys.path.insert(0,'bench/render023')
import verify
D=Path(os.environ['D'])
rows=[]
av=list(verify.mac(D/'conditions200ref'));bv=list(verify.mac(D/'conditions210'))
assert len(av)==len(bv)==168
for (x,t,a,b),(y,u,c,d) in zip(av,bv):
 assert x==y and t==u
 rows.append([*x,t,*verify.diff(verify.pixels(b),verify.pixels(d))])
with (D/'conditions200to210.csv').open('w') as f:
 w=csv.writer(f); w.writerow(('id','weather','vis','state','m','fov','rt','frame','changed','gt8','peak','x','y')); w.writerows(rows)
for i in range(4):
 q=[r for r in rows if (int(r[0])-1)//14==i]; print(i,len(q),sum(r[8] for r in q),sum(r[9] for r in q),max(r[10] for r in q))
