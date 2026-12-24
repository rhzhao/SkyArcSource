import sys,csv
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
I=Path(sys.argv[1])
with open('tmp/lights.csv','w') as out:
 w=csv.writer(out);w.writerow(('scene','file','white','outside','outsidePoints','maxLakeMin','maxLakeRed','maxLakeAvg','eastPoints'))
 for loc,start in [('Port',186),('Lake',429),('East',489),('Roof',534)]:
  for sun in ('Day','Dusk'):
   A=Image.new('RGB',(5*311,6*235));d=ImageDraw.Draw(A)
   for i in range(30):
    f=f'frame-{i+start:04}.png'
    im=Image.open(I/loc/sun/'K'/f).convert('RGB'); a=np.asarray(im)
    x,y=(i%5)*311,(i//5)*235; d.text((x+2,y+1),f'{loc}/{sun}/K/{f}',fill='white')
    A.paste(im.resize((310,218),Image.Resampling.LANCZOS),(x,y+16))
    yy,xx=np.where((a[:,:,0]>=245)&(a[:,:,1]>=245)&(a[:,:,2]>=245))
    outliers=[(int(x),int(y)) for x,y in zip(xx,yy) if not(570<=x<2300 and 550<=y<1380)]
    lake=['']*3; east=[]
    if loc=='Lake':
     q=a[1270:,500:2350,:]
     lake=[q.min(axis=-1).max(),q[:,:,0].max(), round(q.mean(axis=-1).max(),3)]
    if loc=='East' and i<18:
     y0=1500+int(17*i+.32*i*i);u=a[y0:,:2300,:]
     yy,xx=np.where((u[:,:,0]>195)&(u[:,:,1]>160)&(u[:,:,2]>100))
     east=[(int(x),int(y+y0)) for x,y in zip(xx,yy) if y+y0>1530+17*i+.32*i*i and abs(int(x)-1700)<170 or (abs(int(x)-650)<170 and y+y0>1510+17*i+.32*i*i)]
    w.writerow([loc+'/'+sun,f,np.count_nonzero(a.min(2)>=245),len(outliers),str(outliers[:6]),*lake,str(east[:25])])
   A.save('tmp/'+loc+'-'+sun+'-'+str(start).zfill(4)+'-'+str(start+29).zfill(4)+'.png')
