from probe import *
with open('line.csv','w') as o:
 print('time,frame,y,dx,red45_columns_of_80',file=o)
 for t in ('Day','Dusk'):
  for i,y in enumerate([1698,1727,1757,1789]):
   a=img('East',t,501+i)
   v=red(a[y-7:y+8]).max(0)
   print(t,501+i,[(int(q[0]),int(q[-1])) for q in runs(v[:500]>=45) if q.size>=5])
   for dx in [-35,-30,-25,-20,-15,-10,0]:
    x=190+dx*i
    print(t,501+i,y,dx,(v[x:x+80]>=45).sum(),sep=',',file=o)
