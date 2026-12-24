# Offline check of the shipped packs against owners.bin for 29 and 74.
import zlib, struct, sys, csv, math, collections
R='/Volumes/SkyArcStorage/Workspace/SkyArcBattle/2-12/'
own=zlib.decompress(open(R+'crates/sky-world/src/battle/registry/owners.bin','rb').read())
assert own[:8]==b'OWNER237'; o=8
def u(n):
    global o
    v=struct.unpack_from('<%dI'%n,own,o); o+=4*n; return v
reg={int(r['id']):r for r in csv.DictReader(open(R+'crates/sky-world/src/battle/registry/registry.csv'))}
P=[('atlas150','01'),('atlas150','02'),('atlas152','03'),('atlas152','04'),('atlas150','05'),('atlas152','06'),('atlas150','07'),('atlas154','08')]
total=0; owned=0
for d,n in P:
    raw=zlib.decompress(open(R+f'graphics/assets/{d}/{n}.z','rb').read())
    lights=open(R+f'graphics/assets/{d}/{n}.lights','rb').read()
    nf,nr,nb,nl,na=u(5)
    runs=[u(2) for _ in range(nr)]
    bo=u(nb); lo=u(nl); ao=u(na)
    F,V,I=struct.unpack_from('<3I',raw,8); p=20
    assert F==nf and sum(r[0] for r in runs)==nf, (n,F,nf)
    ids=[]
    for c,i in runs: ids+= [i]*c
    total+=I//3
    faces=collections.defaultdict(list); cur=None; breaks=collections.Counter()
    for f in range(F):
        k=raw[p]; det=raw[p+1]; mat=raw[p+2]; p+=6
        if ids[f] in (29,74): faces[ids[f]].append((det,mat,struct.unpack_from('<%df'%(3*k),raw,p)))
        if ids[f]: owned+=k-2
        p+=12*k
        if 24<=mat<=27: p+=12
    def slab(sz):
        global p
        c=struct.unpack_from('<I',raw,p)[0]; p+=4
        r=[struct.unpack_from('<%df'%sz,raw,p+4*sz*i) for i in range(c)]; p+=4*sz*c
        return r
    shells=slab(12); lamps=slab(4); trees=slab(9)
    assert p==len(raw) and len(shells)==nb and len(lamps)==nl and len(lights)//16==na
    print(n,'tris',I//3,'vertices',V,'runs',nr,'boxes',nb,'lamps',nl,'owned',sum(x>0 for x in lo),'beacons',na,'owned',sum(x>0 for x in ao))
    for b,fs in faces.items():
        r=reg[b]; cx,cz,ax,az=[float(r[k]) for k in('x','z','ax','az')]
        m=[0,0];ylo,yhi=9e9,-9e9; tri=0
        for det,mat,q in fs:
            tri+=len(q)//3-2
            for i in range(0,len(q),3):
                x,y,z=q[i]-cx,q[i+1],q[i+2]-cz
                m[0]=max(m[0],abs(x*ax+z*az)); m[1]=max(m[1],abs(-x*az+z*ax)); ylo=min(ylo,y); yhi=max(yhi,y)
        print('  ',b,'faces',len(fs),'tris',tri,'details',collections.Counter(f[0] for f in fs),'reach',[round(v,2) for v in m],'y',round(ylo,2),round(yhi,2),'registry',r['hx'],r['hz'],r['reach_x'],r['reach_z'],r['base'],r['height'])
        for i,s in enumerate(shells):
            if bo[i]==b: print('    box',[round(v,2) for v in s])
        print('    lamps',[lamps[i] for i in range(nl) if lo[i]==b],'beacons',[struct.unpack_from('<4f',lights,16*i) for i in range(na) if ao[i]==b])
    print('   shell tints w',collections.Counter(s[11] for s in shells))
assert o==len(own)
print('total tris',total,'owned',owned,'MB of u32',owned*12/1e6)
