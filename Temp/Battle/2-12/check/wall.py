# Shoot from 30 m outside through points of the 2-13 scar at the drawn triangles.
# gap = metres the real first surface lies in front of (+) or behind (-) the scar plane.
import zlib,struct,csv,math
R='/Volumes/SkyArcStorage/Workspace/SkyArcBattle/2-13/'
own=zlib.decompress(open(R+'crates/sky-world/src/battle/registry/owners.bin','rb').read());o=8
def u(n):
    global o
    v=struct.unpack_from('<%dI'%n,own,o);o+=4*n;return v
reg={int(r['id']):r for r in csv.DictReader(open(R+'crates/sky-world/src/battle/registry/registry.csv'))}
W={29,74,14,59,253,1572,1573,1574}
P=['atlas150/01','atlas150/02','atlas152/03','atlas152/04','atlas150/05','atlas152/06','atlas150/07','atlas154/08']
T={i:[] for i in W}
for n in P:
    raw=zlib.decompress(open(R+f'graphics/assets/{n}.z','rb').read())
    nf,nr,nb,nl,na=u(5);runs=[u(2) for _ in range(nr)];u(nb);u(nl);u(na)
    p=20
    for c,i in runs:
        for _ in range(c):
            k=raw[p];m=raw[p+2]
            if i in W:
                q=struct.unpack_from('<%df'%(3*k),raw,p+6);q=[q[3*j:3*j+3] for j in range(k)]
                T[i].append(q[:3])
                if k==4:T[i].append([q[0],q[2],q[3]])
            p+=6+12*k+(12 if 24<=m<=27 else 0)
def scar(i,side,dmg):
    r=reg[i];g=lambda k:float(r[k]);hx,H,hz=g('hx'),g('height'),g('hz');hy=H/2
    X=(g('ax'),0,g('az'));Z=(-g('az'),0,g('ax'))
    N,re,ha=[(Z,hz,hx),(X,hx,hz),(tuple(-v for v in Z),hz,hx),(tuple(-v for v in X),hx,hz)][side]
    A=(N[2],0,-N[0]);rad=min(.72+4.5*math.sqrt(dmg),.74*ha,.52*hy)
    C=(g('x')+N[0]*(re+.1),g('base')+hy,g('z')+N[2]*(re+.1));out=[]
    tr=[]
    for q in T[i]:
        d=[[sum((v[j]-C[j])*a[j] for j in range(3)) for a in (A,(0,1,0),N)] for v in q];tr.append(d)
    for s,t in[(0,0),(.5,0),(-.5,0),(0,.5),(0,-.5)]:
        s*=rad;t*=rad;best=None
        for a,b,c in tr:
            den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
            if abs(den)<1e-9:continue
            l=((b[1]-c[1])*(s-c[0])+(c[0]-b[0])*(t-c[1]))/den;m=((c[1]-a[1])*(s-c[0])+(a[0]-c[0])*(t-c[1]))/den
            if l>=0 and m>=0 and l+m<=1:
                d=l*a[2]+m*b[2]+(1-l-m)*c[2]
                if best is None or d>best:best=d
        out.append(None if best is None else round(best,2))
    return round(rad,2),out
for i in sorted(W):
    for s in range(4): print(i,'side',s,'radius,gap at centre/left/right/up/down',*scar(i,s,.35 if i<1572 else 1.))
