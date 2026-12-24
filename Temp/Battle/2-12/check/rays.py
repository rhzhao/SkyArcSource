# Which boxes do the level test rays of demolition.rs meet?
import zlib,struct,csv
R='/Volumes/SkyArcStorage/Workspace/SkyArcBattle/2-12/'
P=['atlas150/01','atlas150/02','atlas152/03','atlas152/04','atlas150/05','atlas152/06','atlas150/07','atlas154/08']
box=[]
for n in P:
    raw=zlib.decompress(open(R+f'graphics/assets/{n}.z','rb').read())
    F,V,I=struct.unpack_from('<3I',raw,8);p=20
    for _ in range(F):
        k=raw[p];m=raw[p+2];p+=6+12*k+(12 if 24<=m<=27 else 0)
    c=struct.unpack_from('<I',raw,p)[0];p+=4
    box+=[(n,)+struct.unpack_from('<12f',raw,p+48*i) for i in range(c)]
raw=zlib.decompress(open(R+'graphics/assets/atlas152/fused.z','rb').read());p=0
for size in (44,4):
    c=struct.unpack_from('<I',raw,p)[0];p+=4+size*c
for kind in('base','screen'):
    c=struct.unpack_from('<I',raw,p)[0];p+=4
    box+=[(kind,)+struct.unpack_from('<12f',raw,p+48*i) for i in range(c)];p+=48*c
print(len(box),'boxes')
reg={int(r['id']):r for r in csv.DictReader(open(R+'crates/sky-world/src/battle/registry/registry.csv'))}
def ray(o,e):
    d=[b-a for a,b in zip(o,e)];L=sum(v*v for v in d)**.5;d=[v/L for v in d];out=[]
    for b in box:
        n,x,y,z,w,h,q,a,s=b[:9]
        f=lambda v:(v[0]*a+v[2]*s,v[1],v[2]*a-v[0]*s)
        O=f((o[0]-x,o[1]-y,o[2]-z));D=f(d);lo,hi=-9e9,9e9
        for k,E in enumerate((w,h,q)):
            t=D[k] if abs(D[k])>1e-6 else 1e-6
            u,v=(-E-O[k])/t,(E-O[k])/t;lo=max(lo,min(u,v));hi=min(hi,max(u,v))
        if .58<lo<=hi and lo<L: out.append((round(lo,1),n,[round(v,2) for v in b[1:7]]))
    return sorted(out)
for i,y in((29,28.),(74,60.)):
    r=reg[i];g=lambda k:float(r[k]);l=g('hx')+6
    for Y in(y,g('base')+1):
        print(i,Y,ray((g('x')+g('ax')*l,Y,g('z')+g('az')*l),(g('x')-g('ax')*l,Y,g('z')-g('az')*l)))
