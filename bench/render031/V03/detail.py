from sample import *
for i,letters,m,x,y,w,h in [(0,'AD',0,2110,1230,360,270),(0,'AD',0,2420,1230,330,230),(0,'ABC',1,590,262,160,120),(5,'AE',0,500,620,500,240),(7,'AE',0,0,810,240,240),(9,'AD',1,350,475,120,100)]:
 sample('q2-rt2',i,letters,bool(m),1,(x,y,w,h))
 a=bg('q2-rt2','A',i,m)
 for k in letters[1:]:
  b=bg('q2-rt2',k,i,m)
  delta=np.abs(a[y:y+h,x:x+w].astype('i2')-b[y:y+h,x:x+w]).max(axis=2)
  yy,xx=np.where(delta>0)
  print(i,k,'M' if m else 'C',len(xx),delta.max(),(int(xx.min())+x,int(yy.min())+y,int(xx.max())+x,int(yy.max())+y))
