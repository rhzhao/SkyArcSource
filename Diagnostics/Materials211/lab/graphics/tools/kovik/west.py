"""Kovik's waterfront mills, city gates and the two sides of the river mouth."""
from math import atan2, ceil, cos, hypot, pi, sin
import shapely as sh
from shapely.affinity import affine_transform
from mesh import G, LineString, Point, Polygon, at, basis, contour, lift, pairs, parts, polar, rect, tiles
from transport import frame, pt

IRON='36494e'
LIME='e2d5b8'
COPPER='42776f'
GOLD='d5a254'
STONE='a19078'
ASH='786e62'
BRICK=['964d39','a95c41','82433a','af7052','8f4b39','a06447']
ACCENTS=['d76a39','3d847e','e4ac48','a84537','3b6983']


def edge(a,b):
    x,z=a
    return hypot(b[0]-x,b[1]-z),atan2(b[1]-z,b[0]-x)


def block(m,q,yaw,u,v,y,w,d,h,col,mat=0,lod=1,roof=None):
    x,_,z=q(u,v,y)
    m.box(x,z,y,w,d,h,col,mat,yaw,lod,roof)


def mill_roof(m,g,eave,brick,finish,folded):
    # Clip each roof plane to the cadastral outline, including the very narrow
    # extensions at the back of the two galleries. Local -v faces north.
    x,z,_,_,yaw=basis(g)
    yaw=(yaw+pi/4)%(pi/2)-pi/4
    c,s=cos(yaw),sin(yaw)
    q=at(x,z,yaw)
    plan=affine_transform(g,[c,s,-s,c,-x*c-z*s,x*s-z*c])
    left,north,right,south=plan.bounds
    count=max(1,round((south-north)/(20 if folded else 11)))
    pitch=(south-north)/count
    rise=min(5.4,pitch*.27) if folded else min(3.5,pitch*.31)
    for i in range(count):
        lo=north+i*pitch
        hi=lo+pitch
        mid=lo+pitch*.33 if folded else lo
        def height(v):
            return eave+rise*max(0.,(v-lo)/(mid-lo) if v<mid and folded else (hi-v)/(hi-mid))
        def top(p):
            return q(*p,height(p[1]))
        for a,b in ([(lo,mid),(mid,hi)] if folded else [(lo,hi)]):
            clipped=plan.intersection(sh.box(left-1,a,right+1,b))
            for poly in parts(clipped):
                if poly.area<.02:continue
                for tile in tiles(poly):
                    m.face([top(p) for p in tile[::-1]],'83a5a6' if b==mid else finish,60)
                for p,r in pairs(contour(poly)):
                    hp,hr=height(p[1]),height(r[1])
                    if max(hp,hr)<eave+.003:continue
                    ridge=abs(p[1]-mid)+abs(r[1]-mid)<.001
                    if ridge and folded and b==mid:continue
                    if not (ridge and folded):
                        side=[q(*p,eave)]
                        if hp>eave+.003:side.append(top(p))
                        if hr>eave+.003:side.append(top(r))
                        side.append(q(*r,eave))
                        m.face(side,'638d9a' if ridge else brick,59 if ridge else 0)
                    if ridge:
                        length=abs(p[0]-r[0])
                        m.beam(top(p),top(r),.31,.28,IRON,33,2)
                        if not folded:
                            bays=ceil(length/4)
                            for j in range(1,bays):
                                u=p[0]+(r[0]-p[0])*j/bays
                                block(m,q,yaw,u,mid,eave,.14,.2,rise,IRON,33)


def loft_roof(m,g,eave):
    # Set back a glazed winter garden, leaving a flat roof terrace on all sides.
    m.plane(g,eave,'777672',60)
    terrace=g.buffer(-5,join_style=2)
    m.prism(terrace,eave,eave+3.5,'52727c',59,'c3c2b2')
    m.prism(terrace.buffer(.25,join_style=2),eave+3.28,eave+3.65,IRON,33,'949a98',2)
    m.shell(terrace,eave,eave+3.5,'587880',5)
    x,z,w,d,yaw=basis(terrace)
    q=at(x,z,yaw)
    for sign in (-1,1):
        for i in (-1,0,1):
            u,v=sign*w*.24,d*.28*i
            a,_,b=q(u,v,0)
            if terrace.contains(Polygon(rect(a,b,w*.27,d*.19,yaw))):
                block(m,q,yaw,u,v,eave+3.65,w*.27,d*.19,.38,'465b63',33,2)
                block(m,q,yaw,u,v,eave+4.02,w*.24,d*.17,.18,'648999',59,2)
    for a,b in pairs(contour(g)):
        if edge(a,b)[0]>.1:
            m.beam(lift(a,eave+.3),lift(b,eave+.3),.41,.7,'a69986',0,2)


def banner(m,q,offset,base,height,color):
    # Three overlapping painted shapes on a projecting exhibition sign.
    def f(u,t,d=.47):return q(offset+u,-d,base+height*t)
    m.face([f(-1.4,0),f(-1.4,1),f(1.4,1),f(1.4,0)],color,0,2)
    m.face([f(-1.4,.13,.51),f(1.4,.51,.51),f(-1.4,.72,.51)],'f4e7c6',0,1)
    m.face([f(1.4,.36,.55),f(-.37,.55,.55),f(1.4,.97,.55)],'304859',0,1)


def mill(m,obj,index):
    g=G(obj)
    loft=obj['use']=='LOFT'
    gallery=obj['use']=='展厅'
    brick=BRICK[index%len(BRICK)]
    accent=ACCENTS[(index+obj['id'])%len(ACCENTS)]
    finish=['50666b','676c70','4b7170','695c52'][index%4]
    wall=['d5c8b5','c1ad93','cca07b'][index%3] if gallery else brick
    # A downhill water-facing elevation can expose two additional service floors.
    ys=[m.ground(*a) for a in g.segmentize(6).exterior.coords]
    lo,base=min(ys)-.8,max(ys)+.24
    h=(14+3.36*(index%3) if loft else 11.8+index%3 if gallery else 9.5+1.4*(index%3))
    eave=base+h
    m.prism(g,lo,base+.65,'786c5c',48,cap=False)
    if base-lo>5:
        m.prism(g.buffer(.06,join_style=2),lo+1,base-.55,'8c6250',58,cap=False)
    if gallery:
        m.prism(g,base+.65,base+5.3,'477180',59,cap=False)
        m.prism(g,base+5.3,eave,wall,57,cap=False)
    else:
        m.prism(g,base+.65,eave,wall,58,cap=False)
    m.shell(g,min(ys),eave+1,wall,4)
    rim=g.buffer(.35,join_style=2,mitre_limit=1.5)
    m.prism(rim,base+.38,base+.76,'a49a87',0,lod=2,cap=False)
    m.prism(rim,eave-.47,eave+.12,IRON,33,lod=2,cap=False)
    if loft:loft_roof(m,g,eave)
    else:mill_roof(m,g,eave,wall,finish,gallery)
    ring=contour(g)
    # Ribbed brick piers, mineral bands and tall, sheltered loading doors.
    for a,b in pairs(ring):
        length,yaw=edge(a,b)
        if length<6:continue
        q=at(*a,yaw)
        n=max(1,round(length/(10 if gallery else 8.3)))
        for j in range(n):
            u=length*j/n
            block(m,q,yaw,u,0,base+.52,.57,.59,h-.6,IRON if gallery else brick,0,2)
            if not gallery:
                block(m,q,yaw,u,0,eave-1.17,.91,.75,.72,'b77e5e')
        if loft or gallery:
            block(m,q,yaw,length*.5,0,base+5,length,.89,.44,LIME,0,2)
        if length<23:continue
        # Keep entrances on the uphill floor, with lower doors opening on
        # the exposed service storey along the waterfront.
        u=(n//2-.5)*length/n
        tx,_,tz=q(u,-.4,0)
        y=m.ground(tx,tz)-.12
        block(m,q,yaw,u,-.17,y,5.4,.48,4.9,'344b50',59 if gallery else 33,2)
        block(m,q,yaw,u,-1.3,y+4.82,6.65,3.05,.35,accent,33,2)
        for t in (-1,1):
            block(m,q,yaw,u+2.82*t,-.28,y,.25,.36,4.82,LIME)
            m.beam(q(u+2.75*t,-2.55,y+5.1),q(u+2.75*t,0,y+6.37),.15,.13,IRON,33)
        if gallery or length>46:
            banner(m,q,u+length/n,base+1.8,h-3.48,accent)


def chimney(m,p,index):
    x,z=p.coords[0]
    y=m.ground(x,z)
    h=[52,68,57,63,50,45][index]
    brick=BRICK[index]
    n=14
    base=Polygon(polar(x,z,4.65,n))
    m.prism(base,m.range(base)[0],y+3.8,'78665a',48)
    m.cyl(x,z,y+3.8,3.8,h-3.8,brick,0,0,n,2.22)
    m.shell(Polygon(polar(x,z,3.15,n)),y,y+h,brick)
    for a in (.08,.28,.54,.82,.91,.97):
        radius=3.8-(a*h-3.8)*1.58/(h-3.8)
        col=IRON if .1<a<.85 else 'c89572'
        m.cyl(x,z,y+h*a,radius+.16,.27 if col==IRON else .64,col,0,2,n)
    m.cyl(x,z,y+h-.94,2.55,.98,'744337',0,0,n)
    m.cyl(x,z,y+h+.04,1.86,.08,'25292b',0,0,n)
    m.beacons.append((x,y+h+.45,z,.65))


def clearance(line,p,pad):
    # Transport's full paved widths, including the pedestrian strips.
    return sh.union_all([
        G(r).buffer([4.28,7.31,10.75][r['roadClass']],cap_style=2).buffer(pad)
        for r in p['roads'] if G(r).distance(line)<11+pad
    ])


def promenade(m,line,p):
    # This exact walk already has a 3.4 m paved path in transport.streets.
    # Add edge stones, a continuous handrail between junctions and seats
    # facing out to sea. Sample both sides independently on the steep bluffs.
    rows=frame(m,line,8)
    pavement=clearance(line,p,3.25)
    def side(row,w,h=.22):
        x,_,z=pt(row,w)
        return x,m.ground(x,z)+h,z
    last=-22
    for i,(a,b) in enumerate(zip(rows,rows[1:])):
        if pavement.intersects(LineString([(k[1],k[2]) for k in (a,b)])):continue
        for sign in [-1,1]:
            w,v=sign*1.69,sign*2.09
            m.face([side(a,w),side(a,v),side(b,v),side(b,w)],'bba98b',0,2)
        x,y,z=side(a,1.95)
        m.box(x,z,y-.26,.16,.16,1.46,IRON,33,lod=1)
        m.beam(side(a,1.95,1.36),side(b,1.95,1.36),.15,.19,IRON,33)
        if a[0]-last<34:continue
        last=a[0]
        yaw=atan2(-a[3],a[4])
        x,y,z=side(a,-2.24)
        m.lamp(x,z,y)
        if i%3==1:continue
        q=at(x,z,yaw)
        tx,_,tz=q(3,-.44,0)
        if pavement.contains(Point(tx,tz)):continue
        legs=[q(u,-.44,0) for u in [1.78,4.22]]
        heights=[m.ground(cx,cz) for cx,_,cz in legs]
        if abs(heights[1]-heights[0])>.67:continue
        y=max(heights)+.53
        block(m,q,yaw,3,-.44,y,3.32,.84,.16,'a86c45')
        block(m,q,yaw,3,-.8,y+.15,3.32,.13,.51,'bc8057')
        for (cx,_,cz),base in zip(legs,heights):
            m.box(cx,cz,base-.2,.22,.64,y-base+.2,IRON,33,yaw,1)


def merlons(m,q,yaw,u0,u1,y,v=0,spacing=3.35):
    n=max(1,round((u1-u0)/spacing))
    step=(u1-u0)/n
    for i in range(n):
        block(m,q,yaw,u0+step*(i+.5),v,y,step*.56,1.24,1.35,'b7a58a',0,2)


def arch(m,q,yaw,r,depth,spring,rise,top):
    # A through opening with an intrados and a projecting ring of voussoirs.
    # Its spring line sits above lamps, and no road-level faces span the gap.
    def arc(i,v,out=0):
        t=pi*(i/16-.5)
        return q((r+out)*sin(t),v,spring+(rise+out)*cos(t))
    d=depth*.5
    for i in range(16):
        j=i+1
        m.face([arc(i,d),arc(i,-d),arc(j,-d),arc(j,d)],ASH)
        for v in [-d,d]:
            a,b=arc(i,v),arc(j,v)
            m.face([a,(a[0],top,a[2]),(b[0],top,b[2]),b],STONE)
            f=v*1.04
            m.face([arc(i,f),arc(i,f,.88),arc(j,f,.88),arc(j,f)],
                   LIME if i%2 else 'cdb89a',0,2)
    block(m,q,yaw,0,0,top,2*r+.2,depth+.45,.52,LIME,0,0)


def pennant(m,x,z,y,size):
    m.cyl(x,z,y-.34,.13,2.78*size,IRON,33,2,6)
    m.cyl(x,z,y+size*2.34,.28,.38,GOLD,33,2,6)
    m.face([(x,y+size*2.28,z),(x+size*3.75,y+size*1.65,z+.64),
            (x,y+size*.93,z)],'bb4932',0,2)


def spire(m,x,z,y,r,h,n,col):
    # Swept copper skirt, steep upper cone and gilded finial.
    m.cyl(x,z,y,r,.46,IRON,33,0,n)
    m.cyl(x,z,y+.46,r,h*.17,col,33,0,n,.7*r)
    m.cyl(x,z,y+.46+h*.17,r*.7,h*.83,col,33,0,n,0)
    m.cyl(x,z,y+h-.12,.38,.97,GOLD,33,2,8,.08)


def lancets(m,g,y,h,w):
    for a,b in pairs(contour(g)):
        length,t=edge(a,b)
        q=at(*a,t)
        for u in ([length*.29,length*.71] if length>7 else [length*.5]):
            def p(dx,dy):return q(u+dx,-.067,y+dy)
            m.face([p(-w,0),p(-w,h),p(w,h),p(w,0)],'354042',0,2)
            m.face([p(-w,h),p(0,h+w),p(w,h)],'354042',0,2)
            block(m,q,t,u,-.13,y-.15,w*2+.5,.41,.23,LIME)


def gate(m,point,yaw,r):
    x,z=point.coords[0]
    q=at(x,z,yaw)
    y=m.ground(x,z)
    d=4.8
    spring=y+7.2
    rise=r*.44
    top=spring+rise+1.86
    arch(m,q,yaw,r,d,spring,rise,top)
    merlons(m,q,yaw,-r,r,top+.5,-1.53)
    m.shell(Polygon(rect(x,z,r*2,d,yaw)),spring+rise*.88,top+.5,STONE)
    for s in [-1,1]:
        block(m,q,yaw,s*(r+1.6),0,y-2,3.2,d,top-y+2,STONE,48,0)
        block(m,q,yaw,s*(r+.43),0,y-2,.86,d+.28,spring-y+2,LIME,0,2)
        # Flank the vaulted gateway with octagonal watch towers.
        cx,_,cz=q(s*(r+4.54),0,0)
        g=Polygon(polar(cx,cz,4.3,8))
        lo=m.range(g)[0]
        e=top+4
        m.prism(g,lo,e,'aa957f',48)
        m.shell(g,lo,e+2,'aa957f')
        m.cyl(cx,cz,top-.3,4.57,.69,'cdba9e',0,2,8)
        lancets(m,g,top+1,1.63,.37)
        spire(m,cx,cz,e,4.85,9.1,8,COPPER)
    for s in [-1,1]:
        block(m,q,yaw,0,s*(d*.5+.17),top-1.54,1.56,.4,1.51,'963f31',0,2)
        block(m,q,yaw,0,s*(d*.5+.44),top-1.36,.48,.16,1.14,GOLD)


def curtain(m,a,b,lo,y,h,thickness=4.45):
    length,yaw=edge(a,b)
    q=at(*a,yaw)
    r=thickness*.5
    top=y+h
    x,_,z=q(length/2,0,0)
    # Each segment is stepped independently on the slope to the ferry.
    m.box(x,z,lo,length+.13,thickness,top-lo,STONE,48,yaw)
    m.shell(Polygon(rect(x,z,length,thickness,yaw)),lo,top,STONE)
    m.box(x,z,top,length+.13,thickness+.49,.56,'caba9f',0,yaw)
    block(m,q,yaw,length*.5,.5-r,top+.56,length,1.12,.72,ASH,0,2)
    merlons(m,q,yaw,0,length,top+1.26,.5-r)
    n=max(1,round(length/12))
    for i in range(n):
        block(m,q,yaw,(i+.5)*length/n,-r,lo,1.2,1.65,top-lo-.46,'91836f',48,2)


def city_wall(m,p):
    obj=p['historic']['wall']
    line=G(obj)
    voids=[clearance(line,p,3.25)]
    for g in obj['gates']:
        pos=G(g)
        station=line.project(pos)
        a,b=[line.interpolate(station+t).coords[0] for t in (-20,20)]
        yaw=edge(a,b)[1]
        road=min((r for r in p['roads'] if r['name']==g['crossroad']),
                 key=lambda r:G(r).distance(pos))
        street=G(road)
        s=street.project(pos)
        c,d=[street.interpolate(s+t).coords[0] for t in (-1,1)]
        diff=edge(c,d)[1]-yaw
        width=[4.28,7.31,10.75][road['roadClass']]
        r=(width+.67+2.64*abs(cos(diff)))/abs(sin(diff))
        gate(m,pos,yaw,r)
        voids.append(pos.buffer(r+4.7))
    # A short pedestrian crossing near the eastern endpoint is not a road gate.
    for path in p['paths']:
        if G(path).intersects(line):voids.append(G(path).buffer(2.6))
    remaining=line.difference(sh.union_all(voids))
    for piece in parts(remaining):
        for a,b in zip(piece.coords,list(piece.coords)[1:]):
            length,_=edge(a,b)
            if length<.5:continue
            n=ceil(length/16)
            pts=[(a[0]+(b[0]-a[0])*i/n,a[1]+(b[1]-a[1])*i/n) for i in range(n+1)]
            for start,end in zip(pts,pts[1:]):
                levels=[m.ground(*v) for v in (start,end)]
                curtain(m,start,end,min(levels)-1.43,max(levels),8.22)
    near_road=clearance(line,p,6.5)
    for x,z in line.coords:
        point=Point(x,z)
        if point.distance(remaining)>.05 or near_road.intersects(point):continue
        g=Polygon(polar(x,z,5.67,8))
        lo,y=m.range(g)
        e=y+13.5
        m.prism(g,lo,e,'a4937d',48)
        m.shell(g,lo,e,'a4937d')
        m.cyl(x,z,e-.46,6,.66,LIME,0,0,8)
        lancets(m,g,e-3.22,1.65,.29)
        for a,b in pairs(contour(g)):
            length,yaw=edge(a,b)
            block(m,at(*a,yaw),yaw,length*.5,0,e+.2,length*.57,1.13,1.53,STONE,0,2)


def turret(m,g,y,index):
    x,z=g.centroid.coords[0]
    r=max(hypot(u-x,v-z) for u,v in contour(g))
    lo=m.range(g)[0]
    top=y+[23,20,26,21,19,25][index]+getattr(m,"keep_rise",0)*[4,5,6,4,5,6][index]
    m.prism(g,lo,top,'ae9376',48)
    m.shell(g,lo,top+4,'ae9376')
    m.cyl(x,z,lo,r+.47,y+2-lo,'847665',48,0,8)
    m.cyl(x,z,y+2,r+.68,.67,LIME,0,2,8)
    m.cyl(x,z,y+12,r+.25,.49,'ccba9d',0,2,8)
    lancets(m,g,y+7.14,2.22,.39)
    lancets(m,g,top-5.4,2.9,.67)
    for a,b in pairs(contour(g)):
        length,yaw=edge(a,b)
        q=at(*a,yaw)
        for u in [.15,.5,.85]:
            block(m,q,yaw,u*length,-.31,top-1.88,.85,.94,1.45,'c9ac86',0,1)
    m.cyl(x,z,top-.87,r+.81,1.26,'dbc7a5',0,0,8)
    if index in (1,4):
        for a,b in pairs(contour(g)):
            length,yaw=edge(a,b)
            q=at(*a,yaw)
            block(m,q,yaw,length*.5,-.15,top+.38,length+.56,1.13,1.01,ASH,0,2)
            merlons(m,q,yaw,0,length,top+1.37,-.15,3)
        m.cyl(x,z,top+.37,6.68,2.35,'855c49',48,0,8)
        spire(m,x,z,top+2.7,7.26,10,8,'486961')
    else:
        rise=[18,0,22,16,0,21][index]
        spire(m,x,z,top+.37,r+1.21,rise,8,COPPER)
        if index in (2,5):pennant(m,x,z,top+rise+.85,1.26)


def hall(m,plan,base):
    from architecture import roof
    x,z,_,_,yaw=basis(plan)
    yaw-=pi/2
    q=at(x,z,yaw)
    # North range, riverside gallery, and a taller square keep around a court.
    for u,v,w,d,h,rise,wall,slate in [
            (0,-11,74,18,21,10,'c49364','53616a'),
            (3,15,48,11,14,6,'c79f79','934d39'),
            (-32,8.25,22,20.5,32,13,'ac7858','3d6a63')]:
        a,_,b=q(u,v,0)
        g=Polygon(rect(a,b,w,d,yaw))
        lo=m.range(g)[0]
        h+=getattr(m,"keep_rise",0)*{0:5,3:4,-32:6}[u]
        e=base+h
        m.prism(g,lo,e,wall,55,cap=False)
        m.shell(g,lo,e+rise*.28,wall,3)
        for level in [base+3,base+h*.62,e-.64]:
            block(m,q,yaw,u,v,level,w+.8,d+.8,.61,LIME,0,2)
        roof(m,g,e,rise,wall,slate,9 if h>28 else 3.8)
        if h==21:
            for sign in (-1,1):
                for j in [-2,-1,0,1,2]:
                    sx,_,sz=q(u+j*11,v+sign*6.3,0)
                    block(m,q,yaw,u+j*11,v+sign*6.3,e+1,3.52,3.8,4.19,'c7ad8c',54,2)
                    m.cyl(sx,sz,e+5.18,3.1,3.1,slate,60,2,4,0)
        if h>28:
            for du in (-1,1):
                for dv in (-1,1):
                    sx,_,sz=q(u+du*w*.48,v+dv*d*.48,0)
                    m.cyl(sx,sz,e-8,2.65,11.2,'b09071',48,0,8)
                    m.cyl(sx,sz,e+2.8,2.97,.45,LIME,0,2,8)
                    spire(m,sx,sz,e+3.2,3.2,8.46,8,COPPER)
            pennant(m,a,b,e+rise,2.08)


def castle(m,obj,p):
    g=G(obj)
    lo,y=m.range(g)
    entrance=next(G(path) for path in p['paths'] if G(path).crosses(g))
    for a,b in pairs(contour(g)):
        line=LineString([a,b])
        length,yaw=edge(a,b)
        # Stop just inside each turret. At the east gate, split the wall
        # at the approach path itself, away from the geometric midpoint.
        spans=[(8,length-8)]
        if line.intersects(entrance):
            pos=line.intersection(entrance)
            t=line.project(pos)
            r=4.67
            spans=[(8,t-r),(t+r,length-8)]
            x,z=pos.coords[0]
            q=at(x,z,yaw)
            arch(m,q,yaw,r,5.6,y+4.8,4.3,y+11.5)
            m.shell(Polygon(rect(x,z,r*2,5.6,yaw)),y+9.1,y+12,STONE)
            merlons(m,q,yaw,-r,r,y+12,-2)
        for t0,t1 in spans:
            curtain(m,line.interpolate(t0).coords[0],line.interpolate(t1).coords[0],lo-1.5,y,11.5,5.6)
    for index,t in enumerate(obj['turrets']):
        turret(m,G(t),y,index)
    hall(m,g,y)


def lookout(m,g,p):
    x,z=g.centroid.coords[0]
    lo,y=m.range(g)
    # The existing footpath terminates at the centre of the dodecagon.
    # Carry it under the raised lookout floor between a pair of piers.
    line=next(G(path) for path in p['paths'] if G(path).intersects(g))
    ring=contour(g)
    n=len(ring)
    for u,v in ring:
        if line.distance(Point(u,v))<2.85:continue
        m.cyl(u,v,lo-.8,.92,y+4.9-lo,'91826d',48,0,8)
        m.cyl(u,v,y+3.45,1.26,.71,LIME,0,2,8)
    m.plane(g,y+4,'70665b')
    m.prism(g,y+4,y+5.47,'b6a081',48)
    m.shell(g,y+4,y+5.47,'b6a081')
    m.cyl(x,z,y+5.47,11.4,22.62,'a08065',48,0,n,9.84)
    m.shell(Polygon(polar(x,z,10.6,n)),y+5.47,y+29,'a08065')
    for level in [9,17,24]:
        r=11.4-(level-5.47)*1.56/22.62
        m.cyl(x,z,y+level,r+.31,.53,'c7b596',0,2,n)
        lancets(m,Polygon(polar(x,z,r,n)),y+level+.64,2.17,.52)
    m.cyl(x,z,y+27.43,9.88,1.62,ASH,48,0,n,12.04)
    m.cyl(x,z,y+29.05,12.15,.88,LIME,0,0,n)
    m.cyl(x,z,y+29.93,8.3,5.81,'426773',59,0,n)
    for a,b in pairs(polar(x,z,11.1,n)):
        u,v=a
        m.cyl(u,v,y+29.93,.39,5.81,'674c3a',0,2,6)
        m.beam(lift(a,y+30.63),lift(b,y+30.63),.29,1.29,IRON,33,2)
    m.shell(Polygon(polar(x,z,8.3,n)),y+29.93,y+37,'45636e')
    spire(m,x,z,y+35.74,12.73,19,n,'3f6c65')
    pennant(m,x,z,y+55.12,1.78)


def build(m,p):
    district=p['industrialQuarter']
    for i,obj in enumerate(district['buildings']):
        mill(m,obj,i)
    for i,obj in enumerate(district['chimneys']):
        chimney(m,G(obj),i)
    promenade(m,G(district['walk']),p)
    city_wall(m,p)
    castle(m,p['historic']['castle'],p)
    lookout(m,G(p['historic']['lookout']),p)
