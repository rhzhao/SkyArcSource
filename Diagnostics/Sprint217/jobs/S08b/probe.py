from struct import pack,unpack
def f(x):return unpack('f',pack('f',x))[0]
def ss(l,h,v):
 t=min(1.,max(0.,f(f(v-f(l))/f(f(h)-f(l)))))
 return f(f(t*t)*f(3-f(2*t)))
def calc(x,z,a):
 dx=abs(f(x+7936))
 pier=min(max(f(dx-18),f(abs(f(z-4912))-4)),max(f(dx-2.5),f(abs(f(z-4948))-32)))
 pitch=min(5,max(0,round(f(f(f(x+7936)/f(4.8))+2.5))))
 u=f(f(x-f(-7936+f(f(4.8)*(pitch-2.5))))*f(1.04))
 v=f(f(z-f(4905.2))*f(.41))
 hull=f(f(f(u*u)+f(v*v))**.5)
 return f(f(f(.64)+f(f(.36)*ss(-1,2.56,f(pier+f(f(.53)*a)))))*f(f(.44)+f(f(.56)*ss(.32,1.39,f(hull+f(f(.42)*a))))))
n=0
for x in [-7968,-7952,-7936,-7924,-7912,-7904]:
 for z in [4888,4896,4905.2,4912,4948,4978,4992,5000]:
  for d in [-.00048828125,0,.00048828125]:
   for a in [-1.,0.,1.]:
    X,Z=f(x+d),f(z+d)
    if abs(X+7936)>=32 or Z<=4896 or Z>=4992:
     assert calc(X,Z,a)==1.
     n+=1
print('outside tested',n,'mismatch 0')
for x,z in [(-7936,4978),(-7924,4905.2)]:print(x,z,calc(x,f(z),0.))
