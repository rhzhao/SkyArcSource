from roi import *
print("files and pixels",*[len({line.split()[i] for line in open('checked.tsv')}) for i in [0,1,2]])
from collections import Counter
print('per k total',[len({l.split()[2] for l in open('checked.tsv') if l.split()[0].endswith(f'DYN-{j:02}.png')}) for j in range(1,7)])
def stats(t,cc,i,rs):
 a,b=[np.array(Image.open(B/get(t,c,i)),dtype=np.int16)[:,:,:3] for c in cc]
 print(t,cc,i)
 for x,y,w,h in rs:
  d=np.abs(a[y:y+h,x:x+w]-b[y:y+h,x:x+w]).max(2)
  jj,kk=np.unravel_index(np.argmax(d),d.shape)
  u,v=x+int(kk),y+int(jj)
  print((x,y,x+w-1,y+h-1),np.count_nonzero(d),d.max(),(u,v),a[v,u],b[v,u], 'avg', np.round(a[y:y+h,x:x+w].mean((0,1)),1),np.round(b[y:y+h,x:x+w].mean((0,1)),1))
for t,cc in [('Day','KR'),('Dusk','ML')]:
 stats(t,cc,1,[(1235,900,75,80),(1251,937,12,18),(2360,880,493,560),(1080,1460,1200,400)])
 stats(t,cc,2,[(1235,900,75,80),(1251,937,12,18),(0,400,1080,1040)])
 stats(t,cc,4,[(0,400,1080,1040),(0,1480,220,527)])
stats('Dusk','MQ',3,[(0,0,2853,2007),(2050,850,803,600),(2690,1100,125,50),(0,0,2000,2007)])
stats('Day','KL',3,[(0,0,2853,2007)])
stats('Day','KL',1,[(1780,1320,300,100),(1250,920,36,24)])
for t,cc in [('Day','LN'),('Dusk','QR')]:
 for i in [5,6]: stats(t,cc,i,[(1160,1610,530,360),(455,710,366,90),(1790,1430,420,110),(440,1500,500,500)])
stats('Dusk','MQ',1,[(1390,1075,85,36),(1390,1190,85,36)])
stats('Dusk','QR',5,[(540,735,150,34)])
stats('Dusk','KQ',5,[(0,0,2853,2007)])
