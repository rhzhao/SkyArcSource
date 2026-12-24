from scan import *
for t in ['Day','Dusk']:
 for f,x,y in zip(range(503,510),[1472,1475,1478,1482,1485,1489,1494],[1699,1729,1750,1794,1840,1873,1917]):
  print(t,f)
  for k in 'KL':
   im=np.asarray(get('East/'+t,f,k).crop((x-7,y-10,x+8,y+22))).astype(float)
   im=im.mean(2)
   r,c=np.unravel_index(im[:17].argmax(),im[:17].shape)
   print(k,(x-7+c,y-10+r),np.round(im[r+4:r+17,3:12].min(1)).astype(int),np.round(im[r+4:r+17,3:12].max(1)).astype(int))
for t in ['Day','Dusk']:
 for f,y in zip(range(539,545),[1230,1310,1420,1530,1680,1820]):
  for k in 'KL':
   i=np.asarray(get('Roof/'+t,f,k).crop((1380,y,1420,y+180))).astype(float)
   r=i[:,:,0]-i[:,:,1]; rows=np.where(r.max(1)> (22 if t=='Day' else 70))[0]
   segs=np.split(rows,np.where(np.diff(rows)>1)[0]+1);print(t,k,f,[(s[0]+y,s[-1]+y, np.argmax(r[s].max(0))+1380) for s in segs if len(s)>2])
