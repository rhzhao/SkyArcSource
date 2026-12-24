from scan import *
for t in ['Day','Dusk']:
 for f in range(489,511):
  # track lamp using yellow head
  x,y={489:(1449,1403),496:(1456,1527),503:(1471,1699),504:(1475,1729),505:(1478,1761),506:(1482,1796),507:(1485,1833),508:(1489,1873),509:(1494,1916),510:(1498,1962)}.get(f,(0,0))
  if not x:continue
  print(t,f,x,y,end=' ')
  for k in 'KL':
   im=np.asarray(get('East/'+t,f,k).crop((x-5,y+4,x+6,y+17))).astype(float).mean(2)
   print(k,int(np.round(np.mean(np.ptp(im,axis=1)))),end=' ')
  print()
