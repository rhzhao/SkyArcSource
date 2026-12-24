from probe import *
from PIL import ImageDraw
# manual window centers at the near edge of the road
yy=[1698,1727,1757,1789,1824,1860,1899,1942,1988]
with open('curb.csv','w') as o:
 print('scene,time,frame,y_center,red_ge_45,red_ge_55,red_ge_65,row_peak,peak_row_count',file=o)
 for t in ('Day','Dusk'):
  out=Image.new('RGB',(1152,9*122))
  for j,y in enumerate(yy):
   a=img('East',t,j+501)
   c=a[y-7:y+8,50:430]; r=red(c)
   p=(r>=45).sum(axis=1)
   print('East',t,j+501,y,*[(r>=k).sum() for k in [45,55,65]],y-7+p.argmax(),p.max(),sep=',',file=o)
   ImageDraw.Draw(out).text((0,j*122),f'East {t} K=L {j+501:04d} x50-429 y{y-15}-{y+18}',fill='white')
   out.paste(Image.fromarray(a[y-15:y+19,50:430].astype('uint8')).resize((1140,102),Image.Resampling.NEAREST),(0,j*122+17))
  out.save(f'tmp/East{t}-0501-0509-curb.png')
