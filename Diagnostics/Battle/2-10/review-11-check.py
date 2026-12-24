# Offline copy of flame_visibility's box test (no terrain) on the shipped packs.
import zlib,struct,csv,math,collections
R='/Volumes/SkyArcStorage/Workspace/SkyArcBattle/2-11/'
O='/Volumes/SkyArcStorage/Workspace/SkyArcBattle/2-6/crates/sky-world/src/battle/registry/'
own=zlib.decompress(open(O+'owners.bin','rb').read());o=8
def u(n):
    global o
    v=struct.unpack_from('<%dI'%n,own,o);o+=4*n;return v
reg={int(r['id']):r for r in csv.DictReader(open(O+'registry.csv')) if r['state']!='retired'}
boxes=collections.defaultdict(list);faces=collections.defaultdict(list)
for n in ['atlas150/01','atlas150/02','atlas152/03','atlas152/04','atlas150/05','atlas152/06','atlas150/07','atlas154/08']:
    raw=zlib.decompress(open(R+f'graphics/assets/{n}.z','rb').read())
    nf,nr,nb,nl,na=u(5);ids=[]
    for _ in range(nr):
        c,i=u(2);ids+=[i]*c
    bo=u(nb);u(nl);u(na);F=struct.unpack_from('<I',raw,8)[0];assert F==nf;p=20
    for f in range(F):
        k,det,m=raw[p],raw[p+1],raw[p+2];q=struct.unpack_from('<%df'%(3*k),raw,p+6);p+=6+12*k+(12 if 24<=m<=27 else 0)
        if ids[f] and det==0:faces[ids[f]].append((m,[q[i:i+3] for i in range(0,3*k,3)]))
    c=struct.unpack_from('<I',raw,p)[0];p+=4
    for i in range(c):boxes[bo[i]].append(struct.unpack_from('<12f',raw,p+48*i))
def hit(a,b,bx):   # city_query: entry distance or inf
    d=[y-x for x,y in zip(a,b)];L=math.hypot(*d);d=[v/L for v in d]
    x,y,z,w,h,q,ax,az=bx[:8];f=lambda v:(v[0]*ax+v[2]*az,v[1],v[2]*ax-v[0]*az)
    Q=f((a[0]-x,a[1]-y,a[2]-z));D=f(d);lo,hi=-9e9,9e9
    for k,E in enumerate((w,h,q)):
        t=D[k] if abs(D[k])>1e-6 else 1e-6;s,e=(-E-Q[k])/t,(E-Q[k])/t;lo=max(lo,min(s,e));hi=min(hi,max(s,e))
    return lo if lo>.58 and lo<=hi else 9e9
def inside(p,bx,m=.08):
    x,y,z,w,h,q,ax,az=bx[:8];a,b=p[0]-x,p[2]-z
    return min(w-abs(a*ax+b*az),h-abs(p[1]-y),q-abs(b*ax-a*az))
def why(p,l,bs):
    lim=math.dist(p,l)-.58
    if any(hit(p,l,b)<lim for b in bs):return 'forward'
    if any(hit(l,p,b)<lim for b in bs):return 'reverse only'
    if any(inside([(x+y)/2 for x,y in zip(p,l)],b)>.08 for b in bs):return 'midpoint'
    return 'lit'
def study(ids):
    A=collections.Counter();deep=[]
    for i in ids:
        r=reg[i];c=(float(r['x']),float(r['z']))
        for m,q in faces[i]:
            a=[q[1][k]-q[0][k] for k in range(3)];b=[q[2][k]-q[0][k] for k in range(3)]
            n=[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];S=math.hypot(*n)
            if S<4 or abs(n[1])>.3*S:continue
            n=[v/S for v in n];p=[sum(v[k] for v in q)/len(q) for k in range(3)]
            if (p[0]-c[0])*n[0]+(p[2]-c[1])*n[2]<0:n=[-v for v in n]
            s=S/2 if len(q)==3 else S
            w=why([p[k]+.12*n[k] for k in range(3)],[p[0]+25*n[0],p[1]+5,p[2]+25*n[2]],boxes[i]);A[w]+=s
            if w=='reverse only':deep.append((max(inside(p,b) for b in boxes[i]),s))
    T=sum(A.values());return {k:f'{100*v/T:.1f}%' for k,v in A.items()},round(T),deep
have=[i for i in reg if boxes[i]]
print('buildings',len(reg),'with boxes',len(have))
s,T,deep=study(have);print('all walls, light 25 m straight in front, own boxes only',s,'m2',T)
for lim in(1,1.5,2,3,5):print('  recess <=',lim,'m:',f'{100*sum(a for d,a in deep if d<=lim)/sum(a for d,a in deep):.0f}% of the reverse-only area')
for i in(29,74):print(i,study([i])[:2],'boxes y',[(round(b[1]-b[4],1),round(b[1]+b[4],1)) for b in boxes[i]],'base',reg[i]['base'],'height',reg[i]['height'])
gap={i:min(b[1]-b[4] for b in boxes[i])-float(reg[i]['base']) for i in have}
for g in(1,2,3,5,8):print('lowest box starts more than',g,'m above base:',sum(v>g for v in gap.values()))
def across(i,y,k):
    r=reg[i];g=lambda c:float(r[c]);h=g('hx' if k==0 else 'hz')+6;d=(g('ax'),g('az')) if k==0 else (-g('az'),g('ax'))
    P=lambda s,e:(g('x')+s*d[0]*h,g('base')+e,g('z')+s*d[1]*h);return why(P(-1,1),P(1,y),boxes[i])
for y in(3,8):
    for k in(0,1):
        c=collections.Counter(across(i,y,k) for i in have);print('street to light',y,'m high on the far side, axis',k,dict(c),'| 29:',across(29,y,k),'| 74:',across(74,y,k))
print('--- suggested rule')
def seg(p,l,bx,drop):  # clip the segment to the box, depth of the chord's middle
    x,y,z,w,h,q,ax,az=bx[:8]
    if drop is not None and 0<y-h-drop<=12:
        top=y+h;y=(top+drop)/2;h=(top-drop)/2
    f=lambda v:((v[0]-x)*ax+(v[2]-z)*az,v[1]-y,(v[2]-z)*ax-(v[0]-x)*az)
    a,b=f(p),f(l);lo,hi=0.,1.
    for k,E in enumerate((w,h,q)):
        d=b[k]-a[k];d=d if abs(d)>1e-6 else 1e-6;s,e=(-E-a[k])/d,(E-a[k])/d;lo=max(lo,min(s,e));hi=min(hi,max(s,e))
    if lo>=hi:return None
    c=[a[k]+(b[k]-a[k])*(lo+hi)/2 for k in range(3)];L=math.dist(p,l)
    return min(w-abs(c[0]),h-abs(c[1]),q-abs(c[2])),lo*L<=.58 or (1-hi)*L<=.58
def new(p,l,bs,T,drop=None):
    for b in bs:
        r=seg(p,l,b,drop)
        if r and r[0]>(T if r[1] else .02):return 'dark'
    return 'lit'
import sys
def walls(T):
    A=collections.Counter()
    for i in have:
        r=reg[i];c=(float(r['x']),float(r['z']))
        for m,q in faces[i]:
            a=[q[1][k]-q[0][k] for k in range(3)];b=[q[2][k]-q[0][k] for k in range(3)]
            n=[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];S=math.hypot(*n)
            if S<4 or abs(n[1])>.3*S:continue
            n=[v/S for v in n];p=[sum(v[k] for v in q)/len(q) for k in range(3)]
            if (p[0]-c[0])*n[0]+(p[2]-c[1])*n[2]<0:n=[-v for v in n]
            A[new([p[k]+.12*n[k] for k in range(3)],[p[0]+25*n[0],p[1]+5,p[2]+25*n[2]],boxes[i],T)]+=S/2 if len(q)==3 else S
    return f"{100*A['lit']/sum(A.values()):.1f}%"
def back(T):   # receiver on the surface of its own box, light 25 m behind the building
    c=collections.Counter()
    for i in have:
        b=max(boxes[i],key=lambda b:b[3]*b[4]*b[5]);x,y,z,w,h,q,ax,az=b[:8]
        c[new((x+ax*(w-.05),y,z+az*(w-.05)),(x-ax*(w+25),y,z-az*(w+25)),[b],T)]+=1
    return dict(c)
for T in(1.,1.5,2.5):print('T',T,'walls lit',walls(T),'| far side of own box',back(T))
c=collections.Counter()
for i in have:
    r=reg[i];g=lambda k:float(r[k]);h=g('hx')+6;P=lambda s,e:(g('x')+s*g('ax')*h,g('base')+e,g('z')+s*g('az')*h)
    c[new(P(-1,1),P(1,3),boxes[i],1.5,g('base'))]+=1
    if i in(29,74):print(i,'street level with the box extended to the ground:',new(P(-1,1),P(1,3),boxes[i],1.5,g('base')))
print('street level, all:',dict(c))
