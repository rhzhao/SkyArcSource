"""Numbered frame-by-frame observations. Consecutive runs in a section, no conclusions between sections."""
from persistence import read,write
from collections import defaultdict
import sys,itertools
def compare(batch):
 rows=read(batch+'-pixels.csv')
 table=defaultdict(list)
 for r in rows:table[r['layer'],int(r['serial'])].append(r)
 assert all([v['tag']for v in group]==['XF','XD','X1','XF']for group in table.values())
 out=[];summary=[]
 for layer in ['final','main','planar']:
  serials=sorted(s for l,s in table if l==layer)
  assert serials==list(range(min(serials),max(serials)+1))
  for tag,col in [('XD',1),('X1',2),('XF',3)]:
   values=[];shared=0
   for f in serials:
    aa=table[layer,f]
    v=aa[col]
    assert (v['pixels']=='0')==(v['img_sha']==aa[0]['img_sha'])
    fst=(v['delta_sha']==aa[3]['delta_sha'] and v['delta_sha']!='-')
    eq=(aa[1]['img_sha']==aa[2]['img_sha'])
    y=dict(batch=batch,period=int(batch[-1]),tag=tag,layer=layer,serial=f,equals_reference=int(v['img_sha']==aa[0]['img_sha']),equals_end=int(v['img_sha']==aa[3]['img_sha']),same_signed_change_as_end=int(fst),XD_equals_X1=int(eq),**{k:int(v[k])for k in ['pixels','peak','n8','n32','outside','max_out','L1','alpha','peak_x','peak_y']})
    values.append(y);out.append(y)
   def add(k):return sum(r[k]for r in values)
   def top(k):return max(r[k]for r in values)
   def streak(k):return max([sum(1 for _ in g) for val,g in itertools.groupby(values,lambda r:r[k]>0) if val]or [0])
   summary.append(dict(batch=batch,period=int(batch[-1]),tag=tag,layer=layer,start=min(serials),end=max(serials),frames=len(serials),different=len(serials)-add('equals_reference'),pixels=add('pixels'),peak=top('peak'),outside=add('outside'),max_out=top('max_out'),outside_frames=sum(r['outside']>0 for r in values),longest_run_outside=streak('outside'),peak_frame_pixels=top('pixels'),n8=add('n8'),n32=add('n32'),alpha=add('alpha'),XD_equals_X1=add('XD_equals_X1'),repeated_F_change=add('same_signed_change_as_end'),diff_frames=' '.join(str(r['serial'])for r in values if r['pixels'])))
 return summary,out
if __name__=='__main__':
 res=[compare(tag)for tag in sys.argv[1:]]
 for j,d in enumerate(['extra-motion-summary.csv','extra-motion-details.csv']):
  flat=[r for l in res for r in l[j]]
  write(d,flat)
  if j==0:
   for tag in ['XF','XD','X1']:
    z=[t for t in flat if t['layer']=='final' and t['tag']==tag]
    print(tag,'frames',sum(r['frames']for r in z),'different',sum(r['different']for r in z),'pixels',sum(r['pixels']for r in z),'outside',sum(r['outside']for r in z),'max residual',max(r['max_out']for r in z))
