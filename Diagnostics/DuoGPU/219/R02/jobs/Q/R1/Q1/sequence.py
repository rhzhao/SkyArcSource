from inspect_q import *
for scene in ['Dome','East']:
 for period in ['Day','Dusk']:
  g=scene+'/'+period
  items=[(s,f,'K') for s,f in groups if s==g]
  for i in range(0,len(items),15):
   z=items[i:i+15]
   preview(f'{scene}-{period}-{z[0][1][6:10]}-{z[-1][1][6:10]}.jpg',z,440,3)
