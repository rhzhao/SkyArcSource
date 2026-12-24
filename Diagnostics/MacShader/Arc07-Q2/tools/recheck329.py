"""Fixed 7-pose image diagnostic. Sealed E1/r5b and E1/extra scripts imported intact."""
from pathlib import Path
import csv,sys
M=Path(__file__).resolve().parents[1]
A=M/'analysis'
sys.path.insert(0,str(M/'jobs/E1/extra'))
import extra_check as q
q.F.HERE=A/'recheck329'
(q.F.HERE/'out').mkdir(parents=True,exist_ok=True)
def rows(n):
 with (A/(n+'-pixels.csv')).open() as h:
  return [d for d in csv.DictReader(h) if 326<=int(d['serial'])<=332]
def key(r):return (r['serial'],r['layer'])
orig=rows('xold0')
assert len(orig)==84
ref={(key(r),r['tag']):r for r in orig}
first={key(r):r for r in orig if '-01-' in r['run']}
out=[]
for n,t in [('xchecka0','XF XD X1 XF'),('xcheckb0','XF X1 XD XF')]:
 q.SPEC[n]=q.Spec('x04',0,True,range(326,333),t.split())
 q.batch(n)
 rec=rows(n)
 assert len(rec)==84
 left={key(r):r for r in rec if '-01-' in r['run']}
 right={key(r):r for r in rec if '-04-' in r['run']}
 for r in rec:
  k=key(r)
  xd=ref[k,'XD']
  eq=lambda d: int(d['img_sha']==r['img_sha'])
  record=dict(r,equal_left=eq(left[k]),equal_right=eq(right[k]),brackets_agree=int(left[k]['img_sha']==right[k]['img_sha']),equal_orig_F=eq(first[k]),equal_orig_XD=eq(xd),same_delta_XD=int(xd['delta_sha']==r['delta_sha']),same_orig_left=int(first[k]['img_sha']==left[k]['img_sha']))
  assert (int(r['pixels'])==0)==bool(record['equal_left'])
  out.append(record)
  if not record['equal_orig_F'] or not record['equal_left'] or r['serial']=='329' and r['layer']=='final':print(r['run'],k,r['pixels'],r['peak'],record['equal_orig_F'],record['equal_orig_XD'],record['same_delta_XD'])
assert len(out)==168
with (A/'check329.csv').open('w',newline='')as h:
 w=csv.DictWriter(h,fieldnames=out[0]);w.writeheader();w.writerows(out)
