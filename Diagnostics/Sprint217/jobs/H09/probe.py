"""Small synthetic packet-input counterexamples. Not a Metal execution."""
from pathlib import Path
from ctypes import CDLL,c_float
import struct,re,math
lib=CDLL(None)
def fp(name,n):
    fn=getattr(lib,name)
    fn.argtypes=[c_float]*n
    fn.restype=c_float
    return fn
fma=fp('fmaf',3)
sqrt=fp('sqrtf',1)
sin=fp('sinf',1)
cos=fp('cosf',1)
def f(x): return c_float(x).value
def u(x): return struct.unpack('I',struct.pack('f',x))[0]
def step(x,i): return struct.unpack('f',struct.pack('I',u(x)+i))[0]
def vecs(line):
    return list(zip(*[list(map(lambda s:f(float(s)),v.split(','))) for v in re.findall(r'metal::float4\(([^)]+)\)',line)]))
src=(Path(__file__).resolve().parents[2]/'proof/M03stable/hardware.metal').read_text()
packets=[vecs(line) for line in src.splitlines() if ' = packet(' in line]
assert len(packets)==3 and all(len(p)==4 for p in packets)
def omega(x,z,mode):
    r=f(f(x*x)+f(z*z))
    if mode=='normX':r=fma(x,x,f(z*z))
    if mode=='normZ':r=fma(z,z,f(x*x))
    k=sqrt(r)
    if mode=='inner+':k=step(k,1)
    if mode=='inner-':k=step(k,-1)
    w=sqrt(f(f(9.81)*k))
    if mode=='outer+':w=step(w,1)
    return w
def packet(lanes,p,q,t,mode):
    h=dx=dz=0.
    angles=[]
    for a,x,z,offset in lanes:
        w=omega(x,z,mode)
        r=f(f(x*p)+f(z*q))
        if mode=='phaseX':r=fma(x,p,f(z*q))
        if mode=='phaseZ':r=fma(z,q,f(x*p))
        arg=fma(-w,t,r) if mode=='phaseT' else f(r-f(w*t))
        theta=f(arg+offset)
        angles.append(theta)
        s=sin(theta)
        d=f(f(a*cos(theta))*f(1+f(f(.44)*s)))
        h=f(h+f(a*f(s+f(f(.22)*f(f(s*s)-.5)))))
        dx=f(dx+f(d*x))
        dz=f(dz+f(d*z))
    return angles,h,dx,dz
print('lane omega_hex normX normZ inner+ inner- outer+ [ulp]')
for key,lanes in zip('ABR',packets):
    for i,(_,x,z,_) in enumerate(lanes):
        base=u(omega(x,z,''))
        print(key+str(i),hex(base),*(u(omega(x,z,m))-base for m in ('normX','normZ','inner+','inner-','outer+')))
print('mode t changed_packets/192 max_abs_theta max_abs_h max_abs_dx_or_dz worst_h_packet p q B_h perturbed_h')
for mode in ('normX','normZ','inner+','inner-','outer+','phaseX','phaseZ','phaseT'):
    for t in (f(2.5), f(785/100), f(8191.125)):
        rows=[]
        for key,lanes in zip('ABR',packets):
            for i in range(64):
                p=f(-9172.375+331.3125*i)
                q=f(3412.125-953.5625*(i%13))
                a=packet(lanes,p,q,t,'')
                b=packet(lanes,p,q,t,mode)
                rows.append((max(abs(x-y) for x,y in zip(a[0],b[0])),abs(a[1]-b[1]),max(abs(a[j]-b[j]) for j in (2,3)),key,p,q,a[1],b[1]))
        worst=max(rows,key=lambda r:r[1])
        print(mode,t,sum(r[0]!=0 for r in rows),*[max(r[j] for r in rows) for j in range(3)],*worst[3:])
