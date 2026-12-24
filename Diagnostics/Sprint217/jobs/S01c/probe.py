import struct,math
def f(x):return struct.unpack('f',struct.pack('f',x))[0]
def u(x):return struct.unpack('I',struct.pack('f',x))[0]
def b(x):return struct.unpack('f',struct.pack('I',x))[0]
for k,span,end in [(38,.68,.98),(39,1.65,.98),(40,.132,.98),(41,1.21,.98),(43,.169,.87),(44,.208,.87)]:
 s=f(span)
 t=f(end)
 cut=u(f(s*t))
 while f(b(cut)/s)<t:cut+=1
 while f(b(cut-1)/s)>=t:cut-=1
 print(k,hex(cut),b(cut-1),b(cut),f(b(cut-1)/s),f(b(cut)/s))
s=f(.132)
for i in range(100,400):
 for ix in range(u(f(i*s))-1,u(f(i*s))+2):
  p=b(ix)
  a=f(p/s);c=f(p*f(1/s))
  if math.floor(a)!=math.floor(c):
   print('k40',hex(ix),p,a,c)
   for x in range(ix-1,ix+2):print(hex(x),f(b(x)/s),f(b(x)*f(1/s)))
   raise SystemExit
