from PIL import Image
import csv,numpy as np,os
d=os.environ['TMPDIR']
rows=list(csv.DictReader(open('flight.csv')))
sheet=Image.new('RGB',(1426,1506))
for i,k in enumerate('06 07 21 35 41 49'.split()):
 r=[a for a in rows if a['id']==k]
 assert len(r)==6 and all(len(set(a[f] for a in r))==1 for f in 'period t x y z bank yaw pitch quality rt fx w h out_w out_h'.split())
 imgs=[]
 for j,arm in enumerate('ANTZYA'):
  img=Image.open(f'{k}-{j:02d}-{arm}-00.png')
  assert img.size==(2853,2007) and r[j]['variant']==arm
  imgs.append(np.asarray(img))
 sheet.paste(img.convert("RGB").resize((713,502)),(i%2*713,i//2*502))
 for j,s in enumerate(imgs[:-1]):
  diff=np.max(np.abs(s.astype('int16')-imgs[-1]),axis=2)
  y,x=np.where(diff>0)
  if x.size==0: print(k,j,'exact');continue
  yy,xx=np.unravel_index(np.argmax(diff),diff.shape)
  print(k,j,len(x),'bounds',(x.min(),y.min(),x.max(),y.max()),'peak',diff.max(),(xx,yy),'gt 8',np.sum(diff>8),'gt 32',np.sum(diff>32),'blocks',sorted(zip(*np.unique(x//128+(y//128)*100,return_counts=True)),key=lambda a:-a[1])[:4])
sheet.save(d+'/06-07-21-35-41-49-05-A.png')
