"""Parcel-bound buildings. The random sequence is local to each plot to keep revisions stable."""
from mesh import *
from shapely.affinity import scale
from shapely.ops import split

BRICK='714138 875741 824c3d 99624b 653b32 88543f 723f3a a87c64 64443c b48c6d 855041 71524b'.split()
PLASTER='c88850 d9904e d6b579 e8c78a d5a061 bf6046 ab654d ddb589 dab792 b38067 d58b61 e3c7a2'.split()
COPPER='426f69 507770 597b73 4b6a64'.split()
SLATE='49505b 5f6467 464e59 343942 555457 595557 665d56'.split()
TILE='844e40 885241 925f4b 814337 986756 723e34 71524a 966351'.split()
GLASS='416776 547781 496572 365562 587888 48687c 4b7c86'.split()
LIME='e4dac9'
IRON='495258'
# Base finish, floor limits, facade style, percent of sloped roofs.
PROFILES={
 'north':('d7cbbc dbc5ad c2b3a2 bab8ae c5c2b6 9c5941 995541',4,7,56,40),
 'east':('e7dbc6 b1afa3 bd9970 b28f6c d6ccb9 c1a780 c1beb4',3,5,57,55),
 'west':('a56550 b58a73 c1ad9a c59566 d7bf9f af7659',3,5,56,62),
 'south':('b37357 d7ae7a b67354 d3bb97 c5ae8d c69978',4,7,56,56),
 'nova':('d6d5c9 e1d6ca b2b5af e8e0d2 9a9d9e a4b4b1',5,8,57,12),
 'mixed':('b47b56 b46241 b5afa9 d5c7ad b29986 8f938f',6,12,56,9),
 'education':('93513c b55b40 aa4b35 92533e bf835a bfad8b',3,6,58,52),
 'port':('808d8d 758a90 968775 a48c71 adada4 746963 965742',1,3,58,82),
}

def roof(m,g,eave,rise,wall,finish,hip=.0,steps=False):
    # Split a pitched roof at the local ridge. Clip both planes to the *actual*
    # footprint, including the corner houses on diagonal streets.
    x,z,w,d,ang=basis(g);q=at(x,z,ang)
    u,v=cos(ang),sin(ang)
    def top(p):
        X,Z=p[0]-x,p[1]-z
        up=max(0.,1-abs(u*X+v*Z)*2/w)
        if hip:up=min(up,max(0.,(d/2-abs(u*Z-v*X))/hip))
        return eave+rise*up
    ring=contour(g)
    rectilinear=len(ring)==4 and g.area>.998*w*d
    if rectilinear:
        for t in [-1,1]:
            a,b=q(w*t/2,-d/2,eave),q(w*t/2,d/2,eave)
            c,e=q(0,d/2-hip,eave+rise),q(0,-d/2+hip,eave+rise)
            m.face([a,b,c,e],finish,60,0)
            m.face([q(-w/2,t*d/2,eave),q(w/2,t*d/2,eave),q(0,t*(d/2-hip),eave+rise)],
                finish if hip else wall,60 if hip else 0)
            if not hip:
                for l in [-1,1]:
                    m.beam(q(l*w*.51,t*d*.5,eave),q(0,t*d*.5,eave+rise),.23,.24,LIME,lod=1)
                if steps:
                    for i in range(3):
                        a1=(.45-i*.145)*w
                        y=eave+rise*i/3
                        cx,_,cz=q(0,t*d/2,y)
                        m.box(cx,cz,y,2*a1,.33,rise/3+.25,wall,0,ang,1)
                        m.box(cx,cz,y+rise/3+.22,2*a1+.2,.45,.18,LIME,0,ang,1)
                # Upper loft light and a projecting winch beam.
                cx,_,cz=q(0,t*(d*.5+.18),0)
                m.box(cx,cz,eave+.42,1.14,.27,1.28,IRON,0,ang,1)
                m.beam(q(0,t*d*.5,eave+rise*.87),q(0,t*(d*.5+1),eave+rise*.87),.16,.22,'38322a')
        return
    # The clipped plots have no straight gable. Interpolate ridge crossings
    # explicitly so the roof ends touch the outer wall at every vertex.
    cut=LineString([(x+v*d,z-u*d),(x-v*d,z+u*d)])
    hip=0
    for part in split(g,cut).geoms:
        if part.area<.01:continue
        for t in tiles(part):m.face([lift(p,top(p)) for p in t[::-1]],finish,60)
        for a,b in pairs(contour(part)):
            if abs(u*(a[0]-x)+v*(a[1]-z))+abs(u*(b[0]-x)+v*(b[1]-z))<.01:continue
            if max(top(a),top(b))>eave+.01:m.face([lift(a,eave),lift(a,top(a)),lift(b,top(b)),lift(b,eave)],wall)

def town(m,g,r,north,levels=None):
    x,z,w,d,ang=basis(g)
    lo,y=m.range(g);q=at(x,z,ang)
    wall=r.choice(BRICK if north else PLASTER)
    levels=levels or r.choice([3,3,4,4,4,5] if north else [3,3,3,4,4,4])
    e=y+levels*3.32
    h=min(w*.63,5.9) if north else min(w*.34,4.6)
    col=r.choice((TILE+SLATE)if north else (SLATE+COPPER+TILE[:2]))
    m.prism(g,lo,y+.36,'807464',48,cap=False)
    m.prism(g,y+.34,e,wall,54 if north else 55,cap=False)
    m.prism(g.buffer(.16,join_style=2),e-.33,e,LIME,0,lod=2,cap=False)
    stepped=north and r.random()<.42
    roof(m,g,e,h,wall,col,0 if north else min(3.8,d*.24),stepped)
    if north: m.nora_roofs.append((g,e,h,wall,col,stepped))
    if g.area>.89*w*d:
        cx,_,cz=q(.16*w,.21*d,0)
        m.box(cx,cz,e+h*.36,1.03,.84,h*.6+1.28,'845349',0,ang,1)
        m.box(cx,cz,e+h*.96+1.25,1.18,.99,.24,'b5a48b',0,ang,1)
        for direction in [-1,1]:
            # Painted door, limestone lintel, shop awning.
            cx,_,cz=q(-w*.19,d*.5*direction,0)
            m.box(cx,cz,y,1.46,.38,2.76,r.choice(['293d40','573429','36443b']),0,ang,1)
            m.box(cx,cz,y+2.7,1.86,.53,.27,LIME,0,ang,1)
            if r.random()<.46:
                cx,_,cz=q(.17*w,d*.5*direction,0)
                m.box(cx,cz,y+2.86,w*.46,1.7,.18,r.choice(['a14e35','385e56','cec0a4']),0,ang,1)
    m.shell(g,y,e+.3*h,wall,3)

def neighbourhood(m,g,r,zone):
    palette,low,high,style,chance=PROFILES[zone]
    wall=r.choice(palette.split());levels=r.randint(low,high)
    lo,y=m.range(g)
    x,z,w,d,ang=basis(g);q=at(x,z,ang)
    e=y+levels*(5.4 if zone=='port' else 3.36)+.52
    slope=r.randrange(100)<chance and g.area>.7*w*d and w>5
    # Raised stone base, ground-floor shopfronts and a cap in contrasting material.
    m.prism(g,lo,y+.64,'85817a',48,cap=False)
    m.prism(g,y+.62,e,wall,style,roof=r.choice(SLATE),cap=not slope)
    m.shell(g,y,e,wall,4)
    m.prism(g.buffer(.18,join_style=2),e-.45,e+.1,'c9c6bb',0,lod=2,cap=False)
    if slope:
        roof(m,g,e,min(5.9,w*.19),wall,r.choice(SLATE+TILE[:3]),min(d/4,3.5) if zone!='port' else 0)
    elif w>7:
        annex=scale(g,.43,.36,origin='centroid')
        m.prism(annex,e,e+r.uniform(1.4,2.36),'888984',33,'a4a7a1',lod=2)
        if g.area>.94*w*d:
            for a in (-1,1):
                cx,_,cz=q(w*.32,a*d*.23,0)
                m.box(cx,cz,e+.09,w*.16,d*.24,.38,'404954',0,ang,1)
    if zone!='port' and g.area>.96*w*d:
        m.extrusion(rect(x,z,w+.21,d+.21,ang),y+3.2,y+3.52,'d6ccb6',0,lod=1,cap=False)
        for s in (-1,1):
            cx,_,cz=q(s*w*.5,0,0)
            if zone in ('east','south','north','nova','west'):
                for f in range(1,levels):
                    m.box(cx,cz,y+f*3.35,2.58,min(d*.56,10),.29,'decfb8',0,ang,1)
                    tx,_,tz=q(s*(w/2+1.15),0,0)
                    m.box(tx,tz,y+f*3.35+.24,.14,min(d*.56,10),.89,'677c80',33,ang,1)
            else:
                m.box(cx,cz,y+.4,.66,d*.35,2.85,'375865',49,ang,1)
                m.box(cx,cz,y+3.36,2.94,d*.37,.28,'5c6463',33,ang,1)

def business(m,lots):
    for j,o in enumerate(lots):
        pl=G(o['podium']);tower=G(o['upper']);lo,y=m.range(pl)
        cap=y+20.4;top=cap+4.06*(o['storeys']-5)
        wall=['aea89c','c8b39f','cec9ba','aaa8a1','d5ccb9','b89e82','c5baab','c2c8c5','9fa7a8'][j]
        metal=['d0d4d0','bf9469','8c9b9f','d4d3ca','4a6066','a37b54','78959a','bec6c4','d4bf98'][j]
        glazing=GLASS[j%len(GLASS)]
        m.prism(pl,lo,cap,wall,57,'7a8180')
        m.shell(pl,y,cap,wall,4)
        for dy in (4.8,19.7):m.prism(pl.buffer(.7,join_style=2),y+dy,y+dy+.74,metal,33,lod=2,cap=False)
        outline=contour(tower)
        m.prism(tower,cap,top,glazing,59,'849193')
        m.shell(tower,cap,top,glazing,5)
        # Vertical fins cast a second rhythm over the finer procedural mullions.
        for a,b in pairs(outline):
            length=hypot(a[0]-b[0],a[1]-b[1]);n=max(1,round(length/[7,12,6,9][j%4]))
            ang=atan2(b[1]-a[1],b[0]-a[0])
            for i in range(n):
                x=a[0]+(b[0]-a[0])*i/n;z=a[1]+(b[1]-a[1])*i/n
                m.box(x,z,cap,.49 if i else 1.24,1.1,top-cap+(2 if j%3==0 else 0),metal,33,ang,2)
        for f in range(4+j%3,o['storeys']-5,4+j%3):
            m.prism(tower.buffer(.48,join_style=2),cap+f*4.06-.38,cap+f*4.06+.32,metal,33,lod=2,cap=False)
        m.prism(tower.buffer(.24,join_style=2),top-.63,top+1.1,metal,33,cap=False)
        core=scale(tower,.46,.54)
        if o['id']=='S1': core=core.intersection(tower.buffer(-1.2))
        m.prism(core,top,top+3+j%4,IRON,33,'9ca7a4',lod=3)
        for x,z in outline[::max(1,len(outline)//3)]:
            m.beacons.append((x,top+1.2,z,.85))
        if j in (1,3,7):
            x,z=core.centroid.coords[0];m.cyl(x,z,top,.53,14,IRON,33,2,8,.13)
            m.beacons.append((x,top+14,z,1))
def build(m,p):
    from nora import lots
    divide=lots(p)
    m.nora_roofs=[]
    counts={}
    for i,h in enumerate(p['ordinaryBuildings']):
        g=G(h);zone=h['zone'];r=random.Random(23187+i)
        if zone=='heritage':
            north=m.north(g.centroid)
            for sub in divide(g) if north else [g]: town(m,sub,r,north)
            zone='Nora' if north else 'Sora'
        else:neighbourhood(m,g,r,zone)
        counts[zone]=1+counts.get(zone,0)
    business(m,p['lots'])
    print(counts,flush=True)
