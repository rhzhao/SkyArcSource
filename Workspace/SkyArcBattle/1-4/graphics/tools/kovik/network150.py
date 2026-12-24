"""R01, R23, R25, R26. Retain the surveyed nodes, re-section the right of way.
The 127 parcels and plaza routines inform the difference between a sidewalk
and a private entry. For the arch profiles and paired wing walls see
https://prague.eu/en/objevujte/charles-bridge-karluv-most/
https://historicengland.org.uk/listing/the-list/list-entry/1044779
The seven spans, height of the bore and stationing come from the Kovik map.
"""
from mesh import *
from shapely.ops import substring, nearest_points
import revision148 as r
from register150 import registry
tr = r.tr
p = r.prev
Frame = r.docks.Frame
stone, cap, iron = '998976', 'd9c9ae', '37434a'


def road(m, g, width=7):
    # Defer the intersections until we know every approach on this sheet.
    for line in parts(g):
        if line.length > 1:
            m.__dict__.setdefault('avenues', []).append((line, width))


def finish(m):
    from heritage150 import _drape
    ways = sorted(getattr(m, 'avenues', []), key=lambda row: -row[1])
    if not ways:
        return
    kerbs, filled = [], Polygon()
    for j, (line, w) in enumerate(ways):
        half = w / 2
        deck = line.buffer(half, cap_style=2, join_style=2, mitre_limit=1.4)
        walk = line.buffer(half+1.56, cap_style=2, join_style=2, mitre_limit=1.5)
        # End the minor street paint before the main road. A solid junction
        # slab below both ribbons fills wedge-shaped turning mouths.
        for part in parts(line.difference(filled)):
            if part.length < .12:
                continue
            rows = tr.frame(m, part, 2.5)
            tr.strip(m, rows, -half, half, '000000', 24 if w>12 else 25 if w>=9 else 26,
                     0, True, .28+.001*(j%7), True)
        filled = filled.union(deck)
        kerbs.append(walk)
    _drape(m, filled, '666664', .245)
    lots = sh.union_all(registry(m).footprints)
    # Drop line and point contacts at shared ends. Snap every boolean to
    # the same millimetre grid before draping onto the sloping bed.
    sidewalk = sh.union_all(kerbs, grid_size=.001).difference(filled, grid_size=.001).buffer(0)
    sidewalk = sidewalk.difference(lots, grid_size=.001).buffer(0)
    border = filled.buffer(.22, quad_segs=2)
    lip = sidewalk.intersection(border, grid_size=.001).buffer(0)
    _drape(m, sidewalk.difference(border, grid_size=.001).buffer(0), 'bfb6a6', .307)
    _drape(m, lip, 'd3c8b3', .322)
    # Exclude both corner ramps and every known arrival from the lamp line.
    entries = [Point(o['curb']) for o in registry(m).rows if o['curb'] is not None]
    entrances = sh.union_all(entries).buffer(2.2)
    sh.prepare(sidewalk)
    installed = []
    for i,(line,w) in enumerate(ways):
        if w<7:
            continue
        for s in np.arange(19.,line.length-10.,32.):
            a,b = line.interpolate(s),line.interpolate(s+1)
            for side in (1,-1):
                if w<11 and (int(s//32)+side//2)%2: continue
                x,z = at(a.x,a.y,atan2(b.y-a.y,b.x-a.x))(0,side*(w/2+.6),0)[::2]
                q=Point(x,z)
                if not sidewalk.contains(q) or q.intersects(entrances) or any(q.distance(t)<16 for t in installed):
                    continue
                if any(k!=i and q.distance(t)<width/2+4 for k,(t,width) in enumerate(ways)):continue
                installed.append(q)
                y=m.ground(x,z)+.32
                m.cyl(x,z,y-.09,.18,.43,iron,33,1,8)
                m.lamp(x,z,y)


def balustrade(m, rows, offset, masonry=False):
    for side in (-offset, offset):
        for a,b in zip(rows,rows[1:]):
            if masonry:
                m.beam(tr.pt(a,side,.39),tr.pt(b,side,.39),.47,.78,stone,48,0)
                m.beam(tr.pt(a,side,.84),tr.pt(b,side,.84),.59,.14,cap,48,0)
            else:
                for h in (.24,.62,1.09):
                    m.beam(tr.pt(a,side,h),tr.pt(b,side,h),.09,.09,iron,33,1)
        for row in rows[::2]:
            x,y,z=tr.pt(row,side)
            if masonry:
                m.box(x,z,y,.63,.63,1.07,'b6a287',48,lod=1)
                m.box(x,z,y+1.07,.74,.74,.11,cap,48,lod=1)
            else:
                m.box(x,z,y-.04,.11,.11,1.2,iron,33,lod=1)


def roman(m, route, houses):
    u,v=r.oldbridge.coords
    L=r.oldbridge.length
    f=Frame(m,*u,atan2(v[1]-u[1],v[0]-u[0]))
    def top(s):
        return 22.66+5.85*max(0,sin(pi*s/L))**1.4
    rows=tr.frame(m,r.oldbridge,1.85,lambda x,z,s,total:top(s))
    tr.strip(m,rows,-5.2,5.2,'ae9a7c',46)
    for side in (-1,1):
        tr.strip(m,rows,side*3.48,side*4.75,'e1d0b4',46,dy=.063)
    tr.deck(m,rows,10.4,col='a7977f',posts=0,deep=.84,rails=False)
    balustrade(m,rows,4.99,True)
    # Larger middle openings keep the springing line above the river.
    piers=[L*t for t in (0,.105,.245,.41,.59,.755,.895,1)]
    for i,s in enumerate(piers):
        y=top(s)-.69
        f.box(s,0,13,3.35,10.4,y-13,stone,48)
        for side in (-1,1):
            nose=Polygon([f.xy(s-1.72,side*5),f.xy(s,side*7.55),f.xy(s+1.72,side*5)])
            m.prism(nose,13,y-.34,'8d826f',48)
            m.prism(nose.buffer(.1,join_style=2),y-.34,y,cap,48)
            if i not in (0,7):
                f.box(s,side*5.02,y,.91,.98,2.16,'b6a28b',48)
                f.box(s,side*5.02,y+2.16,1.08,1.1,.23,cap,48)
                f.drum(s,side*5.02,y+2.39,.22,.64,iron,.17)
                f.drum(s,side*5.02,y+3.03,.25,.47,'f3d8a5',.29)
                f.drum(s,side*5.02,y+3.5,.36,.27,iron,.01)
        if i==7:break
        right=piers[i+1]-1.53
        left=s+1.53
        def underside(k):
            a=pi*k/24
            x=left+(right-left)*(.5-.5*cos(a))
            h=top(x)-1.7-(1-sin(a))*min(6,top(x)-18)
            return x,h
        for k in range(24):
            x,b=underside(k)
            z,c=underside(k+1)
            for d in (-5.17,5.17):
                m.face([f.p(x,d,b),f.p(x,d,top(x)-.75),f.p(z,d,top(z)-.75),f.p(z,d,c)],'aa9378',48)
                f.beam((x,d,b+.09),(z,d,c+.09),.55,(cap,stone,'cbb694')[k%3],0,.68)
            m.face([f.p(x,-5.22,b),f.p(z,-5.22,c),f.p(z,5.22,c),f.p(x,5.22,b)],'75624e')
    # A stone fan tapers to the existing three-metre lane on the old-town end.
    north=next(G(o) for o in r.P['roads'] if o['name']=='诺拉街')
    if Point(north.coords[0]).distance(Point(u))>1:north=sh.reverse(north)
    landing=substring(north,0,36)
    apron=sh.union_all([Point(u).buffer(5.3),landing.buffer(1.64),
                        Polygon([f.xy(0,-5.2),f.xy(0,5.2),f.xy(-21,1.55),f.xy(-21,-1.55)])])
    apron=apron.difference(sh.union_all(houses).buffer(.14))
    m.plane(apron,lambda x,z:22.33+.32*max(0,1-hypot(x-u[0],z-u[1])/18),'b5a38a',46)
    approach=r.curve([v,r.pin(11),(1802,-2394),(1812,-2350)])
    rows=tr.frame(m,approach,2,lambda x,z,s,total:max(m.ground(x,z)+.29,22.66-.4*s/total))
    tr.strip(m,rows,-5.2,5.2,'000000',25,road=True)
    for d in (-5.08,5.08):
        for a,b in zip(rows,rows[1:]):
            m.beam(tr.pt(a,d),tr.pt(b,d),.42,.28,stone)


def arch(m):
    line=G(r.P['bridges'][2])
    rows=tr.frame(m,line,3,lambda x,z,s,total:22.7+3.35*sin(pi*s/total))
    tr.deck(m,rows,17,posts=40,channel=G(r.P['river']),rails=False)
    tr.strip(m,rows,-8.5,8.5,'000000',24,road=True)
    balustrade(m,rows,8.38)
    for side in (-7.75,7.75):
        arc=[tr.pt(row,side,19*sin(pi*row[0]/rows[-1][0])) for row in rows]
        for a,b in zip(arc,arc[1:]):m.beam(a,b,1.15,1.35,'a65338',33,0)
        for i in range(2,len(rows)-2,2):
            m.beam(tr.pt(rows[i],side),arc[i],.18,.18,iron,33,1)
            if side>0 and i%4==0 and arc[i][1]>rows[i][5]+7:
                m.beam(arc[i],tr.pt(rows[i],-side,arc[i][1]-rows[i][5]),.42,.48,'985848',33,1)
            x,y,z=tr.pt(rows[i],side)
            m.box(x,z,y,.59,.59,.65,'a75a3f',33,lod=1)


def west(m):
    line=tr.west_alignment()
    rows=tr.frame(m,line,4,tr.west_grade(m,line))
    tr.deck(m,rows,18.7,posts=0,deep=1.91,rails=False)
    tr.strip(m,rows,-9.35,9.35,'000000',24,road=True)
    balustrade(m,rows,9.22)
    def station(s):
        return min(rows,key=lambda a:abs(a[0]-s))
    for s in (66,132,198,264,330,394,917,981,1045,1109,1173,1237):
        row=station(s)
        for off in (-5.6,5.6):
            x,y,z=tr.pt(row,off,-1.85)
            y0=m.ground(x,z)-.6
            if y-y0<1:continue
            m.cyl(x,z,y0,1.55,y-y0,'918f84',48,0,10,1.95)
            m.cyl(x,z,y-1.3,2.43,1.24,'b1b1a7',48,0,10)
        m.beam(tr.pt(row,-7,-2.33),tr.pt(row,7,-2.33),3.3,1.22,'818683',48,0)
    for s in (510,800):
        row=station(s)
        for side in (-1,1):
            x,y,z=tr.pt(row,side*10.7)
            bottom=m.ground(x,z)-.66
            m.cyl(x,z,bottom,4.6,y-bottom-1,'79786c',48,0,12,3.62)
            for h0,h1,v0,v1,w in ((-2,18,10.7,10.7,3.2),(18,58,10.7,6.1,2.8),(58,71,6.1,6.1,2.5)):
                m.beam(tr.pt(row,side*v0,h0),tr.pt(row,side*v1,h1),w,3.55,'dbd8c9',48,0)
            for j in range(1,12):
                h=24+4*j
                d=max(6.1,10.7-(h-18)*.115)
                for half in [-1,1]:
                    end=station(s+half*j*12.8)
                    m.beam(tr.pt(row,side*d,h),tr.pt(end,side*9.24,.31),.18,.21,'e9e4d7',33,0)
                    x0,y0,z0=tr.pt(end,side*9.24,.12)
                    m.box(x0,z0,y0,.54,.65,.76,iron,33,lod=1)
            x,y,z=tr.pt(row,side*6.1,71)
            m.box(x,z,y-.12,2.8,2.8,.33,'757b82',33)
            m.beacons.append((x,y+.3,z,.6))
        for h,v in [(-2.5,13),(18,10.7),(63,6.1)]:
            m.beam(tr.pt(row,-v,h),tr.pt(row,v,h),3.5,2.1,'b7b7ac',48,0)
    x,y,z=tr.pt(rows[0])
    m.cyl(x,z,m.ground(x,z)-2,17,2+y-m.ground(x,z)+.04,'575858',0,0,48)
    m.cyl(x,z,y+.04,5,.18,'a5a7a2',48,0,32)
    m.cyl(x,z,y+.22,4.65,.08,'688048',0,0,32)
    g=LineString([*p.bypass.coords,(1584.6,-1799.15),(1605.6,-1810.9)])
    rows=tr.frame(m,g,4,lambda x,z,s,L:max(m.ground(x,z)+.4,21.055+1.64*s/L+3.3*sin(pi*s/L)))
    tr.deck(m,rows,18.7,posts=30,deep=1.16,spacing=5,rails=False)
    tr.strip(m,rows,-9.35,9.35,'000000',24,road=True)
    balustrade(m,rows,9.22)


def viaduct(m):
    from port150 import HANDOFF, handoff
    # Use the two approved alignments. The first starts exactly at the
    # freight-yard abutment and ends at the original upper-line datum.
    feeder=substring(p.rail,HANDOFF,p.rail.length)
    ramp=tr.frame(m,feeder,3,lambda x,z,s,L:p.track_level(HANDOFF+s))
    assert np.allclose(tr.pt(ramp[0]),handoff()[1],atol=.002)
    assert np.allclose(tr.pt(ramp[-1]),lift(r.rail.coords[0],r.track_y(0)),atol=.002)
    tr.deck(m,ramp,6.8,posts=37,deep=1.18,rails=False,channel=substring(feeder,0,95))
    tr.tracks(m,ramp,6.8)
    balustrade(m,ramp,3.27)
    for a,b in zip(ramp,ramp[1:]):
        for side in (-2.45,2.45):
            m.beam(tr.pt(a,side,-1.12),tr.pt(b,side,-1.12),.54,.60,'777267',33,1)
    # Stop the visible rails behind a lined, recessed mouth. Survey samples
    # meet the crown 28 m before the end of this alignment.
    end=r.rail.length-40
    portal=end-19
    line=substring(r.rail,0,end)
    rows=tr.frame(m,line,3,lambda x,z,s,L:r.track_y(s))
    span=line.project(Point(r.pin(27)))
    crossing=substring(line,span-91,span+91)
    tr.deck(m,rows,6.8,posts=40,deep=1.6,channel=crossing.buffer(2),rails=False)
    tr.tracks(m,rows,6.8)
    balustrade(m,rows,3.27)
    for a,b in zip(rows,rows[1:]):
        for side in (-2.4,2.4):
            m.beam(tr.pt(a,side,-1.6),tr.pt(b,side,-1.6),.49,.55,'827d73',33,1)
        for t in (.12,.37,.62,.87):
            row=tuple(u+(v-u)*t for u,v in zip(a,b))
            m.beam(tr.pt(row,-1.26,.10),tr.pt(row,1.26,.10),.17,.085,'4e443e',0,1)
    nodes=[]
    for i in range(25):
        row=min(rows,key=lambda a:abs(a[0]-(span-92+i*184/24)))
        height=4.4+8.6*sin(pi*i/24)
        for side in (-3.42,3.42):
            a,b=tr.pt(row,side),tr.pt(row,side,height)
            m.beam(a,b,.5,.52,'934d39',33,0)
            if nodes:
                prev,h=nodes[-1]
                l,u=tr.pt(prev,side),tr.pt(prev,side,h)
                m.beam(u,b,.66,.75,'964f39',33,0)
                m.beam(l if i%2 else u,b if i%2 else a,.41,.46,'9f5943',33,0)
        if height>=7:
            m.beam(tr.pt(row,-3.42,height),tr.pt(row,3.42,height),.32,.42,'8d4332',33,1)
        nodes.append((row,height))
    a,b=line.interpolate(portal),line.interpolate(end)
    f=Frame(m,a.x,a.y,atan2(b.y-a.y,b.x-a.x))
    y=r.track_y(portal)
    for sign in (-1,1):
        f.box(10,sign*7.45,y-3,20,3.9,8.05,stone,48)
        f.box(0,sign*7.45,y-3,1.14,3.9,8.2,'b4a38f',48)
        f.box(11,sign*5.48,y-.1,20,.14,5.2,'423c36')
        for i in range(7):
            x=-2*i
            off=sign*(9.15+.65*i)
            f.box(x,off,y-3,2.27,1.9,15-i*1.41,'958674',48)
            f.box(x,off,y+12-i*1.41,2.4,2.05,.36,cap,48)
        f.box(-12,sign*13.1,y-3,2.38,2.48,8,'ac9982',48)
        f.box(-12,sign*13.1,y+5,2.6,2.7,.48,cap,48)
    # Separate inner soffit stones from the backing to expose the recess.
    def arch(t,rad,x):
        return f.p(x,rad*cos(t),y+5+rad*sin(t))
    for i in range(25):
        l,t=i*pi/25,(i+1)*pi/25
        m.face([arch(l,5.5,-.65),arch(t,5.5,-.65),arch(t,7.1,-.65),arch(l,7.1,-.65)],
               (cap,'bdab91','af9d86')[i%3],48)
        m.face([arch(l,5.5,-.65),arch(l,5.5,20),arch(t,5.5,20),arch(t,5.5,-.65)],'4c4642',48)
        for k in (0,20):
            m.face([arch(l,6.8,k),arch(t,6.8,k),f.p(k,9.4*cos(t),y+13.32),
                    f.p(k,9.4*cos(l),y+13.32)],'a29583',48)
    # The sloping shoulders fill the cut at each side without sealing the bore.
    for side in (-1,1):
        f.box(10,side*8.19,y+5,20,2.34,8.33,stone,48)
        f.box(10,side*9.2,y-2,20,1.3,15.33,'907e6c',48)
        for x in (0,4,8,12,16,20):
            f.box(x,side*5.32,y+.8,.24,.28,.51,'ac9b72',47,1)
    f.box(10,0,y+12.31,20,19.4,1.05,stone,48)
    f.box(0,0,y+13.33,1.8,20.1,.52,cap,48)
    f.box(19,0,y-1,.6,13,12.9,'101419')

    # Rock apron from the portal cornice into the actual survey cut. Turn
    # the edges down into the bank. Nothing extends across the arch opening.
    def apron(u,v):
        edge=max(0,abs(v)-9.6)
        t=min(1.,edge/13.)
        target=m.ground(*f.xy(u,v))-1.8
        shoulder=y+13.34+u*.19+.74*sin(u*.49+v*.63)
        if u<=3: shoulder=y+13.35
        return f.p(u,v,shoulder+(target-shoulder)*max(t,max(0.,(u-28)/12)))
    rng=random.Random(2501)
    for i in range(1,40,3):
        for j in range(-24,24,3):
            a,b,c,d=apron(i,j),apron(i+3,j),apron(i+3,j+3),apron(i,j+3)
            for tri in ((a,b,d),(d,b,c)):
                m.face(tri,rng.choice(('766e60','766e61','766d5e','797365')),48)
    for sign in (-1,1):
        for j in range(9,24,3):
            a,b=apron(1,j*sign),apron(1,(j+3)*sign)
            m.face([a,b,(b[0],y-3,b[2]),(a[0],y-3,a[2])],'8d8271',40)
