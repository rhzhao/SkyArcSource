# Offline replay of battle_districts: face order, 1M vertex batches, triangle counts, extents
import zlib,struct,csv,numpy as np
from pathlib import Path
R=Path('.');o=zlib.decompress((R/'crates/sky-world/src/battle/registry/owners.bin').read_bytes())
rows={int(r[0]):r for r in list(csv.reader(open(R/'crates/sky-world/src/battle/registry/registry.csv',encoding='utf-8')))[1:] if r[2]!='retired'}
at=8;T={};lo={};hi={};bad=[];boxes=set();far=[]
for n,f in [('01','atlas150'),('02','atlas150'),('03','atlas152'),('04','atlas152'),('05','atlas150'),('06','atlas152'),('07','atlas150'),('08','atlas154')]:
    d=zlib.decompress((R/'graphics/assets'/f/(n+'.z')).read_bytes());faces=struct.unpack_from('<I',d,8)[0]
    h=struct.unpack_from('<5I',o,at);at+=20
    runs=np.frombuffer(o,'<u4',h[1]*2,at).reshape(-1,2);at+=8*h[1]
    so=np.frombuffer(o,'<u4',h[2],at);at+=4*sum(h[2:]);boxes|=set(so.tolist())
    own=np.repeat(runs[:,1],runs[:,0]).tolist();p=20
    for i in range(faces):
        c=d[p];k=own[i]
        if k:
            q=struct.unpack_from(f'<{3*c}f',d,p+6);x=q[0::3];z=q[2::3]
            T[k]=T.get(k,0)+c-2
            a=lo.setdefault(k,[9e9,9e9]);b=hi.setdefault(k,[-9e9,-9e9])
            a[0]=min(a[0],*x);a[1]=min(a[1],*z);b[0]=max(b[0],*x);b[1]=max(b[1],*z)
        p+=6+12*c+(12 if 24<=d[p+2]<=27 else 0)
    ns=struct.unpack_from('<I',d,p)[0];S=np.frombuffer(d,'<f4',12*ns,p+4).reshape(-1,12)
for k,r in rows.items():
    x,z,hx,hz=[float(r[i]) for i in (5,7,8,10)];m=np.hypot(hx,hz)
    e=max(x-lo[k][0],hi[k][0]-x,z-lo[k][1],hi[k][1]-z)-m;far.append((round(float(e),2),k))
print('buildings',len(rows),'named',len(T),'unknown ids',set(T)-set(rows),'29/74',T[29],T[74])
print('worst reach beyond diagonal',sorted(far)[-4:]);print('no box',sum(k not in boxes for k in rows))
