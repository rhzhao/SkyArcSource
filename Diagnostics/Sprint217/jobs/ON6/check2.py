import numpy as np
f=np.float32
num=f(f(85)-f(36.6)); den=f(0.12)
print("RQR div",repr(f(num/den)),"recip",repr(f(num*f(f(1)/den))))
def ss(e0,e1,x,form):
    t=f(min(max(f(f(x-f(e0))/f(f(e1)-f(e0))),0),1)); v=f(t*t)
    return f(v*f(f(3)-f(f(2)*t))) if form==0 else f(f(f(3)*v)-f(f(f(2)*t)*v))
for name,(e0,e1,x) in {"S05":(0.7,6.0,5.999998569488525),"S06":(0.6,2.2,2.1999995708465576)}.items():
    a,b=ss(e0,e1,f(x),0),ss(e0,e1,f(x),1)
    print(name,"formA",repr(a),"formB",repr(b),"1-A",float(f(1)-a),"1-B",float(f(1)-b))
# worst-case S05 deviation bound: weight 1ulp-ish * max|0.59(b-.5)+0.34(g-.5)|
w=float(f(1)-np.nextafter(f(1),f(0)))
print("S05 max fine dev",w*(0.59*0.5+0.34*0.5),"S06 max dev",w*0.23*0.5, "8bit step",1/255,"fp16 ulp@1",2**-10)
