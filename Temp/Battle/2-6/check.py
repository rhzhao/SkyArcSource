import zlib,struct,csv,numpy as np
from pathlib import Path
R=Path('.');A=R/'graphics/assets'
o=zlib.decompress((R/'crates/sky-world/src/battle/registry/owners.bin').read_bytes());print(len(o),o[:8])
rows=list(csv.reader(open(R/'crates/sky-world/src/battle/registry/registry.csv',encoding='utf-8')))[1:]
at=8
tot={}
for n,f in [('01','atlas150'),('02','atlas150'),('03','atlas152'),('04','atlas152'),('05','atlas150'),('06','atlas152'),('07','atlas150'),('08','atlas154')]:
    d=zlib.decompress((A/f/(n+'.z')).read_bytes())
    faces=struct.unpack_from('<I',d,8)[0]
    h=struct.unpack_from('<5I',o,at);at+=20
    runs=np.frombuffer(o,'<u4',h[1]*2,at).reshape(-1,2);at+=h[1]*8
    v=[]
    for k in h[2:]:
        v.append(np.frombuffer(o,'<u4',k,at));at+=4*k
    p=20;own=np.repeat(runs[:,1],runs[:,0])
    tris={29:0,74:0};box={}
    for i in range(faces):
        c=d[p]
        if own[i] in tris:
            tris[own[i]]+=c-2
            q=np.frombuffer(d,'<f4',3*c,p+6).reshape(-1,3)
            b=box.setdefault(own[i],[q.min(0),q.max(0)]);b[0]=np.minimum(b[0],q.min(0));b[1]=np.maximum(b[1],q.max(0))
        p+=6+12*c+(12 if 24<=d[p+2]<=27 else 0)
    sh=struct.unpack_from('<I',d,p)[0];S=np.frombuffer(d,'<f4',sh*12,p+4).reshape(-1,12);p+=4+48*sh
    lm=struct.unpack_from('<I',d,p)[0];L=np.frombuffer(d,'<f4',lm*4,p+4).reshape(-1,4)
    li=np.frombuffer((A/f/(n+'.lights')).read_bytes(),'<f4').reshape(-1,4)
    print(n,faces,h,runs[:,0].sum(),sh,lm,len(li),(runs[:,0].sum(),h[2],h[3],h[4])==(faces,sh,lm,len(li)))
    print('  owned box/lamp/light',[(int((x>0).sum()),len(x)) for x in v], 'max id',max(int(x.max()) if len(x) else 0 for x in [own]+v))
    for b in tris:
        if tris[b]: print('  ',b,'tris',tris[b],'bbox',box[b],'\n   shells',S[v[0]==b].tolist(),'\n   lamps',L[v[1]==b].tolist(),'\n   lights',li[v[2]==b].tolist(),rows[b-1][5:15])
print(at,len(o))
