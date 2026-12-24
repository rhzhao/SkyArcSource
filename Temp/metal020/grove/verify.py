import math,random,hashlib,pathlib,json,sys
r=random.Random(20261218)
BATCH=64
runs=0
for count in list(range(0,259))+[511,512,513,1011,16212,16384]:
    for case in range(45):
        flags=[r.random()<.47 for _ in range((count+BATCH-1)//BATCH)] if case else []
        output=[]
        start=0
        for i,skip in enumerate(flags):
            if skip:
                first=i*BATCH
                output.extend(range(start,first))
                start=first+BATCH
        output.extend(range(start,count))
        expected=[i for i in range(count) if not flags or not flags[i//BATCH]]
        assert output==expected
        runs+=1
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def unit(a):
    d=math.sqrt(dot(a,a))
    return tuple(x/d for x in a)
def cross(a,b):return a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]
def normal():return unit(tuple(r.uniform(-1,1) for _ in range(3)))
def checks(axis,b,ext):
    return dot(axis,b),dot(tuple(map(abs,axis)),ext)
outside_cam=outside_sun=0
emitted=0
for trial in range(540):
    off=tuple(r.uniform(-20000,20000) for _ in range(3))
    weather=r.choice([0,1,2,3,4,5,255])
    flex=.4*(1.+.66*weather)
    verts=[]
    roots=[]
    for i in range(1+trial%64):
        root=tuple(x+r.uniform(-164,164) for x in off)
        h=r.uniform(.75,32.)
        rad=r.uniform(.1,1.4)*h*1.2
        roots.append((root,h,rad))
        for kind in range(4):
            a=r.random()*2*math.pi
            c,s=math.cos(a),math.sin(a)
            side=-1 if kind==2 else 1
            t=r.random()*2*math.pi
            wave=math.sin(r.random()*2*math.pi)
            wind=(math.sin(t)+.37*wave)*(1.+weather*.66)
            for x,y in [(-1,0),(1,0),(1,1),(-1,1)]:
                tip=y
                if kind==0:
                    dx,dy,dz=c*x*rad,h*y,s*x*rad
                elif kind==1:
                    tip=.625 if h>=4. else .49
                    dx,dy,dz=(c*x-s*(2*y-1))*rad,h*tip,(s*x+c*(2*y-1))*rad
                else:
                    tip=.21+.79*y
                    dx=(.5*c-side*.866*s)*x*rad*.89+c*side*tip*rad*.14
                    dy=tip*h*.92
                    dz=(.5*s+side*.866*c)*x*rad*.89+s*side*tip*rad*.14
                if kind<2:
                    verts.append((False,(root[0]+dx,root[1]+dy,root[2]+dz)))
                swing=wind*min(.28,h*.023)*tip*tip
                verts.append((True,(root[0]+dx+swing,root[1]+dy,root[2]+dz+swing*(.23+.11*wave))))
    lo=[min(p[j]-(1.5*rad if j!=1 else 0.) for p,h,rad in roots) for j in range(3)]
    hi=[max(p[j]+(1.5*rad if j!=1 else h) for p,h,rad in roots) for j in range(3)]
    b=tuple((x+y)*.5 for x,y in zip(lo,hi))
    ext=tuple((y-x)*.5+2 for x,y in zip(lo,hi))
    cam_ext=ext[0]+flex,ext[1],ext[2]+flex*.35
    n=normal()
    c,e=checks(n,b,cam_ext)
    threshold=c+e+r.uniform(-20,20)
    skip_cam=c+e<threshold
    outside_cam+=skip_cam
    sun=normal()
    right=unit(cross(sun,(0,1,0)))
    up=cross(right,sun)
    axes=[right,up,sun]
    mid=[round((dot(a,b)+r.uniform(-1200,1200))/12.)*12 for a in axes]
    limits=[768,768,2048]
    skip_sun=any(abs(dot(a,b)-m)>lim+checks(a,b,ext)[1] for a,m,lim in zip(axes,mid,limits))
    outside_sun+=skip_sun
    for iscam,p in verts:
        e=cam_ext if iscam else ext
        assert all(abs(p[k]-b[k])<=e[k] for k in range(3))
        if iscam and skip_cam: assert dot(n,p)<threshold
        if not iscam and skip_sun: assert any(abs(dot(a,p)-m)>lim for a,m,lim in zip(axes,mid,limits))
        emitted+=1
print(json.dumps(dict(seed=20261218,run_cases=runs,batches=540,vertex_cases=emitted,cam_rejected=outside_cam,sun_rejected=outside_sun,errors=0),sort_keys=True))
