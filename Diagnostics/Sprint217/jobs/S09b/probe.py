import struct
def f(x): return struct.unpack('f',struct.pack('f',x))[0]
def sat(x): return min(1.,max(0.,x))
def mul(x,y): return f(f(x)*f(y))
def add(x,y): return f(f(x)+f(y))
def key(x):
    a=sat(f(add(x,.28)/f(1.28)))
    return add(mul(mul(a,a),.52),mul(.69,sat(x)))
def direct(x,k,n):
    return add(mul(mul(k,add(add(1,mul(.46,add(1,-.24))),mul(.42,.6))),n),mul(mul(sat(-x),.095),add(1,-mul(.82,.6))))
count=zeros=bad=0
for i in range(-1024,1025):
    x=f(i/1024)
    k=key(x)
    for j in (0,.25,.5,.75,1):
        n=add(.76,mul(.46,j))
        a=direct(x,k,n)
        b=direct(x,k,1. if k==0 else n)
        count+=1
        zeros+=k==0
        bad+=struct.pack('f',a)!=struct.pack('f',b)
print('scalar cases, zero-key cases, bit mismatches:',count,zeros,bad)
assert bad==0
for x in [-.5,-.125]:
    print('incidence, key, light(noise=1), light(dapple=1):',x,key(x),direct(x,key(x),add(.76,.46)),direct(x,key(x),1.))
