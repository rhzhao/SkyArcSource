from observe import *
for i in range(5):
 x=2290+round(8.8*i);y=599+round(.75*i)
 print('Lake Dusk',429+i,x,y)
 a=[np.array(im('Lakeu'+k,429+i).crop((x,y,x+47,y+47)).convert('L')) for k in 'KL']
 for j in range(24,35):print(y+j,*[''.join('#' if p>=170 else ':' if p>=125 else '.' for p in b[j]) for b in a])
for k in 'KL':
 for i,(x,y) in enumerate([(2244,1033),(2259,1044),(2274,1053),(2291,1061),(2307,1073),(2325,1082)]):
  a=np.array(im('Easta'+k,489+i).crop((x-3,y-6,x+4,y+7)).convert('L'))
  print('East Day',k,489+i,x,y,int((a.min(axis=1)<70).sum()),a.min(axis=1))
