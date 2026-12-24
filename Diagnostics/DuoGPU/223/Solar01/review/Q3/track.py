from audit import *
from itertools import groupby
stats=list(csv.DictReader(open('motion.csv')))
out=[]
for seq,group in groupby(stats,lambda r:r['sequence']):
 for i,r in enumerate(group):
  im=load(r['number'],'a')[0]
  L=np.asarray(Image.fromarray(im).convert('L')).astype('i2')
  if i==0:
   x,y={'Nora-02 绿穹顶':(1341,1257),'Nora-04 东岸越顶':(2372,624),'Nora-05 高楼越顶':(950,1785)}[r['scene']]
   dx=dy=0; score=0
  else:
   z=48 if seq=='U04' else 32; h=32
   patch=prev[y-h:y+h+1:2,x-h:x+h+1:2]
   cand=np.lib.stride_tricks.sliding_window_view(L[y-h-z:y+h+z+1,x-h-z:x+h+z+1],(65,65))[:,:,::2,::2]
   scoremap=np.abs(cand-patch).mean(axis=(2,3))
   v,u=np.unravel_index(scoremap.argmin(),scoremap.shape)
   dx=int(u-z);dy=int(v-z);x+=dx;y+=dy;score=scoremap[v,u]
  prev=L
  out.append(dict(number=r['number'],sequence=seq,t=r['t'],x=x,y=y,step_x=dx,step_y=dy,match_MAD=round(score,4)))
 print(seq,[(d['step_x'],d['step_y'],d['match_MAD']) for d in out if d['sequence']==seq])
save('tracking.csv',out)
