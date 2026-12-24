import csv,os
from PIL import Image
from pathlib import Path
p=list(csv.DictReader(open('frames.csv')))
with open('window_probes.csv','w') as f:
 w=csv.writer(f);w.writerow('time frame offsetX offsetY x y Y Ymean5 Ymean41'.split())
 for t,g,n,u,v in [('Day','K',260,2095,1279),('Dusk','L',266,2120,1338)]:
  def coord(i):
   row=next(r for r in p if r['time']==t and int(r['frame'])==i)
   return tuple(int(row[c]) for c in ('wx','wy'))
  a,b=coord(n)
  for i in range(n-2,n+3):
   x,y=coord(i);X=x+u-a;Y=y+v-b
   im=Image.open(Path(os.environ['B'])/'Dome'/t/g/f'frame-{i:04}.png').convert('L')
   def avg(x,y,r):return round(sum(im.crop((x-r,y-r,x+r+1,y+r+1)).getdata())/(2*r+1)**2,2)
   w.writerow([t,i,u-a,v-b,X,Y,im.getpixel((X,Y)),avg(X,Y,2),avg(x,y,20)])
