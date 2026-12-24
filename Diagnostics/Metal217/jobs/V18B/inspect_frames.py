from inventory import *
from PIL import ImageChops,ImageDraw
import numpy as np
from time import sleep
def path(d,i):return d/'data'/('%02d.png'%i)
def sample(ds,nums,name,w=566):
 h=round(w*2007/2853)
 view=Image.new('RGB',(w*len(ds),(h+20)*len(nums)))
 for j,i in enumerate(nums):
  for k,d in enumerate(ds):
   a=Image.open(path(d,i));a.thumbnail((w,h),Image.Resampling.LANCZOS,reducing_gap=2)
   view.paste(a,(k*w,j*(h+20)+20))
   ImageDraw.Draw(view).text((k*w+5,j*(h+20)+2),f'{i:02d}  {d.name}')
   sleep(.045)
 view.save(name+'.png',compress_level=1)
def diff(l,r,i):
 a,b=[Image.open(path(d,i)) for d in [l,r]]
 assert a.size==b.size and a.mode==b.mode
 delta=np.asarray(ImageChops.difference(a,b))
 y,x=np.where(delta.any(axis=2));q=delta[y,x];u=q.max(axis=1);j=u.argmax()
 print(l.name,r.name,i,a.mode,len(y),u.max(),(u>1).sum(),(u>5).sum(),(u>16).sum(),x.min(),y.min(),x.max(),y.max(),x[j],y[j],a.getpixel((int(x[j]),int(y[j]))),b.getpixel((int(x[j]),int(y[j]))),flush=True)
 with open(f'{l.name}-{r.name}-{i:02d}.csv','w') as f:
  f.write('x,y,max\n')
  if len(y)<=100000:
   for xx,yy,t in zip(x,y,u):f.write(f'{xx},{yy},{t}\n')
 sleep(.10)
if __name__=='__main__':
 for k in (6,9):
  for i in range(1,5):diff(runs[k],runs[k+1],i)
 for k in (0,3):
  for i in range(1,15,2):sample([runs[k+1]],[i+14*(k//3),i+1+14*(k//3)],'%02d-%02d'%(i+14*(k//3),i+1+14*(k//3)),750)
 for i in range(1,5):sample([runs[6],runs[7],runs[9],runs[10]],[i],f'Nora{i:02d}',490)
 for m in (1,2,3):
  for i in range(1,2 if m==3 else 5):diff(mac[0],mac[m],i)
 sample([mac[0],mac[1],mac[2]],range(1,5),'MacNora01-04',420)
 sample([mac[5]],[24],'Mac24',700)
