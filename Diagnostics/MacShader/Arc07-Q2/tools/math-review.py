"""Read-only diagnostic. All numerical comparisons use internally matched Mac controls.
Mark changed ordinary pairs which fail to recur. Cross-source SHA is evidence of reproducibility, not cause."""
from pathlib import Path
import csv,sys,hashlib,json
M=Path(__file__).resolve().parents[1]; A=M/'analysis'
def read(p):
 with p.open() as f:return list(csv.DictReader(f))
def tbl(n,t):
 rows=[x for x in read(A/(n+'-pixels.csv')) if x['layer']=='final' and x['tag']==t]
 pts={}
 for r in rows:pts.setdefault(r['serial'],r)
 assert len(pts)>=14,(n,t,len(pts))
 return pts
def join(period):
 output=[]
 n='norm5'+period;ss='safe5'+period
 for t,g in (('F','a'),('a_R2C','a'),('a_W1','a'),('a_R2W','a'),('B1','b'),('Bm','b'),('C2','c'),('C2helpn','c'),('C2help','c'),('XI','xi'),('XI2','xi')):
  h='q2'+g+period
  ft,fn,fs=tbl(h,'F'),tbl(n,'F'),tbl(ss,'F')
  old,new,safe=tbl(h,t),tbl(n,t),tbl(ss,t)
  assert old.keys()<=new.keys()==safe.keys()
  for k,v in new.items():
   u=old.get(k)
   w=safe[k]
   assert v['serial']==w['serial']==k
   item=dict(period=period,tag=t,serial=k,original_batch=h if u else '',ordinary=n,strict=ss,original_pixels=u['pixels'] if u else '',original_peak=u['peak'] if u else '',repeat_pixels=v['pixels'],repeat_peak=v['peak'],match_F=int(ft[k]['img_sha']==fn[k]['img_sha']) if u else '',match_img=int(u['img_sha']==v['img_sha']) if u else '',match_delta=int(u['delta_sha']==v['delta_sha']) if u else '',safe_pixels=w['pixels'],safe_peak=w['peak'],safe_n32=w['n32'],safe_outside=w['outside'],safe_ref_changed=int(fn[k]['img_sha']!=fs[k]['img_sha']))
   output.append(item)
 rr=[]
 for tag in dict.fromkeys(i['tag'] for i in output):
  group=[v for v in output if v['tag']==tag and v['original_batch']]
  def total(q):return sum(int(v[q]) for v in group)
  def peak(q):return max(int(v[q]) for v in group)
  rr.append(dict(period=period,tag=tag,original_matched=len(group),same_F=total('match_F'),same_image=total('match_img'),same_delta=total('match_delta'),original_pixels=total('original_pixels'),repeat_pixels=total('repeat_pixels'),safe_pixels=total('safe_pixels'),repeat_peak=peak('repeat_peak'),safe_peak=peak('safe_peak'),safe_n32=total('safe_n32'),safe_F_changed=total('safe_ref_changed')))
 return output,rr
if __name__=='__main__':
 d=[join(p) for p in '01']
 for j,nm in enumerate(('math-by-frame','math-by-tag')):
  out=d[0][j]+d[1][j]
  with (A/(nm+'.csv')).open('w',newline='') as f:
   w=csv.DictWriter(f,fieldnames=list(out[0]));w.writeheader();w.writerows(out)
 print('Diagnostic only. Each result against the F of the same mode. No performance derived.')
