import csv,sys,hashlib,json,math
from pathlib import Path
D=Path(__file__).resolve().parents[1]
A=D/'analysis'/sys.argv[1]
E=D/'jobs/E2/phone'
def rows(p):return list(csv.DictReader(p.open()))
def idx(x,fields):
 a={tuple(y[k] for k in fields.split()):y for y in x}
 assert len(a)==len(x)
 return a
gps=idx(rows(E/'gpu.csv'),'run window')
ds=idx(rows(E/'display.csv'),'run window')
ps=idx(rows(E/'pairs.csv'),'reference item window')
out=[]
def check(field,l,r,k,e):
 a,b=float(l),float(r)
 assert math.isfinite(a+b)
 out.append(dict(key='|'.join(k),field=field,main=a,independent=b,abs=abs(a-b),agree=abs(a-b)<=e))
for x in rows(A/'cuts.csv'):
 k=x['name'],{'0':'full','500':'from05','1000':'from1','2000':'from2'}[x['cut_ms']]
 for field,other in zip(['fps','p95_ms','p99_ms','frames','worst'],['fps','p95','p99','frames','worst_frames']):check(field,x[field],ds[k][other],k,.000011)
for x in rows(A/'windows.csv'):
 k=x['name'],{'zero':'sub0'}.get(x['window'],x['window'])
 if k not in gps:print('additional window',k);continue
 for field,other in zip(['med_gpu','frames','overlaps'],['median','n','overlap']):check(field,x[field],gps[k][other],k,.000011)
 for field in ('fps','p99','p95'):check(field,x[field],ds[k][field],k,.000011)
for x in rows(A/'screen.csv'):
 k=x['left'],x['right'],{'zero':'sub0'}.get(x['window'],x['window'])
 if k not in ps:print('unverified',k);continue
 for f,h in zip(['paired_delta','matched','pos','raw_delta','alt_delta','alt_bins'],['paired','paired_bins','paired_pos','unbinned','grid','grid_bins']):check(f,x[f],ps[k][h],k,.000011)
f=(A.parent/(sys.argv[1]+'-reconcile.csv')).open('x')
w=csv.DictWriter(f,fieldnames=out[0]);w.writeheader();w.writerows(out);f.close()
bad=[v for v in out if not v['agree']]
print(len(out),'reviewed',len(bad),'different',bad[:2])
assert not bad
