from observe import *
def value(g,areas,fn):
 print(g)
 for t in 'au':
  for side in 'KL':
   print(t+side,[fn(np.asarray(im(g+t+side,n).crop((x,y,x+w,y+h)).convert('L'))) for n,x,y,w,h in areas])
value('Port',[(186+i,288-14*i+14,1475+9*i+13,17,12) for i in range(10)],lambda a:int(a.max()))
value('Roof',[(534,1342,1295,24,10),(535,1342,1356,25,11),(536,1340,1424,26,11),(537,1338,1498,28,12),(538,1335,1581,29,13),(539,1331,1674,31,14)],lambda a:round(float(a.mean()),1))
value('East',[(489+i,2315+17*i,1471+19*i,13,16) for i in range(5)],lambda a:(int(a.max()),tuple(map(int,np.unravel_index(a.argmax(),a.shape)))))
