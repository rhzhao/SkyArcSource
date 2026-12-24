"""East bank, Notes 16/19–21. R05/06,08–13,16,20–22. No hotel,
residential balconies, signature towers or legacy rooftop overlays (R14/21).
127 sites 4432 tower-0.25 and 4430 tower-0.19 bound the ordinary and tall
cases. The catalogue gives envelopes, not door positions. See eras.mass
(returned tiers and arcade) and city_fronts.street/rooftop (shaft interrupts
bays, independent lobby, peak light). Dates, tenants and conversions inferred.
https://www.som.com/projects/lever-house/ — low public base and transverse
office slab; here retain the street wall, recess glazing against coastal rain
and take the lift overrun through the roof. Other plans are local studies.
Street groups share the survey setback and granite sill, not a datum at
the crown. Gray sections below are independent of facade subdivision.
No in-engine comparison views or night lighting review in this module.
"""
from mesh import *
import revision148 as r
from register150 import choose, record
from math import ceil
from shapely.ops import nearest_points

p = r.prev
IRON, GRANITE, ZINC = '415057', 'c7bfb0', '77888a'


def _survey(m):
    # Keep the 148 stream isolated, including its discarded finish draws.
    mask = r.unite(r.north, r.cbd)
    lots = mask.difference(r.unite(r.unite(*r.streetnet).buffer(11),
        r.a.lake.buffer(31), r.east.buffer(32), r.arm.buffer(25), r.island_road.buffer(12)))
    sh.prepare(lots)
    rng = random.Random(19)
    occupied = []
    for scale in (40, 29, 20):
        for line in r.streetnet:
            for s in np.arange(12, line.length - 4, scale * .64):
                a, b = line.interpolate(s), line.interpolate(s + 2)
                yaw = atan2(b.y-a.y, b.x-a.x)
                for offset in (-1, 1, -2, 2):
                    w, d = scale*rng.uniform(.81, 1.18), scale*rng.uniform(.7, 1)
                    v = np.sign(offset)*(12+d/2+(abs(offset)-1)*(scale+5))
                    x, z = at(a.x, a.y, yaw)(0, v, 0)[::2]
                    g = r.cell(x, z, w, d, yaw)
                    if not lots.covers(g) or any(h.distance(g)<4 for h in occupied):
                        continue
                    lo, y = m.range(g)
                    if lo < 20 or y-lo > 4:
                        continue
                    occupied.append(g)
                    tower = scale > 22 and r.cbd.contains(Point(x,z))
                    if tower:
                        n = rng.randint(21,40)
                        rng.randrange(5)
                        rng.randrange(3)
                        rng.randint(3,7)
                    else:
                        rng.randrange(5)
                        n = rng.randint(6,15)
                    yield g, x, z, yaw, w, d, lo, y, tower, n


def _width(i):
    return 19.2 if i == 2 else 14 if i < 2 else 8.2


def _streets(m):
    outer = r.unite(r.north, r.cbd).buffer(8)
    m.trees = [t for t in m.trees if not outer.contains(Point(t[0],t[2]))]
    edges = []
    for i, line in enumerate(r.streetnet):
        width = _width(i)
        if line.distance(r.east) < 36 or line.distance(r.arm) < 29:
            def grade(x,z,s,L):
                dist = min(r.east.distance(Point(x,z)), r.arm.distance(Point(x,z)))
                return max(m.ground(x,z)+.28, 22.33+2.4*max(0,1-dist/65))
            rows = r.tr.frame(m,line,4,grade)
            r.tr.deck(m,rows,width,posts=43,channel=r.unite(r.east,r.arm).buffer(27))
            r.tr.strip(m,rows,-width/2,width/2,'000000',24 if width>12 else 25,road=True)
        else:
            r.road(m,line,width)
        edges.append(line.buffer(width/2,cap_style=2))
    return r.unite(*edges)


def _front(site, roads, obstacles, slope=0):
    g,x,z,yaw,w,d,*_ = site
    options = []
    for k in range(4):
        f = r.docks.Frame(None,x,z,yaw+k*pi/2)
        width, depth = (d,w) if k%2 else (w,d)
        door = f.xy(0,-depth/2)
        ray = LineString([door,f.xy(100*slope,-depth/2-100)])
        hits = roads.intersection(ray)
        if hits.is_empty:
            continue
        curb = nearest_points(Point(door),hits)[1].coords[0]
        path = LineString([door,curb])
        if any(h is not g and h.distance(path)<1.45 for h in obstacles):
            continue
        options.append((path.length,k,width,depth,door,curb,slope))
    return min(options) if options else None


# use, design year, wall, secondary metal, bay pitch, solid fraction, retrofit
_TYPES = {
    '石阶证券所': ('券商',1931,'caba9e','896744',3.18,.46,'铜门斗'),
    '砖翼印务楼': ('出版',1947,'975e4c','657271',3.05,.49,'换钢窗'),
    '横窗薄板': ('保险',1959,'d0cdbf','587b80',5.65,.14,'换中空玻璃'),
    '纵板公署': ('行政',1966,'b0b4ae','757060',3.15,.36,'入口加檐'),
    '十字研究所': ('研发',1974,'b99e87','634f45',3.55,.40,'增排风'),
    '后院双翼': ('会计',1981,'ad7863','59736e',3.4,.34,'庭院换窗'),
    '削角金融楼': ('银行',1987,'879995','b69257',3.8,.23,'黄铜门套'),
    '偏核电讯': ('通信',1992,'a8aeb0','335166',3.2,.32,'天线更新'),
    '双脊事务所': ('律所',1998,'8d999c','b3a181',3.6,.25,'设备整合'),
    '向阳梯田': ('设计',2006,'d5d1c6','73928a',4.1,.22,'更新防水'),
    '斜切船首': ('航运',2012,'7c939b','d5c6a9',4.25,.21,'海风挡板'),
    '叠院总部': ('咨询',2019,'adbbb4','92684f',4.7,.19,'增遮阳'),
}


def _sections(family,n,tall,lot):
    # Sections end at exclusive storey numbers. Local +v is the delivery side.
    podium = min(n-4, (2,3,4,3,2,1,3,4,2,2,3,4)[list(_TYPES).index(family)])
    podium = max(2,podium)+(lot%3) if tall else min(podium,2)
    def slab(l,b,h,t):
        return Polygon(rect((l+h)/2,(b+t)/2,h-l,t-b))
    def shape(*points):
        return Polygon(points)
    full = slab(0,0,1,1)
    yield 0,podium,full
    mid = (podium+n)//2
    # Keep the lift stack supported through every change of outline.
    # Vary the depth of the crown by parcel.
    cut = n-3-lot%4 if tall else n-2
    if tall and family == '石阶证券所':
        for i,j,a in [(podium,mid,.06),(mid,cut,.15),(cut,n-2,.24),(n-2,n,.32)]:
            yield i,j,slab(a,a,1-a,1-a)
    elif tall and family == '砖翼印务楼':
        yield podium,mid,full.difference(slab(.42,.51,1.1,1.1))
        yield mid,cut,slab(.04,.05,.94,.49)
        yield cut,n,slab(.04,.05,.41,.49)
    elif tall and family == '横窗薄板':
        core = slab(.64,.12,.88,.59)
        yield podium,cut,slab(.03,.36,.97,.85).union(core)
        yield cut,n,core
    elif tall and family == '纵板公署':
        yield podium,cut,slab(.14,.05,.62,.93).union(slab(.5,.45,.81,.84))
        yield cut,n,slab(.28,.45,.81,.84)
    elif tall and family == '十字研究所':
        yield podium,cut,slab(.29,.04,.71,.96).union(slab(.04,.3,.96,.7))
        yield cut,n,slab(.29,.04,.71,.96)
    elif tall and family == '后院双翼':
        yield podium,mid,full.difference(slab(.31,.39,.69,1.1))
        yield mid,cut,slab(0,0,.31,1).union(slab(0,0,1,.39))
        yield cut,n,slab(0,0,.31,.79)
    elif tall and family == '斜切船首':
        for i,j,x in [(podium,mid,.03),(mid,cut,.26),(cut,n,.51)]:
            yield i,j,shape((x,.34),(.78,.02),(.97,.18),(.97,.87),(x,.87))
    elif tall and family == '叠院总部':
        yield podium,mid,slab(.03,.06,.97,.91)
        yield mid,cut,slab(.03,.06,.71,.91)
        yield cut,n,slab(.03,.34,.71,.91)
    elif family == '石阶证券所':
        yield podium,mid,slab(.04,.04,.96,.96)
        yield mid,n-2,slab(.13,.13,.87,.87)
        yield n-2,n,slab(.26,.21,.74,.79)
    elif family == '砖翼印务楼':
        yield podium,n-1,full.difference(slab(.45,.55,1.1,1.1))
        yield n-1,n,slab(.03,.08,.44,.94)
    elif family == '横窗薄板':
        yield podium,n,slab(.02,.38,.98,.92)
    elif family == '纵板公署':
        yield podium,n,slab(.13,.03,.66,.97)
    elif family == '十字研究所':
        yield podium,n,slab(.28,0,.72,1).union(slab(0,.28,1,.72))
    elif family == '后院双翼':
        yield podium,n,full.difference(slab(.34,.48,.66,1.1))
    elif family == '削角金融楼':
        for i,j,a,b in [(podium,cut,.03,.23),(cut,n,.17,.36)]:
            yield i,j,shape((b,a),(1-b,a),(1-a,b),(1-a,1-b),
                            (1-b,1-a),(b,1-a),(a,1-b),(a,b))
    elif family == '偏核电讯':
        yield podium,cut,slab(.02,.07,.98,.66).union(slab(.55,.61,.93,.97))
        yield cut,n,slab(.55,.20,.93,.97)
    elif family == '双脊事务所':
        yield podium,n,slab(.02,.06,.44,.94)
        yield podium,n-max(1,(n-podium)//4),slab(.56,.06,.98,.94)
    elif family == '向阳梯田':
        for k in range(4):
            yield podium+(n-podium)*k//4,podium+(n-podium)*(k+1)//4,slab(.04,.02+.15*k,.96,.98)
    elif family == '斜切船首':
        yield podium,n,shape((.03,.31),(.78,.02),(.97,.18),(.97,.87),(.03,.87))
    else:
        yield podium,mid,slab(.02,.05,.98,.91)
        yield mid,n-1,slab(.05,.09,.95,.61)
        yield n-1,n,slab(.08,.12,.59,.60)


def _walk(f,depth,length,y,slope):
    # Follow grade even for second-row lots. Stone cheek walls close the fill.
    m = f.m
    previous = None
    centreline = []
    for t in np.linspace(0,length,ceil(length/1.2)+1):
        v = -depth/2-t
        centreline.append(f.xy(slope*t,v))
        row = []
        for side in (-1,1):
            u = side*1.14+slope*t
            ground = m.ground(*f.xy(u,v))
            h = max(ground+.17, y-.14*t) if t else y
            if t == length:
                h = ground+.285
            row.append((f.p(u,v,h),f.p(u,v,ground-.25)))
        if previous:
            m.face([previous[0][0],previous[1][0],row[1][0],row[0][0]],GRANITE,46)
            for a,b in zip(previous,row):
                m.face([a[0],b[0],b[1],a[1]],'918579',48)
        previous = row
    return centreline


def _address(face,u,y,number):
    # Cast enamel plate and raised digits on the right jamb.
    face.box(u,-.046,y,.32,.092,.27,IRON,33,1)
    for j,digit in enumerate(f'{number:03d}'):
        x = u+(j-1)*.094
        mask = (63,6,91,79,102,109,125,7,127,111)[int(digit)]
        for bit,(dx,dy) in enumerate(((0,2),(1,1),(1,-1),(0,-2),(-1,-1),(-1,1),(0,0))):
            if mask & (1<<bit):
                face.box(x+.032*dx,-.10,y+.135+.046*dy,
                         .014 if dx else .072,.016,.083 if dx else .013,GRANITE,33,2)


def _wall(f,a,b,first,last,levels,style,shade,mechanical,number):
    # Each wall runs left to right seen from outside. No backing wall across
    # glass. The four returns run all the way from masonry to the glazing.
    use,year,wall,metal,pitch,solid,change = style
    m = f.m
    dx,dz = b[0]-a[0],b[1]-a[1]
    span = hypot(dx,dz)
    front, rear = dx/span>.85, dx/span<-.85
    face = r.docks.Frame(m,*f.xy(*a),f.a+atan2(dz,dx))
    side = not (front or rear)
    sun = cos(face.a-.65) > 0
    count = max(1,round(span/(pitch*(1.24 if side else 1))))
    if first == 0 and (front or rear):
        count = max(3,count//2*2+1)
    step = span/count
    def plane(l,h,y,t,col,depth=0,mat=0):
        m.face([face.p(l,depth,y),face.p(l,depth,t),
                face.p(h,depth,t),face.p(h,depth,y)],col,mat)

    # Project masonry piers and solar fins beyond the reveal.
    if pitch < 5:
        projection = .56 if sun and year>=1960 else .24
        for j in range(1,count):
            if rear and j in (count//2,count//2+1):
                continue
            face.box(j*step,-projection/2,levels[first],min(.52,step*solid*.78),
                     projection,levels[last]-levels[first],wall)
    for i in range(first,last):
        y,t = levels[i:i+2]
        base = i == 0
        top = i == len(levels)-2
        skin = GRANITE if base else metal if top else wall
        if i == mechanical:
            plane(0,span,y,t,IRON)
            for j in range(1,8):
                face.box(span/2,-.105,y+j*(t-y)/8,span,.21,.12,metal,33,1)
            continue
        sill = y+(.19 if base else .62 if top else 1.16 if pitch>5 else .84)
        head = t-(.72 if base else .61 if i==last-1 else .42)
        plane(0,span,head,t,skin)
        if pitch>5 or base or i==last-1 or i==mechanical-1:
            reach = .68 if i==mechanical-1 else .44 if sun else .26
            face.box(span/2,-reach/2,head,span,reach,min(.38,t-head),skin)
        if i == last-1:
            face.box(span/2,-.14,t-.23,span,.28,.23,metal,33)
        for j in range(count):
            center = j == count//2
            shop = base and front and abs(j-count//2)==1 and count>=5
            entry = base and center and (front or rear) or shop
            service = rear and center
            stair = rear and j == count//2-1
            l,h = j*step,(j+1)*step
            shaft = side and count>=3 and j==(0 if dz>0 else count-1)
            if (service or shaft) and not base:
                depth = .64 if shaft else .38
                face.box((l+h)/2,-depth/2,y,step,depth,head-y,wall)
                face.box((l+h)/2,-depth*.5,head,step,depth,t-head,metal)
                if i%3==1:
                    for k in range(4):
                        face.box((l+h)/2,-depth-.075,y+1+k*.16,step*.55,.15,.09,IRON,33,1)
                continue
            cut = .19 if base else .68 if stair else min(.58,solid+.12) if rear else solid
            margin = max(.36,step*cut/2)
            left,right = l+margin,h-margin
            low = y if entry else sill
            depth = .57 if entry else .38 if base or year<1955 else .34 if sun or rear else .28
            plane(l,left,y,head,skin)
            plane(right,h,y,head,skin)
            if not entry:
                plane(left,right,y,low,skin)
            opening = [(left,low),(left,head),(right,head),(right,low)]
            for start,end in pairs(opening):
                u,v = start
                x,z = end
                m.face([face.p(u,0,v),face.p(u,depth,v),face.p(x,depth,z),
                        face.p(x,0,z)],GRANITE if v==z==low else metal,33)
            glass = shade[(j//3+i//4)%len(shade)]
            plane(left,right,low,head,IRON if entry and rear else glass,
                  depth,33 if entry and rear else 37 if base else 32)
            mid = (l+h)/2
            if entry and rear:
                for k in range(1,10):
                    face.box(mid,depth-.05,y+.32*k,right-left,.10,.06,ZINC,33,1)
                apron = Polygon(rect(*face.xy(mid,-.68),right-left+.4,1.36,face.a))
                m.prism(apron,min(y-.3,m.range(apron)[0]),y,GRANITE,48)
            else:
                if not stair:
                    face.box(mid,depth-.05,low,.084,.10,head-low,IRON,33,1)
                if base:
                    face.box(mid,depth-.06,y+2.55,right-left,.12,.11,metal,33,1)
                if entry:
                    reach = 1.02 if shop else 1.88
                    face.box(mid,-reach/2,y+3.05,right-left+.52,reach,.19,metal,33)
                    if not shop:
                        for edge in (left,right):
                            face.box(edge,-.47,y,.28,.94,3.05,GRANITE,48)
                            face.box(edge,-1.28,y+2.85,.16,1.22,.20,IRON,33)
                    if shop:
                        face.box(mid,-.44,y-.24,right-left,.88,.24,GRANITE,48)
                    for sign in (-1,1):
                        face.box(mid+sign*.19,depth-.15,y+.88,.05,.10,.51,GRANITE,33,2)
                    _address(face,right+.18,y+1.38,number+j-count//2)
                elif not stair:
                    lip = .51 if year>=2012 and front else .13
                    face.box(mid,-lip/2,low-.095,right-left+.12,lip,.095,GRANITE,48,1)
    return count


def _roof(f,plan,y,family,index,tall,lot):
    from shapely.ops import polylabel
    # Inscribed service zone keeps plant clear of court corners and setbacks.
    c = polylabel(plan,tolerance=.15)
    radius = c.distance(plan.boundary)
    roof = f.offset(c.x,c.y)
    for a,b in pairs(contour(plan)):
        f.m.beam(f.p(*a,y+.48),f.p(*b,y+.48),.19,.96,ZINC,33,0)
    # Both court wings have independent, full-length barrel vaults. The
    # north service bay occupies the remaining strip beyond the last rib.
    if family=='双脊事务所' and not tall:
        u0,v0,u1,v1 = plan.bounds
        a = (u1-u0)*.45
        x = (u1+u0)*.5
        height = min(a*.84,5.)
        start,end = v0+.65, v1-max(2.4,(v1-v0)*.12)
        f.box(x,(start+end)*.5,y,2*a,end-start,.55,GRANITE,48)
        f.box(x,(end+v1)*.5,y,1.18*a,v1-end-.45,1.97,IRON,33,top=ZINC)
        steps = max(4,ceil((end-start)/3.6))
        arc = [(x+a*cos(i*pi/14), y+.55+height*sin(i*pi/14)) for i in range(15)]
        for j,((u,t),(v,w)) in enumerate(zip(arc,arc[1:])):
            f.m.face([f.p(u,start,t),f.p(u,end,t),f.p(v,end,w),f.p(v,start,w)],'70969d',37)
            for b in (start,end):
                f.m.face([f.p(x,b,y+.55),f.p(u,b,t),f.p(v,b,w)],'567479',32)
            for b in np.linspace(start,end,steps+1):
                f.beam((u,b,t+.04),(v,b,w+.04),.16,'b9b6a6',0)
            if j%2==0:
                f.beam((u,start,t+.05),(u,end,t+.05),.11,IRON,0)
        return y+max(2.,height+.68),'全长弧形玻璃屋顶与端部设备间'
    h = 2.45 if index%3 else 3.25
    roof.box(0,.26*radius,y,radius,.55*radius,h,IRON,33,top=ZINC)
    for k in range(4):
        roof.box(0,-.015*radius-.045,y+.54+k*.36,.8*radius,.09,.12,ZINC,33,1)
    vault = radius>4.8 and family in ('石阶证券所','砖翼印务楼','双脊事务所','十字研究所')
    if vault:
        kind = '采光厅'
    elif family in ('向阳梯田','后院双翼','纵板公署'):
        for u in (-.45,0,.45):
            roof.box(u*radius,-.44*radius,y,.36*radius,.46*radius,.37,'536643',0,top='839764')
        kind = '植床'
    elif index%3 == 0:
        for u in (-.34,.34):
            roof.drum(u*radius,-.42*radius,y,.22*radius,.76,ZINC)
            roof.drum(u*radius,-.42*radius,y+.76,.18*radius,.10,IRON)
        kind = '双排风机'
    elif index%3 == 1:
        for v in (-.32,-.62):
            roof.box(0,v*radius,y,radius,.19*radius,.57,'485d64',33)
            roof.box(0,v*radius,y+.57,radius,.19*radius,.10,'7fadb0',37)
        kind = '双排天窗'
    else:
        for u in (-.45,0,.45):
            roof.box(u*radius,-.44*radius,y,.36*radius,.46*radius,.37,'536643',0,top='839764')
        kind = '耐风植床'
    if vault:
        # A vaulted reading room on the street half of the roof. Two
        # glazed ends, zinc ribs and a small clerestory over the archive.
        v = -.425*radius
        a, length = .31*radius, 1.24*radius
        z0 = y+.42
        roof.box(0,v,y,length,2*a,.42,GRANITE,48)
        arc = [(v+a*cos(i*pi/10),z0+a*.77*sin(i*pi/10)) for i in range(11)]
        for (u,h0),(w,h1) in zip(arc,arc[1:]):
            f.m.face([roof.p(s*length/2,b,t) for s,b,t in
                      [(-1,u,h0),(1,u,h0),(1,w,h1),(-1,w,h1)]],'627d79',37)
            for s in (-1,1):
                f.m.face([roof.p(s*length/2,b,t) for b,t in [(v,z0),(u,h0),(w,h1)]],'486461',32)
            for j in range(6):
                x = length*(j/5-.5)
                roof.beam((x,u,h0+.04),(x,w,h1+.04),.14,'b3b4a6',0)
        kind = '拱顶采光厅'

    elif radius>4.8 and family in ('向阳梯田','后院双翼','纵板公署'):
        for u in (-.45,0,.45):
            for j in (-1,0,1):
                roof.drum(u*radius+j*radius*.096,-.44*radius,y+.37,.087,1.05,'634933',lod=1)
                roof.drum(u*radius+j*radius*.096,-.44*radius,y+.72,
                          min(.88,radius*.13),1.2+.3*cos(j+lot),'597544',.21,0)
        kind = '屋顶花园与防风矮松'
    light = roof.offset(0,.26*radius)
    if vault and .56+a*.77>h:
        h = .56+a*.77
        light = roof.offset(0,-.425*radius)
    if tall and family in ('削角金融楼','斜切船首','叠院总部','双脊事务所'):
        # Perimeter truss sprung from the parapet. The shipping offices
        # rise towards the bow, the two law wings have separate cornices.
        x0,_,x1,_ = plan.bounds
        crest = 5.6 + lot%4
        def rise(a):
            return crest*(1-.58*(a[0]-x0)/(x1-x0)) if family=='斜切船首' else crest
        for a,b in pairs(contour(plan)):
            steps = ceil(hypot(b[0]-a[0],b[1]-a[1])/5)
            for k in range(steps):
                u,v = (np.array(a)+(np.array(b)-a)*t/steps for t in (k,k+1))
                f.box(*u,y,.43,.43,rise(u),IRON,33)
                f.m.beam(f.p(*u,y+rise(u)),f.p(*v,y+rise(v)),.54,.72,ZINC,33,0)
                if family=='削角金融楼':
                    f.m.beam(f.p(*u,y+.8),f.p(*v,y+rise(v)),.28,.32,IRON,33,0)
        kind += '及开放钢架'
        h = crest+.36
        light = f.offset(*max(contour(plan),key=rise))
    if family == '偏核电讯':
        roof.drum(0,.26*radius,y+h,.19,8.5,IRON,.075,0)
        h += 8.5
        kind += '及天线'
    if y+h>=78:
        light.drum(0,0,y+h,.13,.42,IRON,lod=0)
        light.drum(0,0,y+h+.42,.16,.24,'fc4933',lod=0)
        f.m.beacons.append((*light.p(0,0,y+h+.66),.75))
        h += .66
        kind += '顶灯'
    return y+h,kind


def _terrace(f, exposed, y, family, salt):
    # Clipped soil beds follow every exposed edge on each setback. The
    # perimeter doubles as a maintenance walk, clear of the next storey.
    if family in ('后院双翼','偏核电讯','砖翼印务楼','向阳梯田','纵板公署','石阶证券所'):
        for patch in parts(exposed.buffer(-.9, join_style=2)):
            if patch.area < 16:
                continue
            for level,offset in enumerate((0.,1.45,3.35)):
                for bed in parts(patch.buffer(-offset,join_style=2)):
                    if bed.area<4: continue
                    poly=Polygon([f.xy(*a) for a in contour(bed)],
                                 [[f.xy(*a) for a in ring.coords] for ring in bed.interiors])
                    f.m.prism(poly,y+.41*level,y+.41*(level+1),'8a806f',48,
                              ('758856','5b7345','47643b')[level],0)
            for j,(u,v) in enumerate(sh.get_coordinates(sh.segmentize(patch.exterior,3.6))[:-1]):
                if j%3==0: continue
                q=patch.representative_point()
                u,v=u*.68+.32*q.x,v*.68+.32*q.y
                if not patch.covers(Point(u,v)):continue
                h=1.4+.54*cos(j+salt)
                f.drum(u,v,y+.32,.11,1.5,'66462e',lod=1)
                f.drum(u,v,y+1.33,.82,h,'43613a',.25,0)
                f.drum(u,v,y+1.33+h*.53,.57,h*.94,'537949',.06,0)
        return
    for patch in parts(exposed.buffer(-1.8, join_style=2)):
        if patch.area < 28:
            continue
        x,z,w,d,yaw = basis(patch)
        planting = family in ('后院双翼','偏核电讯','向阳梯田','纵板公署','石阶证券所')
        for k,u in enumerate(np.arange(-d/2+1.9,d/2-1.5,4.2)):
            pos = at(x,z,yaw+pi/2)(u,0,0)[::2]
            if not patch.covers(Polygon(rect(*pos,3.5,1.65,yaw+pi/2))):
                continue
            q = r.docks.Frame(f.m,*f.xy(*pos),f.a+yaw+pi/2)
            if planting:
                q.box(0,0,y,3.48,1.63,.47,'97826c',48,top='566541')
                for j in (-1,0,1):
                    h = 1.1+.53*cos(k*3+j+salt)
                    q.drum(j,0,y+.47,.085,.55,'60422e',lod=1)
                    q.drum(j,0,y+.68,.56,h,('466343','5a814f','476245')[j+1],.21,0)
                    q.drum(j,0,y+.68+h*.65,.41,h*.77,'577c4b',.08,0)
            else:
                # North lights and standing seams above the production floors.
                q.box(0,0,y,3.4,1.57,.48,'7b8985',33)
                for side in (-1,1):
                    q.m.face([q.p(a,b,t+y) for a,b,t in [(-1.7,0,1.21),(1.7,0,1.21),
                        (1.7,side*.785,.48),(-1.7,side*.785,.48)]],'4c6d77' if side==1 else '627677',37 if side==1 else 33)
                    q.m.face([q.p(side*1.7,b,t+y) for b,t in [(-.785,.48),(.785,.48),(0,1.21)]],ZINC,33)
                q.beam((-1.7,0,y+1.25),(1.7,0,y+1.25),.09,IRON,0)


def _build(m,site,access,number):
    g,x,z,yaw,_,_,lo,y,tall,n = site
    distance,k,w,d,door,curb,slope = access
    f = r.docks.Frame(m,x,z,yaw+k*pi/2)
    family = choose(m,g,tuple(_TYPES))
    if getattr(m,'revision152',False):
        # Keep the surveyed addresses and neighbours' 151 silhouettes.
        family = m.east_styles[round(x,3),round(z,3)]
    style = _TYPES[family]
    use,year,wall,metal,*_,change = style
    rng = random.Random(zlib.crc32(g.wkb))
    shade = rng.choice([('415966','516b76'),('355960','45646b'),('48585e','57656b')])
    lot = zlib.crc32(g.wkb)
    # Reflect the tower about the lobby axis, leaving both doors on axis.
    if tall and lot & 8:
        w = -w
    sections = [(i,j,Polygon([((u-.5)*w,(v-.5)*d) for u,v in contour(poly)]))
                for i,j,poly in _sections(family,n,tall,lot) if i<j]
    height = (3.88 if tall else 3.34)*n
    lobby = 4.65 if tall else 4.29
    levels = [y]+list(np.linspace(y+lobby,y+height,n))
    mechanical = -1
    if tall:
        mechanical = sections[0][1]-1 if year<1970 else n-4 if year<1990 else n//2
    centreline = _walk(f,d,distance/hypot(1,slope),y,slope)
    m.prism(g,lo,y,IRON,48,cap=False)
    spans, roofs, peak = [], [], y
    for i,j,plan in sections:
        ring = contour(plan)
        world = Polygon([f.xy(*a) for a in ring])
        m.shell(world,levels[i],levels[j],wall)
        bays = [_wall(f,a,b,i,j,levels,style,shade,mechanical,number) for a,b in pairs(ring)]
        spans.append(f'{i+1}-{j}F '+ '/'.join(map(str,bays)))
        m.plane(world,levels[j],ZINC,33)
        above = [upper for low,_,upper in sections if low==j]
        if above and tall:
            _terrace(f,plan.difference(r.unite(*above)),levels[j],family,lot)
            # Stop terrace guards where the upper wall continues flush.
            edge = plan.boundary.difference(r.unite(*above).buffer(.08))
            for line in getattr(edge,'geoms',[edge]):
                points = list(line.coords)
                for a,b in zip(points,points[1:]):
                    m.beam(f.p(*a,levels[j]+.49),f.p(*b,levels[j]+.49),.22,.98,wall,0,0)
        if not above:
            top,kind = _roof(f,plan,levels[j],family,list(_TYPES).index(family),tall,lot)
            peak = max(peak,top)
            roofs.append(kind)
    direction = round(f.a*180/pi)%360
    record(m,g,use+'及首层商铺',family,year+rng.randrange(5),
           '127 tower-0.19 / tower-0.25；SOM Lever House 裙楼',
           f'{n}层 大堂{lobby}m 裙楼{sections[0][1]}层'+
           (f' 设备{mechanical+1}层' if tall else ''),'; '.join(spans),
           f'墙{wall} 金属{metal} 玻璃{shade} 花岗岩{GRANITE}',
           f'E{number:03d} 正门方位{direction}° 后勤{(direction+180)%360}° 卷门旁窄梯窗及排风井',
           '/'.join(roofs),change,door=door,curb=curb,height=round(peak-y,2),access=centreline)


def eastside(m):
    roads = _streets(m)
    sites = list(_survey(m))
    obstacles = [site[0] for site in sites]
    high = sum(site[-2] for site in sites)
    assert (len(sites),high)==(114,30)
    if getattr(m,'revision152',False):
        import csv
        with (r.ROOT/'reports/world150/inventory.csv').open(encoding='utf-8-sig') as f:
            m.east_styles={(float(b['x']),float(b['z'])):b['family'] for b in csv.DictReader(f)}
    for index,site in enumerate(sites,1):
        if getattr(m,'revision152',False):
            key = round(site[1]), round(site[2])
            if key in {(3189,-3193),(3186,-3154),(3181,-3113),(3119,-3129),(3101,-3388),(3079,-3550)}:
                continue
            if key in {(3183,-3327),(3190,-3290)}:
                site=(*site[:-1],(site[-1]+1)//2)
        access = _front(site,roads,obstacles)
        if not access:
            access = min(opt for s in range(-35,36) if s and
                         (opt := _front(site,roads,obstacles,s/10)))
        _build(m,site,access,3*index)
    print('east',len(sites),'towers',high)
