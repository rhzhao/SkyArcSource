import numpy as np
f=np.float32
def orig(w,m):
    if w==51: return 51
    if w==52: return 52
    if w==47 or w==53: return 47
    if w==49: return 49
    if 54<=m<=60: return 'kovik'
    if m in(32,37,63): return 'glass%d'%(m==37)
    if 38<=w<=45 or m==64: return 'wall'
    if w in(33,34,35): return 'metal%d'%w
    return 'pave'
def new(w,m):
    if 47<=w<=53:
        if w==51: return 51
        if w==52: return 52
        if w==47 or w==53: return 47
        if w==49: return 49
    if m>=32:
        if w in(33,34,35): return 'metal%d'%w
        if 38<=w<=45 or m==64: return 'wall'
        if 54<=m<=60: return 'kovik'
        if m in(32,37,63): return 'glass%d'%(m==37)
    return 'pave'
S=set(np.arange(-8,140,1/256,dtype=f).tolist())
for i in range(-8,140):
    for b in (i,i+.5):
        x=f(b);y=f(b)
        for _ in range(40):
            S|={float(x),float(y)}; x=np.nextafter(x,f(1e9)); y=np.nextafter(y,f(-1e9))
S|={float('nan'),float('inf'),float('-inf')}
bad=[w for w in S if orig(w,np.rint(f(w)))!=new(w,np.rint(f(w)))]
print(len(S),'inputs, mismatched routes:',len(bad))
# sensitivity: which integer materials change route when interpolation is off by 1 ulp
for i in range(0,70):
    r={orig(float(x),np.rint(x)) for x in (np.nextafter(f(i),f(-1)),f(i),np.nextafter(f(i),f(99)))}
    if len(r)>1: print('material',i,'routes with +-1ulp',r)
