from PIL import Image
import numpy as np,sys
for s in [211,325,490,565]:
 def read(folder,arm='1'):
  return np.array(Image.open(f'{folder}/{s}-{arm}.png'),dtype=np.int16)[:,:,:3]
 prev='../../01/runs/final03'+('a' if s<400 else 'b')
 b=read('runs/base');t=read('runs/base','truth');y=read('runs/base','today');h=read(prev)
 assert np.array_equal(b,read(prev,'1s'))
 # Rays removed a dark detail while both controls agree with the original dark value.
 def light(x):return x.mean(2)
 l=light(b);mask=(light(h)-l>=25)&(abs(l-light(t))<=10)&(abs(l-light(y))<=10)
 false=(light(h)-l>=25)&(light(t)-l>=25)&(light(y)-l>=25)&(abs(light(h)-light(t))<=10)
 print("false proxy",s,false.sum())
 x=read('runs/soft')
 for j,i in zip(*np.where(mask&(light(x)-l>=25))):
  print(s,i,j,[m[j,i].tolist() for m in [t,y,b,h,x]],(light(x)-l)[j-1:j+2,i-1:i+2])
