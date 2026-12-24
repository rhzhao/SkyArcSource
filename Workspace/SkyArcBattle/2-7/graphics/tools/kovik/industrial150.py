"""West works, notes 15/19. R01, R11–13, R16, R19, R23, R26.
127 sites 59/60 (anchor-industry, 27 m overall) and eras.py Foundry inform
the repeating north lights. west.mill's stepped shore plinth, 148's three
flower locations and 147's 31 x 45 office plots survive. The 127 catalogue
doesn't document individual doors. Dates and tenant histories are inferred.
Sunila's brick administration beside production and MASS MoCA's subdivision
of a multistorey mill guide the office row and new galleries respectively.
https://www.alvaraalto.fi/en/architecture/sunila-pulp-mill-and-residential-area/
https://massmoca.org/event/sol-lewitt-a-wall-drawing-retrospective/
Check the sea-side basement doors and clipped roof ends in flight separately.
"""
from mesh import *
import revision148 as r
from shapely.affinity import affine_transform
from shapely.ops import polylabel
from register150 import choose, record

p = r.prev


def _layout(revision):
    lines = [
        p.eastgate, p.ring,
        LineString([(1272, -3809), (1309, -3720), (1324, -3640)]),
        LineString([(1410, -3809), (1482, -4200), (1498, -4297)]),
        LineString([(1530, -3900), (1618, -4265)]),
        revision.edge_road,
    ]
    for i in range(4):
        z = -3900 - i * 90
        lines.append(LineString([(1363 + 27*i, z), (1700, z)]))
    cut = sh.union_all([p.rail.buffer(12), p.offices, p.yard, *[l.buffer(9) for l in lines]])
    district = p.a.district
    lots = [(i, G(o), o["use"]) for i, o in enumerate(district["buildings"])
            if not G(o).intersects(cut)]
    stacks = [(i, G(o)) for i, o in enumerate(district["chimneys"]) if not G(o).intersects(cut)]
    for i in range(5):
        for j in range(7):
            g = Polygon(rect(1340+i*18+j*43, -3856-i*90, 31, 45, .17))
            if p.offices.covers(g) and not g.intersects(p.rail.buffer(16)) and all(
                    g.distance(l) >= 6 for l in lines):
                lots.append((100+i*7+j, g, "厂务办公"))
    streets = [(l, 10 if i < 2 else 6.4) for i, l in enumerate(lines)]
    streets.extend([
        (p.curve([(1235,-4117),(1229,-4086),(1220,-4056),(1182,-4057)]),7),
        (p.curve([(1706,-4225),(1740,-4198),(1755,-4182)]),10),
        (LineString([(1314,-3884),p.pin(18)]),7),
        (p.curve([(1695,-3899),(1704,-3930),(1739,-3970),(1748,-4080),(1753,-4190)]),9),
    ])
    for obj in p.P["roads"]:
        if obj["name"] != "西渡大桥":
            for l in parts(G(obj).intersection(G(district)).difference(cut)):
                if l.length >= 1:
                    streets.append((l,6.4))
    return lots, stacks, streets


STEEL, STONE, GLASS = "38494a", "cbb799", "537482"
BRICK = ("924c38", "a76246", "87483d", "b97d5e", "8b584a")
ACCENT = ("d69538", "427a73", "bd503c", "347283")
# Upper offices occupy different wings of the same surveyed full-floor plinth.
# Rectangles are unioned before cutting the walls so there are no internal seams.
OFFICES = {
    "档案局双翼": [(-15,-22,-6,22), (6,-22,15,22), (-6,-5,6,5)],
    "调度长楼": [(-15,-22,3,22)],
    "船务转角楼": [(-15,-22,15,-9), (-15,-9,-2,22)],
    "劳保所中庭": [(-15,-22,15,-12), (-15,12,15,22), (-15,-12,-6,12), (6,-12,15,12)],
    "设计院丁楼": [(-15,8,15,22), (-7,-22,7,8)],
    "账房错栋": [(-15,-22,3,4), (-3,4,15,22)],
    "供销社凹院": [(-15,-22,15,-8), (-15,-8,-5,22), (5,-8,15,22)],
    "工务局短塔": [(-11,-14,11,10)],
    "检验所十字楼": [(-6,-22,6,22), (-15,-7,15,7)],
    "工会会议楼": [(-15,-18,15,17)],
}
SHEDS = {
    # pitch, normalized cross section (run, rise), roof finish
    "织造北光跨": (13, [(0,0),(0,3.6),(1,0)], "546b70"),
    "铸造排气楼": (21, [(0,0),(.36,2),(.36,4),(.64,4),(.64,2),(1,0)], "645c54"),
    "锻压双坡跨": (17, [(0,0),(.5,4.4),(1,0)], "716462"),
    "印刷高侧窗": (19, [(0,0),(.22,4.6),(1,0)], "436664"),
    "木模折板跨": (23, [(0,0),(.25,3),(.62,1),(.78,3.8),(1,0)], "6e7979"),
    "雕塑筒拱厅": (25, [(j/12,5*sin(pi*j/12)) for j in range(13)], "758886"),
    "画廊中央灯带": (27, [(0,0),(.32,1.7),(.5,4.9),(.68,1.7),(1,0)], "9b9586"),
    "展演高台厅": (31, [(0,0),(.24,0),(.24,4.9),(.7,4.9),(.7,0),(1,0)], "565e69"),
}
LOFTS = ("染坊晒台", "纱库水塔", "样品间温室", "机修双天窗", "包装间风帽")


def _walls(g, module):
    for a,b in pairs(contour(g)):
        length, yaw = p.west.edge(a,b)
        if length > .001:
            yield at(*a,yaw), yaw, length, max(1,round(length/module))


def _access(m, g, walls, roads, obstacles, base):
    """Score actual bays; require an unobstructed outward walk to a road."""
    nearby = [(l,w) for l,w in roads if l.distance(g)<65]
    options = []
    for side,(q,yaw,length,n) in enumerate(walls):
        if length < 4:
            continue
        for j in range(n):
            x,_,z = q((j+.5)*length/n,0,0)
            pt = Point(x,z)
            for line,width in nearby:
                target = line.interpolate(line.project(pt))
                dx,dz = target.x-x,target.y-z
                d = hypot(dx,dz)
                if d <= width/2+.6:
                    continue
                facing = (dx*sin(yaw)-dz*cos(yaw))/d
                if facing < .68:
                    continue
                span = d-width/2-.6
                end = (x+dx*span/d,z+dz*span/d)
                path = LineString([(x,z),end])
                if obstacles.intersects(path.buffer(1.55,cap_style=2)) or path.intersection(g).length>.01:
                    continue
                y = m.ground(x,z)
                score = span+12*(1-facing)+2*abs(m.ground(*end)-y)+abs(j+.5-n/2)
                options.append((score,base-y,side,j,(x,z),end,yaw))
    main = min(options,key=lambda o:o[0]+2*o[1])
    service = min((o for o in options if o[2:4]!=main[2:4]),
                  key=lambda o:o[0]-o[1]+20*(o[2]==main[2]),default=None)
    return main,service


def _apron(m, option, width):
    _,_,_,_,a,b,yaw = option
    n = max(2, int(sh.distance(Point(a),Point(b))/.55))
    delta = m.ground(*b)-m.ground(*a)-.04
    if width<3 and abs(delta)>.14*hypot(a[0]-b[0],a[1]-b[1]):
        # Shared risers, with solid cheeks down to the sampled terrain.
        steps = int(abs(delta)/.16)+1
        for j in range(steps):
            coords = []
            for t,sign in ((j,-1),(j+1,-1),(j+1,1),(j,1)):
                x,z = (v+(w-v)*t/steps for v,w in zip(a,b))
                coords.append((x+sign*width*cos(yaw)/2,z+sign*width*sin(yaw)/2))
            tread = Polygon(coords)
            height = m.ground(*a)+.31+delta*j/steps
            m.prism(tread,min(height-.22,m.range(tread)[0]),height,"bcad98",48)
        return
    last = None
    for j in range(n+1):
        f = j/n
        x,z = (v+(w-v)*f for v,w in zip(a,b))
        row = []
        for s in (-1,1):
            u,v = x+s*width*cos(yaw)/2,z+s*width*sin(yaw)/2
            ground = m.ground(u,v)
            y = ground+.27+max(0,1-4*f)*(m.ground(*a)-ground+.04)
            row.append((u,y,v))
        if last:
            m.face([*last,*row[::-1]],"ac9d89",48)
        last = row


def _bay(m,q,yaw,u,w,lo,hi,wall,kind,accent,number):
    """Masonry surrounds an open reveal. The back plane is glass or shutter."""
    def panel(l,r,a,b,color,depth=0,mat=0):
        if r>l and b>a:
            m.face([q(l,depth,a),q(l,depth,b),q(r,depth,b),q(r,depth,a)],color,mat)
    def bar(t,v,y,b,d,h,col=STEEL,mat=33,lod=1):
        x,_,z = q(t,v,0)
        m.box(x,z,y,b,d,h,col,mat,yaw,lod)
    door = kind in ("main","dock")
    if kind == "blind" or w < 2.2:
        panel(u-w/2,u+w/2,lo,hi,wall)
        return
    size = min(w-.64, {"main":3.25,"dock":5,"shaft":.92,"office":w*.58,
                       "factory":w*.76,"gallery":w*.83,"loft":w*.67}[kind])
    l,r = u-size/2,u+size/2
    sill = lo if door else lo+(.48 if kind=="gallery" else min(1.26,(hi-lo)*.26))
    head = min(hi-1.13,sill+(4.5 if kind=="dock" else 3.25)) if door else hi-.58
    depth = .34 if door else .19
    panel(u-w/2,l,lo,hi,wall)
    panel(r,u+w/2,lo,hi,wall)
    panel(l,r,lo,sill,wall)
    panel(l,r,head,hi,wall)
    opening = [(l,sill),(r,sill),(r,head),(l,head)]
    for (a,b),(c,d) in pairs(opening):
        m.face([q(a,0,b),q(a,depth,b),q(c,depth,d),q(c,0,d)],"806354")
    dock = kind=="dock"
    panel(l,r,sill,head,STEEL if dock else GLASS,depth,33 if dock else 32)
    bar(u,-.06,head,size+.46,.27,.23,STONE if not dock else STEEL,48)
    if not door:
        bar(u,-.055,sill-.12,size+.23,.34,.13,STONE,48)
    count = 2 if door else max(1,round(size/1.32))
    for j in range(count+1):
        bar(l+size*j/count,depth-.065,sill,.085,.105,head-sill,lod=2)
    if dock:
        for j in range(1,10):
            bar(u,.23,sill+(head-sill)*j/10,size,.08,.055,"667475",lod=2)
        bar(u,-.28,head+.22,size+.76,.26,.22,accent)
        for sign in (-1,1):
            bar(u+sign*(size/2+.14),-.15,sill,.23,.38,1.14,"312f2d")
    else:
        bar(u,depth-.08,head-.65,size,.12,.075)
        if head-sill>4:
            bar(u,depth-.09,(head+sill)/2,size,.12,.11)
    if door:
        reach = 2.35 if dock else 1.56
        bar(u,-reach/2,head+.48,size+.58,reach,.18,accent,lod=0)
        for s in (-1,1):
            t = u+s*size*.43
            m.beam(q(t,-reach+.1,head+.66),q(t,0,head+1.05),.075,.09,STEEL,33)
        if not dock:
            for s in (-1,1):
                bar(u+s*.16,.14,sill+.86,.055,.09,.61,STONE)
            bar(u,-.14,head-.38,1.48,.16,.36,accent)
            # Cast two-digit enamel address on the fascia.
            for k,digit in enumerate(f"{number:02d}"):
                for idx,(dx,dy) in enumerate(((0,1),(1,.5),(1,-.5),(0,-1),(-1,-.5),(-1,.5),(0,0))):
                    if str(idx) in ("012345","12","01643","01236","5612","05623","056234","012","0123456","012356")[int(digit)]:
                        bar(u+(k-.5)*.24+dx*.066,-.23,head-.21+dy*.114-(.05 if dx else .012),
                            .025 if dx else .14,.03,.1 if dx else .024,"fff0ca",lod=2)


def _shed(m,g,eave,family,brick):
    module,profile,finish = SHEDS[family]
    x,z,_,_,yaw = basis(g)
    yaw = (yaw+pi/4)%(pi/2)-pi/4
    c,s = cos(yaw),sin(yaw)
    plan = affine_transform(g,[c,s,-s,c,-x*c-z*s,x*s-z*c])
    q = at(x,z,yaw)
    left,north,right,south = plan.bounds
    n = max(1,round((south-north)/module))
    pitch = (south-north)/n
    for j in range(n):
        section = [(north+pitch*(j+t),eave+h) for t,h in profile]
        for k,((a,ya),(b,yb)) in enumerate(zip(section,section[1:])):
            if b==a:
                # Look slightly into the plan at the outermost bearing.
                line = LineString([(left-1,a+.00001),(right+1,a+.00001)])
                for span in parts(plan.intersection(line)):
                    if span.length<.001:
                        continue
                    u,_,v,_ = span.bounds
                    m.face([q(u,a,ya),q(u,a,yb),q(v,a,yb),q(v,a,ya)],GLASS,37)
                    m.beam(q(u,a,yb),q(v,a,yb),.18,.16,STEEL,33)
                    count = max(1,round((v-u)/2.6))
                    for i in range(count):
                        t = u+(v-u)*i/count
                        m.beam(q(t,a,ya),q(t,a,yb),.12,.13,STEEL,33)
                continue
            def top(u,v):
                return q(u,v,ya+(yb-ya)*(v-a)/(b-a))
            glass = (family=="印刷高侧窗" and k==0 or family=="画廊中央灯带" and k in (1,2)
                     or family=="雕塑筒拱厅" and k in (5,6))
            for piece in parts(plan.intersection(sh.box(left-1,a,right+1,b))):
                if piece.area<.00001:
                    continue
                for tile in tiles(piece):
                    m.face([top(*pt) for pt in tile[::-1]],"82a5a5" if glass else finish,37 if glass else 60)
                for d,f in pairs(contour(piece)):
                    if abs(d[1]-f[1])<.00001 and min(abs(d[1]-a),abs(d[1]-b))<.00001:
                        if abs(d[1]-b)<.00001 and abs(d[0]-f[0])>.1:
                            m.beam(top(*d),top(*f),.14,.13,STEEL,33,2)
                        # At a clipped parcel edge close the gable, except where
                        # the glass riser is itself the complete outside wall.
                        if plan.boundary.distance(Point((d[0]+f[0])/2,d[1]))>.00001:
                            continue
                        if k and section[k-1][0]==a and abs(d[1]-a)<.00001:
                            continue
                        if k+2<len(section) and section[k+2][0]==b and abs(d[1]-b)<.00001:
                            continue
                    face = [q(*d,eave)]
                    face.extend(top(*pt) for pt in (d,f) if top(*pt)[1]>eave+.0001)
                    if len(face)>1:
                        m.face(face+[q(*f,eave)],brick)
                if glass:
                    for u in np.arange(left+2,right,3):
                        for seg in parts(piece.intersection(LineString([(u,a),(u,b)]))):
                            if seg.length>.1:
                                m.beam(top(*seg.coords[0]),top(*seg.coords[-1]),.09,.13,STEEL,33,2)
    return f"{n}跨 × {pitch:.1f}m {family}",max(h for _,h in profile)


def _flat(m,g,y,family,brick):
    m.plane(g,y,"77766d",60)
    m.prism(g.difference(g.buffer(-.32,join_style=2)),y,y+.54,brick,0,STONE)
    x,z = polylabel(g,tolerance=.25).coords[0]
    radius = Point(x,z).distance(g.boundary)
    yaw = basis(g)[4]
    q = at(x,z,yaw)
    def box(u,v,h,w,d,rise,color,mat=33):
        a,_,b = q(u,v,y+h)
        m.box(a,b,y+h,w,d,rise,color,mat,yaw)
    if family=="纱库水塔":
        for u in (-2,2):
            for v in (-2,2):
                box(u,v,0,.38,.38,3.1,STEEL)
        box(0,0,3.1,6,6,.32,STEEL)
        m.cyl(x,z,y+3.42,2.86,3.5,"916445",n=20)
        for h in (3.6,5.2,6.6):
            m.cyl(x,z,y+h,2.95,.15,STEEL,33,n=20)
        m.cyl(x,z,y+6.92,3.15,1.05,STEEL,33,n=20,r2=0)
        return "铆接高位水箱",7.97
    if family=="包装间风帽":
        for u in (-4,0,4):
            a,_,b = q(u,0,0)
            m.cyl(a,b,y,1.2,2.6,STEEL,33)
            m.cyl(a,b,y+2.6,1.62,.83,"978677",33,r2=0)
        return "三联排气帽",3.43
    if family in ("样品间温室","机修双天窗"):
        width = min(8,radius*.65)
        centers = [-width*.65,width*.65] if family=="机修双天窗" else [0]
        for u in centers:
            d = radius*.59
            box(u,0,0,width,2*d,1.45,GLASS,37)
            for s in (-1,1):
                t = u+s*width/2
                m.face([q(t,-d,y+1.45),q(t,d,y+1.45),q(u,d,y+3),q(u,-d,y+3)][::s],"87a7a7",37)
                m.face([q(u-width/2,s*d,y+1.45),q(u,s*d,y+3),q(u+width/2,s*d,y+1.45)][::-s],STEEL)
                for v in np.linspace(-d,d,9):
                    m.beam(q(t,v,y),q(t,v,y+1.45),.12,.12,STEEL,33)
                    m.beam(q(t,v,y+1.45),q(u,v,y+3),.12,.12,STEEL,33)
        return family,3
    if family=="染坊晒台":
        for u in (-4,4):
            for v in (-6,6):
                box(u,v,0,.23,.23,2.8,STEEL)
            box(u,0,2.8,.28,13,.23,STEEL)
        for v in range(-6,7):
            box(0,v,3.03,9,.22,.18,"ad8051",0)
        return "木格晒架",3.21
    if family in ("设计院丁楼","工会会议楼"):
        for u in (-2.6,2.6):
            box(u,0,0,3.25,8,.61,STEEL)
            for v in range(-3,4,2):
                box(u,v,.61,3.08,1.89,.23,"80a4a5",37)
        return "绘图室双排平天窗",.84
    if family in ("档案局双翼","供销社凹院"):
        for u in (-1.5,1.5):
            box(u,0,0,2.16,4.8,1.43,"988d7d")
            for v in (-1,1):
                a,_,b = q(u,v,0)
                m.cyl(a,b,y+1.43,.85,.17,STEEL,33)
                for j in range(-2,3):
                    box(u+j*.23,v,1.6,.062,1.28,.07,"b5ada0")
        return "成对档案除湿机组",1.67
    # Head house is wholly within the widest part of a wing.
    w = min(6,radius*1.2)
    box(0,0,0,w,w,2.63,brick,0)
    box(0,0,2.63,w+.44,w+.44,.31,STONE,48)
    for j in range(5):
        box(0,-w/2-.09,.88+j*.23,w*.68,.21,.14,STEEL)
    if family in ("调度长楼","工务局短塔"):
        box(0,0,2.94,.26,.26,4.1,STEEL)
        for j in range(3):
            box(0,0,4.9+j*.8,2.6-.42*j,.12,.11,STEEL)
        return "调度天线梯屋",7.04
    return "退台与排风梯屋",2.94


def _skin(m,walls,levels,brick,accent,style,num,lo=None,main=None,dock=None):
    counts = []
    for side,(q,yaw,length,n) in enumerate(walls):
        pitch = length/n
        counts.append(n)
        for j in range(n):
            u = (j+.5)*pitch
            key = (side,j)
            front = main and side==main[2]
            back = dock and side==dock[2]
            start = levels[0]
            door = None
            if main and key==main[2:4]:
                door = "main"
            elif dock and key==dock[2:4]:
                door = "dock"
            if lo is not None:
                if door:
                    start = m.ground(*q(u,0,0)[::2])+.31
                # Cellars only where the entire opening clears the shore.
                ground = max(m.ground(*q(t,0,0)[::2]) for t in (u-pitch/2,u,u+pitch/2))
                cellar = start-ground>3.4 and pitch>3
                sill = start-3.3 if cellar else start
                _bay(m,q,yaw,u,pitch,lo,sill,"786b5b","blind",accent,num)
                if cellar:
                    _bay(m,q,yaw,u,pitch,sill,start,"856252","shaft",accent,num)
            if door:
                # Seal the threshold to the pavement even on transverse grades.
                x,_,z = q(u,-.12,0)
                m.box(x,z,start-.55,min(pitch-.6,5.1 if door=="dock" else 3.35),
                      .5,.54,"8b8275",48,yaw)
            if pitch>3 and style!="office":
                x,_,z = q(u-pitch/2+.2,-.09,0)
                m.box(x,z,levels[0],.4,.32,levels[-1]-levels[0],brick,0,yaw)
            for k,hi in enumerate(levels[1:]):
                kind = style
                if k==0 and door:
                    kind = door
                elif back and j==n//2:
                    kind = "shaft"
                elif back and j%3==0:
                    kind = "blind"
                elif style=="office" and front and not k:
                    kind = "gallery"
                elif style=="gallery" and not front and j%2:
                    kind = "blind"
                _bay(m,q,yaw,u,pitch,start,hi,brick,kind,accent,num)
                start = hi
        if length>5:
            for y in ([levels[-1]-.23,levels[1]-.22] if len(levels)>2 else [levels[-1]-.23]):
                x,_,z = q(length/2,-.11,0)
                m.box(x,z,y,length,.27,.21,STONE if style=="office" else STEEL,33,yaw)
    return "/".join(map(str,counts))


def _flower(m,g,y,stage):
    """Note 15. Reuse the old flue as a socket for an enamel wind flower."""
    x,z = polylabel(g,tolerance=.25).coords[0]
    m.cyl(x,z,y-.1,1.54,6.2,"804733",n=16)
    m.cyl(x,z,y+6.1,1.73,.44,STONE,n=16)
    crown = y+12.5+stage
    m.beam((x,y+6.54,z),(x,crown,z),.6,.6,"326b59",33,0)
    reach = (3.1,5.3,7.8)[stage]
    for j in range(9):
        q = at(x,z,j*tau/9+.24*stage)
        tip = q(reach,0,crown+8-3*stage)
        foot = q(0,0,crown)
        rib = q(reach*.58,0,crown+2-stage)
        for s,col in zip((-1,1),("c45038",("ee8564","ecab49","ffdb9a")[stage])):
            wing = q(reach*.64,s*reach*.27,crown+4-stage)
            m.face([foot,rib,wing][::s],col,33)
            m.face([wing,rib,tip][::s],col,33)
    m.cyl(x,z,crown-.2,1,1.1,"c58d38",33,n=12)
    return crown+8-3*stage


def _stack(m,i,point):
    x,z = point.coords[0]
    g = Polygon(polar(x,z,4.65,24))
    lo,y = m.range(g)
    h = (52,68,57,63,50,45)[i]
    brick = BRICK[i%len(BRICK)]
    m.prism(g,lo,y+3.45,"776354",48)
    m.cyl(x,z,y+3.45,4.75,.45,STONE,48,n=24)
    m.cyl(x,z,y+3.9,3.8,h-3.9,brick,n=24,r2=2.19)
    for f in (.12,.32,.53,.76,.9,.96):
        rad = 3.8-(h*f-3.9)*1.61/(h-3.9)
        m.cyl(x,z,y+h*f,rad+.13,.23,STEEL,33,n=24,r2=rad+.13)
        m.band(polar(x,z,rad+.13,24),polar(x,z,rad-.02,24),y+h*f+.23,y+h*f+.23,STEEL,33)
    outer,inner = polar(x,z,2.39,24),polar(x,z,1.77,24)
    m.band(outer,outer,y+h-.74,y+h,brick)
    m.band(outer,inner,y+h,y+h,STONE)
    m.band(inner,inner,y+h,y+h-3,"332e2a")
    m.plane(Polygon(inner),y+h-3,"242222")
    m.shell(g,y,y+h,brick)
    m.beacons.append((x,y+h+.45,z,.65))
    record(m,g,"旧锅炉烟囱","收分砖烟道","1920s","west.chimney",1,"24边","耐火砖/钢箍",
           "独立石台，无公共入口","内衬开口、障碍灯","保留停用烟道","原六座锅炉房遗迹",height=h)


def _direction(option):
    return ("北","东","南","西")[round(option[-1]*2/pi)%4]


def industrial(m,revision=r):
    lots,stacks,roads = _layout(revision or r)
    for line,width in roads:
        p.road(m,line,width)
    p.tr.path(m,LineString([(1241,-3702),p.pin(18)]),5,lod=0)
    p.west.promenade(m,G(p.a.district["walk"]),p.P)
    pin = Point(1018,-4029)
    near = sorted((g.distance(pin),i) for i,g,use in lots if use=="工坊" and g.distance(pin)<150)
    flowers = {i:s for (_,i),s in zip(sorted(random.Random(15).sample(near,3)),(2,0,1))}
    for i,pt in stacks:
        _stack(m,i,pt)
    for i,g,use in lots:
        office = use=="厂务办公"
        loft = use=="LOFT"
        gallery = use=="展厅"
        style = "office" if office else "loft" if loft else "gallery" if gallery else "factory"
        pool = OFFICES if office else LOFTS if loft else tuple(SHEDS)[5:] if gallery else tuple(SHEDS)[:5]
        family = choose(m,g,tuple(pool))
        rng = random.Random(150000+i)
        brick = rng.choice(("c6a784","c6bba5","ac765b") if gallery else BRICK)
        accent = rng.choice(ACCENT)
        lo,base = m.range(g.segmentize(2))
        walls = list(_walls(g,5 if office else 8))
        obs = sh.union_all([h for j,h,_ in lots if j!=i]+[pt.buffer(5) for _,pt in stacks])
        main,dock = _access(m,g,walls,roads,obs,base)
        _apron(m,main,2.95)
        if dock:
            _apron(m,dock,4.7)
        if office:
            levels = rng.randint(4,8)
            podium = 1 if levels<6 else 2
            floors = [base]+[base+4.5+3.45*j for j in range(podium)]
        elif loft:
            levels = 4+i%3
            floors = [base]+[base+4.9+3.32*j for j in range(levels-1)]
        else:
            levels = 1
            floors = [base,base+(11.8+i%3 if gallery else 9.5+1.4*(i%3))]
        eave = floors[-1]
        bays = _skin(m,walls,floors,brick,accent,style,i%100,lo,main,dock)
        m.shell(g,base,eave,brick,4)
        roof_plan = g
        if office:
            x,z = g.centroid.coords[0]
            c,s = cos(.17),sin(.17)
            local = sh.union_all([sh.box(*b) for b in OFFICES[family]]).simplify(.001)
            roof_plan = affine_transform(local,[c,-s,s,c,x,z])
            m.plane(g.difference(roof_plan),eave,"807a6f",60)
            upper = [eave+3.45*j for j in range(levels-podium+1)]
            upper_walls = list(_walls(roof_plan,4.1 if i%2 else 5.3))
            for hole in roof_plan.interiors:
                for a,b in pairs(list(orient(Polygon(hole),-1).exterior.coords)[:-1]):
                    length,yaw = p.west.edge(a,b)
                    upper_walls.append((at(*a,yaw),yaw,length,max(1,round(length/4.6))))
            bays += " 上层 "+_skin(m,upper_walls,upper,brick,accent,style,i%100)
            for bounds in OFFICES[family]:
                m.shell(affine_transform(sh.box(*bounds),[c,-s,s,c,x,z]),eave,upper[-1],brick,4)
            eave = upper[-1]
        if office or loft:
            roof,rise = _flat(m,roof_plan,eave,family,brick)
        else:
            roof,rise = _shed(m,g,eave,family,brick)
        if i in flowers:
            rise = _flower(m,g,eave,flowers[i])-eave
            roof += "、珐琅花序"+str(flowers[i])
        entry = _direction(main)+"面玻璃门"
        if dock:
            entry += "、"+_direction(dock)+"面卷闸及防撞柱"
        record(m,g,use,family,"1950–70" if office else "1910–35",
               "Sunila" if office else "MASS MoCA / Foundry",levels,bays,
               brick+"砖/石楣/钢框/玻璃",entry,roof,
               "入口及梯屋翻修" if office else "保留装卸轨，插入玻璃门厅",
               "15号标注三座花艺工坊" if i in flowers else "",
               door=main[4],curb=main[5],access=main[4:6],height=eave+rise-base)
