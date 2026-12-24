"""Join per-serial readbacks to observed uploads and independent frame taps.
This is a safety check on the review, not a new timing screen or extrapolation."""
import csv,hashlib,collections,json,re
from pathlib import Path
from persistence import read,write,P
from chronicle import taps
M=P.parent
def rows(n):
 with n.open() as h:return list(csv.DictReader(h))
def raw(n):
 p=M/'runs'/n/'observed.csv'
 meta=json.loads((M/'logs'/(n+'.json')).read_text())
 assert meta['complete'] and meta['read'] and meta['seq'] and not meta['overlap'] and meta['binary']=='x04'
 assert hashlib.sha256(p.read_bytes()).hexdigest()==meta['files'][p.name]
 return {int(v['serial']):v for v in rows(p) if v['role']=='read'}
def signature(y):
 return [y[x]for x in 'serial t role library origin sha rt planar uploads charged eye_x eye_y eye_z px py pz'.split()]
def grouped(batch):
 frames=collections.defaultdict(list)
 for r in read(batch+'-pixels.csv'):
  frames[int(r['serial']),r['layer']].append(r)
 return frames
def oldcheck(b,facts):
 a='motionx'+b[-1];v=grouped(a)
 assert v.keys()==facts.keys()
 o=[]
 for k,x in sorted(facts.items()):
  y=v[k]
  assert [r['tag']for r in x]==['XF','XD','X1','XF'] and [r['tag']for r in y]==['XF','X1','X2','XF']
  hashes=[r['img_sha']for r in y+x]
  d=collections.Counter(hashes)
  o.append(dict(period=b[-1],serial=k[0],layer=k[1],earlier=a,later=b,distinct=len(d),largest=max(d.values()),XF_all_equal=int(len({hashes[i]for i in (0,3,4,7)})==1),X1_equal=int(hashes[1]==hashes[6]),XD_other_matches=sum(h==hashes[5] for i,h in enumerate(hashes)if i!=5),hash_groups=' '.join(str(hashes.index(h)+1)for h in hashes),order='XF X1 X2 XF XF XD X1 XF'))
 return o
def main():
 y=[];z=[];ov=[]
 for group in ('old','lake','east','last'):
  for p in '01':
   b='x'+group+p
   taps(b)
   audit=read(b+'-audit.csv')
   assert [r['tag']for r in audit]==['XF','XD','X1','XF']
   ev=[raw(r['run']) for r in audit]
   for i,u in enumerate(ev):
    assert u.keys()==ev[0].keys() and str(len(u))==audit[i]['n']
    assert all(signature(u[k])==signature(ev[0][k]) for k in u)
   vs=grouped(b)
   if group=='old':ov.extend(oldcheck(b,vs))
   prove=(P/(b+'-seq-proof.txt')).read_text()
   ups=0;count=0;items=[]
   for k,v in ev[0].items():
    nt=int(v['uploads']);nbytes=int(v['charged']);ups+=nt;count+=nt>0
    t=dict(batch=b,period=p,serial=k,t=v['t'],uploads=nt,charged=nbytes)
    for layer in ('final','main','planar'):
     rr=vs[k,layer]
     assert [x['run']for x in rr]==[x['run']for x in audit]
     for r in rr[1:]:
      t.update({layer+'_'+r['tag']+'_'+c:int(r[c])for c in ('pixels','outside','max_out')})
      t[layer+'_'+r['tag']+'_unique']=int(r['img_sha']not in (rr[0]['img_sha'],rr[-1]['img_sha']))
    items.append(t)
   assert all(count==int(a['any_uploads'])for a in audit)
   qs=re.findall(r'uploads=(\d+)',prove)
   assert qs and all(int(v)==ups for v in qs),(b,qs,ups)
   for active in (False,True):
    take=[v for v in items if bool(v['uploads'])==active]
    s=dict(batch=b,period=p,streaming=int(active),frames=len(take),uploads=sum(v['uploads'] for v in take),bytes=sum(v['charged'] for v in take),serials=' '.join(str(v['serial']) for v in take))
    s.update({k:sum(v[k]for v in take)for k in items[0]if k.startswith(('final_','main_','planar_')) and not k.endswith('max_out')})
    z.append(s)
   y+=items
 assert len(y)==254 and len(set((v['period'],v['serial'])for v in y))==254
 write('x-stream-events.csv',y);write('x-stream-summary.csv',z);write('x-motion-overlap.csv',ov)
 for p in '01':
  for on in (0,1):
   dd=[s for s in z if s['period']==p and s['streaming']==on]
   print(p,on,{k:sum(s[k]for s in dd)for k in ('frames','uploads','bytes','final_XD_outside','final_X1_outside','final_XF_pixels','final_XD_unique','final_X1_unique','planar_XD_pixels')})
 print('Repeated positions between motionx and xold',len(ov))
 print('First vs second F and X1',[(p,k,sum(r[k]for r in ov if r['period']==p and r['layer']=='final')) for k in ['XF_all_equal','X1_equal']for p in '01'])
if __name__=='__main__':main()
