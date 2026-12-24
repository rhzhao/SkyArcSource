from compare import *
from sheetonly import sheet
for t,st in [('Day','KLR'),('Dusk','MLQ')]:
 st='KLR' if t=='Day' else 'LMQ'
 sheet([f'Scene1/{t}/{s}' for s in st],[f'DYN-{k:02}.png' for k in [2,3,4,5,6]],[(1480,840,1800,1400),(760,719,900,870),(830,380,1060,560),(2570,280,2790,450),(1550,230,1840,449)],t+'2')
for t,F in [('Twilight',['32.png','35.png']),('Night',['46.png','49.png'])]:
 for f,R in zip(F,[[(1090,960,1530,1430),(1650,697,1990,1010),(875,920,1220,1240),(1290,1320,1610,1620)],[(875,780,1260,1200),(1930,1200,2590,1570),(2020,1630,2590,2007)]]):
  m=np.asarray(Image.open(files['Survey/'+t+'/K',f]))[:,:,:3].max(axis=2)
  for r in [(0,0,2853,2007)]+R:
   x,y,X,Y=r
   a=m[y:Y,x:X]
   print(t,f,r,'ALL0/ <=8 / top=255', (a==0).sum(),(a<=8).sum(),(a==255).sum(),round(100*(a<=8).mean(),2),np.percentile(a,[50,90,99,100]))
for t,st in [('Day','KR'),('Dusk','ML')]:
 for k in [1,2,4]:
  a,b=[read(t,ch,k) for ch in st]
  mask=np.any(a!=b,axis=2)
  print(t,k,'different',mask.sum(),'more blue-red vs green',((b[mask][:,[0,2]].astype(float).mean(axis=1)-b[mask][:,1])>(a[mask][:,[0,2]].astype(float).mean(axis=1)-a[mask][:,1])).sum())
  for (x,y,X,Y) in {1:[(0,0,2000,2007),(2400,0,2853,2007)],2:[(0,0,2853,800),(0,850,1000,2007),(1000,850,2853,2007)],4:[(0,0,100,2007),(900,0,1000,2007)]}[k]:
   print(x,y,X,Y,mask[y:Y,x:X].sum())
