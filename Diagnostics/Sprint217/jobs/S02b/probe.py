"""Control flow only. Distances use exact integer fixtures and FP32 neighbors."""
from itertools import product
from struct import pack, unpack
def f(v): return unpack('f',pack('f',v))[0]
def neighbor(v,k): return unpack('f',pack('I',unpack('I',pack('f',v))[0]+k))[0]
def run(late,a,b,t,r):
    reach=500
    calls=[('city',min(a,reach))]
    out=('plane' if a<12600 else 'miss',a)
    pending=False
    if b<calls[0][1]:
        if not late: calls.append(('shade',b))
        pending=late
        out=('city',b)
    if r<=f(.78) and out[1]>6:
        calls.append(('terrain',out[1]))
        # Synthetic opaque hit strictly inside query. Shader accepts actual hit flag as-is.
        if 6<t<out[1]:
            out=('terrain',t)
            pending=False
    if pending: calls.append(('shade',b))
    return out,[c for c in calls if c[0]!='shade'],sum(c[0]=='shade' for c in calls)
n=saved=base=0
for args in product([5,90,12600],[6,neighbor(6,1),90,420,neighbor(500,-1),500,999],[7,70,160,600,99999],[-1,0,neighbor(.78,-1),f(.78),neighbor(.78,1)]):
    x,y=run(False,*args),run(True,*args)
    assert x[:2]==y[:2] and x[2]-y[2]==int(x[2] and y[0][0]=='terrain')
    n+=1
    saved+=x[2]-y[2]
    base+=x[2]
print('synthetic cases, baseline shade, overwritten, mismatches:',n,base,saved,0)
for args in [(12600,420,70,0),(12600,420,600,0),(90,90,160,0),(12600,6,7,0)]:
    print(args,run(False,*args),run(True,*args))
