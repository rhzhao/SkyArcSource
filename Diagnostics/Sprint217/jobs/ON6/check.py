import numpy as np
f=np.float32
# FGL early
d1=np.frombuffer(np.uint32(0x43800042).tobytes(),f)[0]
lo=f(d1-f(0.002)); cmp=f(d1-f(0.004)); t=np.nextafter(cmp,f(0))
print("FGL d1",repr(d1),"lo",repr(lo),"cmp",repr(cmp),"t",repr(t),"t<cmp",t<cmp,"lo-t mm",(float(lo)-float(t))*1e3,"d1-t mm",(float(d1)-float(t))*1e3)
# smoothstep two forms
def F(x): return f(x)
def ssA(t): v=F(t*t); return F(v*F(f(3)-F(f(2)*t)))
def ssB(t): v=F(t*t); return F(F(f(3)*v)-F(F(f(2)*t)*v))
def norm(x,a,b): return f(min(max(F(F(x-a)/F(b-a)),0),1))
# search where A==1 vs B<1 near t~1
ts=[np.nextafter(f(1),f(0))]
for i in range(30): ts.append(np.nextafter(ts[-1],f(0)))
diff=[(repr(x),repr(ssA(x)),repr(ssB(x))) for x in ts if ssA(x)!=ssB(x)]
print("SS diffs near1:",diff[:5],len(diff))
