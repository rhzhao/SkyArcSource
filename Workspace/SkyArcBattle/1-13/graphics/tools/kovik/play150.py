"""Kovik / Tivoli gardens, north bank. Design assumptions, not a historic survey.

127 catalog/sites127.csv: kit@2025.40/-2442.17 and tower-0.1 give local
scale only. No separate concession or ride drawings there. The deleted
anchor-wheel.0 parcel remains open. leisure.py is the direct precedent:
8x5 single-storey counters with painted window panels, a box platform pair
under a striped lid, a flared lookout. Retain its surveyed spline, bank
calculation, horse carving and construction helpers. Replace the station
with a through shed on trestles, the tower with a glazed lantern and the
shops with nine real counter sections. Ground plans and dates are inferred.
References for programme and ride grouping, not measured dimensions:
https://www.tivoli.dk/en/rides/the-little-dragon
https://www.liseberg.se/en/park/rides-attractions/helix/
R01-05, R12, R15-16, R18-19, R22-23, R25-26. No housing, parking or
office crowns. Local structural details are mesh geometry. No animated
mechanisms, interiors behind service walls or matched 127 camera renders.
"""
from scipy.interpolate import CubicSpline, PchipInterpolator
from shapely.ops import substring, nearest_points
from mesh import *
import revision148 as r
from register150 import choose, record

p = r.prev
_join, _rod = r.leisure._join, r.leisure._rod
SNOW, GOLD, IRON, TEAL, RED = 'fff0ce', 'ecad39', '293f4b', '146875', 'bc4235'
LIGHT, WOOD, BLUE = 'ffe3a0', '995838', '487886'


def _rail(m, a, b, h=1.08, color=TEAL):
    a, b = np.array(a), np.array(b)
    for t in np.linspace(0, 1, 1+int(np.ceil(np.linalg.norm(b-a)/1.9))):
        u = a+t*(b-a)
        m.beam(u, u+[0,h,0], .075,.075,color,33,2)
    for level in (.43,h):
        m.beam(a+[0,level,0], b+[0,level,0], .082,.082,color,33,1)


def _local(m, x, z, y, yaw):
    q = at(x,z,yaw)
    def block(u,v,h,w,d,t,col,mat=0,lod=0):
        a,b,c = q(u,v,y+h)
        m.box(a,c,b,w,d,t,col,mat,yaw,lod)
    return block, lambda u,v,h: q(u,v,y+h)


def _coaster(m, plan, walks):
    # Round off the kink at the station before fitting the periodic centreline.
    # The two passes over the same point at 450 and 774 m differ by 22 m.
    route = np.array(G(plan['coaster']).coords[:-1])
    def turn(t):
        return (1-t)**2*route[-2]+2*t*(1-t)*route[0]+t*t*route[2]
    route = np.vstack([turn(.5),turn(.75),route[2:-1],turn(.25),turn(.5)])
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(route,axis=0),axis=1))]
    count = 768
    t = np.arange(count)*s[-1]/count
    spline = CubicSpline(s, route, bc_type='periodic')
    x,z = spline(t).T
    dx,dz = spline(t,1).T
    ax,az = spline(t,2).T
    height = PchipInterpolator(
        [0, 18, 107, 131, 193, 253, 308, 351, 396, 450, 502, 541, 581, 619, 655, 690, 774, 817, s[-1]],
        [5.4, 7, 45, 48, 7, 32, 8, 21, 12, 28, 6, 17, 8, 18, 9, 16, 6, 5.4, 5.4])
    ground = m.ground(x[0],z[0])
    y = ground+height(t)
    C = np.column_stack([x,y,z])
    F = np.column_stack([dx,height(t,1),dz])
    F /= np.linalg.norm(F,axis=1)[:,None]
    B = np.column_stack([-dz, np.zeros(count),dx])
    B /= np.linalg.norm(B,axis=1)[:,None]
    N = np.cross(B,F)
    # Signed curvature determines roll. Ease out of banking on the brake run.
    angle = np.arctan(16*(dx*az-dz*ax)/np.hypot(dx,dz)**3).clip(-.84,.84)
    angle *= np.clip(np.minimum(t, s[-1]-t-35)/15,0,1)
    cs, sn = np.cos(angle[:,None]), np.sin(angle[:,None])
    R, U = B*cs-N*sn, B*sn+N*cs

    def point(i, r, h, f=0):
        return C[i]+r*R[i]+h*U[i]+f*F[i]

    # Continuous paired steel rails with a larger orange spine below.
    for off, h, radius, color, sides in [(0,-.99,.47,'155361',6),
                                         (-.89,0,.16,'e7a33b',4),(.89,0,.16,'e7a33b',4)]:
        rings = [C+(off+u)*R+(h+v)*U for u,v in polar(0,0,radius,sides,pi/4)]
        sections = list(zip(*rings))
        for a,b in pairs(sections):
            _join(m,a,b,[color],33)
    for i in range(count):
        _rod(m,point(i,-1,-.17),point(i,1,-.17),.115,'e37135')
        for side in (-1,1):
            _rod(m,point(i,side*.72,-.18),point(i,0,-1),.094,RED)
        if 22 < t[i] < 122:
            for off in (-1.54,1.54):
                m.beam(point(i,off,-.26),point(i+1,off,-.26),.81,.12,IRON,33,1)
                m.beam(point(i,off*1.23,.86),point(i+1,off*1.23,.86),.075,.075,SNOW,33,1)
                if i%2==0:
                    _rod(m,point(i,off*1.23,-.32),point(i,off*1.23,.86),.045,SNOW)
                    _rod(m,point(i,0,-.9),point(i,off*1.23,-.32),.075,IRON)
    loop = walks
    for i in range(0,count,10):
        # Do not put supports through the lower track or across the public walk.
        idx = (np.abs(t-t[i])>18) & (np.abs(t-t[i])<s[-1]-18)
        if 809 < t[i] < 845 or np.min(np.hypot(x[idx]-x[i],z[idx]-z[i])) < 6:
            continue
        top = point(i,0,-1.15)
        spread = min(5.8, (y[i]-ground)*.15)
        offsets = [-spread,spread]
        for sign in (-1,1):
            base = C[i]+sign*spread*B[i]
            if Point(*base[::2]).distance(loop)<1.25:
                offsets = [-sign*1.3,-sign*max(spread,3.25)]
                break
        if any(Point(*(C[i]+off*B[i])[::2]).distance(loop)<1.1 for off in offsets):
            continue
        feet = []
        for off in offsets:
            base = C[i]+off*B[i]
            base[1] = m.ground(*base[::2])
            feet.append(base)
            m.box(base[0],base[2],base[1]-.3,1.55,1.55,1.14,'b2aca2',lod=2)
            _rod(m,base,top,.29,'365866',0)
        if spread>2.45:
            left,right = feet
            _rod(m,.55*left+.45*top,.55*right+.45*top,.23,'4e7680')
            _rod(m,left,.55*right+.45*top,.15,'4e7680',1)
            _rod(m,right,.55*left+.45*top,.15,'4e7680',1)
    # A six-car train over the crest. Each car uses its own tangent and roll.
    def car(i, lateral, vertical, fore, w, h, length, color, lod=0):
        lo = [point(i,lateral+u,vertical+v,fore-length/2) for u,v in rect(0,0,w,h)]
        hi = [p+F[i]*length for p in lo]
        _join(m,lo,hi,[color],33,lod)
        m.face(lo,color,33,lod)
        m.face(hi[::-1],color,33,lod)

    for j in range(6):
        i = int(np.argmin(abs(t-144))) - 2*j
        car(i,0,.42,0,2.27,.65,2.08,RED)
        car(i,0,.85,.79,2.18,.37,.41,SNOW)
        for side in (-1,1):
            car(i,side*.5,1.18,-.65,.84,1.12,.28,'28394b',2)
            car(i,side*.5,.86,-.21,.8,.32,.76,'324b5c',2)
            car(i,side*1,1,0,.22,.58,2.03,TEAL,2)

    i = int(np.argmin(abs(t-828)))
    _station(m,x[i],z[i],ground,atan2(dz[i],dx[i]))


def _station(m,x,z,y,yaw):
    # Forward points west. The south flight leads to the avenue.
    b,q = _local(m,x,z,y,yaw)
    g = Polygon(rect(x,z,30,11,yaw))
    family = choose(m,g,['Helix through truss'])
    for side in (-1,1):
        b(0,side*3.53,5.21,30,3.94,.55,WOOD)
        b(0,side*1.77,5.76,30,.24,.04,GOLD)
        for u in range(-14,15,7):
            for v in (2.1,5.18):
                b(u,side*v,-.55,1,1,1.18,'ab9e8d')
                b(u,side*v,.63,.38,.38,4.58,IRON,33)
            b(u,side*5.18,5.76,.29,.29,4.38,TEAL,33)
            _rod(m,q(u,side*5.18,9.8),q(u,0,12.58),.17,SNOW,0)
            if u<14:
                for h1,h2 in ((.7,5.2),(5.2,.7)):
                    _rod(m,q(u,side*5.18,h1),q(u+7,side*5.18,h2),.105,TEAL,1)
        for u1,u2 in ((-15,7),(11,15)):
            _rail(m,q(u1,side*5.45,5.76),q(u2,side*5.45,5.76))
        for u in (-15,15):
            _rail(m,q(u,side*1.58,5.76),q(u,side*5.45,5.76))
        for k in range(32):
            top = 5.76-k*.175
            b(9,side*(5.66+.31*k),top-.21,4,.31,.21,'c3b19b')
        for u in (7.08,10.92):
            start,end = q(u,side*5.5,5.76),q(u,side*15.42,.17)
            _rail(m,start,end)
            m.beam(np.array(start)-[0,.26,0],np.array(end)-[0,.26,0],.24,.43,IRON,33,0)
        b(9,side*10.46,-.45,.43,.43,3.18,IRON,33)
        b(9,side*10.46,2.71,4.15,.34,.28,IRON,33)
        if side<0:
            for group in range(6):
                u = -6.5+group*2.32
                _rail(m,q(u,side*1.94,5.76),q(u,side*4.15,5.76),.96,RED)
                b(u+1.16,side*1.93,6.59,2.14,.09,.12,GOLD,33,1)
        b(0,side*5.18,9.78,31,.38,.42,RED,33)
        for k in range(10):
            u = k*3.1-13.95
            m.beam(q(u,side*6,9.72),q(u,0,12.9),3.1,.23,TEAL if k%5 else BLUE,33,0)
            m.beam(q(u-1.55,side*6,9.86),q(u-1.55,0,13.04),.09,.09,GOLD,33,1)
    for u in range(-14,15,7):
        b(u,0,9.71,.26,10.55,.28,IRON,33)
        for v in (-2,0,2):
            b(u,v,9.99,.16,.16,2.58-abs(v)*.53,SNOW,33)
    b(0,0,13,31,.34,.24,RED,33)
    door = q(9,-5.5,0)[::2]
    curb = q(9,-15.42,0)[::2]
    record(m,g,'过山车站',family,'2008','Liseberg Helix',1,4,'钢桁架/木台',
           '南入北出，台下交叉撑','折板双坡',door=door,curb=curb,access=(door,curb),height=13.24)


def _crown(m,x,z,y,radius,col):
    def ring(rad,h):
        return [lift(pt,y+h) for pt in polar(x,z,rad,36)]
    _join(m,ring(radius,-1.18),ring(radius,0),[col,GOLD,col],33)
    _join(m,ring(radius,0),ring(radius*.31,4.9),[col,SNOW],33)
    _join(m,ring(radius*.31,4.9),ring(radius*.31,6.2),[GOLD,TEAL],33)
    m.cyl(x,z,y+6.2,radius*.32,2.9,col,33,n=36,r2=0)
    for i,(a,b) in enumerate(pairs(ring(radius,-1.18))):
        mid = (np.array(a)+b)*.5
        m.face([a,b,mid-[0,.73,0]],SNOW if i%2 else col,33,1)
        _rod(m,ring(radius,0)[i],ring(radius*.31,4.9)[i],.088,GOLD,1)
        m.cyl(a[0],a[2],a[1]-.16,.18,.33,LIGHT,47,2,8)
    m.cyl(x,z,y+9,.13,2.5,GOLD,33,n=8)
    m.face([(x,y+11.5,z),(x+2.7,y+10.75,z),(x,y+10,z)],RED,33)


def _carousel(m,x,z,y):
    m.cyl(x,z,y,20.8,.52,'986238',33,n=48)
    m.cyl(x,z,y+.5,20.9,.18,GOLD,33,n=48)
    m.cyl(x,z,y+.67,20.6,.19,'d4aa79',n=48)
    m.cyl(x,z,y+.85,5.1,18.25,TEAL,33,n=24)
    for h in (1,2.5,6.9,8.4):
        m.cyl(x,z,y+h,5.33,.32,GOLD,33,n=24)
    for a,b in polar(x,z,7.5,12):
        m.cyl(a,b,y+.8,.25,16.7,SNOW,33,2,8)
        _rod(m,(a,y+8,b),(x+2.88*(a-x),y+11.66,z+2.88*(b-z)),.18,GOLD)
    _crown(m,x,z,y+11.7,21.7,RED)
    for i in range(24):
        q = at(x,z,tau*i/24)
        _rod(m,q(5,0,y+7.8),q(21.7,0,y+11.55),.135,TEAL,1)
        _rod(m,q(5,0,y+16.4),q(21.7,0,y+11.55),.105,WOOD,1)
        m.beam(q(5.09,-.45,y+2.6),q(5.09,.45,y+2.6),.1,3.4,BLUE,37,1)
    # Two offset ranks of leaping horses, with individual saddle blankets.
    for row,(r,n) in enumerate(((16.8,18),(11.8,12))):
        for i,(a,b) in enumerate(polar(x,z,r,n,.13*row)):
            yaw = atan2(b-z,a-x)+pi/2
            q = at(a,b,yaw)
            h = y+2.66+(i%3)*.39
            coat = [SNOW,'945738','373944','d0aa77'][i%4]
            blanket = [TEAL,RED,GOLD][i%3]
            m.cyl(a,b,y+.84,.096,12.46+1.64*row,GOLD,33,2,6)
            m.box(a,b,h,2.18,.9,.84,coat,0,yaw,2)
            m.box(a,b,h+.64,1,1.08,.28,blanket,0,yaw,2)
            def p(u,v,w):
                return q(u,v,h+w)
            _rod(m,p(.7,0,.4),p(1.15,0,1.61),.33,coat)
            _rod(m,p(1.03,0,1.6),p(1.97,0,1.23),.29,coat)
            _rod(m,p(.42,0,.79),p(.94,0,1.88),.16,'563c35',1)
            _rod(m,p(-.88,0,.57),p(-1.88,0,-.2),.17,'563c35',1)
            for side in (-1,1):
                _rod(m,p(1.16,.2*side,1.75),p(1.2,.21*side,2.11),.078,coat,1)
                v = side*.29
                for end in (-1,1):
                    knee = p(1.17*end,v,-.28+side*.27)
                    foot = p(1.46*end+side*.19,v,-.96+side*.24)
                    _rod(m,p(.83*end,v,.15),knee,.114,coat)
                    _rod(m,knee,foot,.09,coat)
                    _rod(m,foot,p(1.48*end+side*.19,v,-1.14+side*.24),.11,IRON,1)


def _swings(m,x,z,y):
    m.cyl(x,z,y,26.8,.38,'c69968',n=48)
    m.cyl(x,z,y+.38,8.5,3.6,TEAL,33,n=24,r2=5.1)
    m.cyl(x,z,y+3.98,5.1,16.4,'68aaaa',33,n=24,r2=3.5)
    m.cyl(x,z,y+20.38,3.5,5.4,TEAL,33,n=24,r2=7.8)
    for h,r in [(1,8.1),(4,5.5),(6.4,5.2),(17,4.32),(20,4.1),(24,7.19)]:
        m.cyl(x,z,y+h,r,.48,GOLD,33,n=24)
    for a,b in polar(x,z,5.1,12):
        _rod(m,(a,y+4,b),(x+.69*(a-x),y+20.4,z+.69*(b-z)),.15,SNOW)
    m.cyl(x,z,y+25.7,8,2.45,SNOW,33,n=36,r2=17.8)
    _crown(m,x,z,y+29.35,17.9,TEAL)
    for i in range(36):
        q = at(x,z,tau*i/36+.076)
        _rod(m,q(5,0,y+23),q(17.8,0,y+28.2),.14,IRON,1)
        _rod(m,q(7.8,0,y+25.7),q(17.8,0,y+28.2),.11,GOLD,1)
        _rod(m,q(5,0,y+23),q(7.8,0,y+25.7),.14,SNOW,1)
        t = tau*i/36
        inner = i%2
        r = 25.2-3.7*inner
        a,b = x+r*cos(t),z+r*sin(t)
        h = y+12.6-1.65*inner
        seat = at(a,b,t)
        hook = at(x,z,t+.076)
        for side in (-1,1):
            _rod(m,hook(16.57-2.3*inner+.6*side,0,y+27.84-.58*inner+.15*side),
                 seat(.76*side,0,h+.53),.069,IRON)
            _rod(m,seat(.76*side,-.61,h),seat(.76*side,0,h+.53),.084,SNOW)
        col = [RED,TEAL,GOLD][i%3]
        m.box(a,b,h-.28,1.84,1.45,.44,col,33,t,2)
        u,v,w = seat(0,-.54,h+.15)
        m.box(u,w,v,1.84,.31,1.04,col,33,t,2)
        for v in (-.81,.81):
            _rod(m,seat(v,.5,h+.62),seat(v,0,h+.47),.06,IRON)
            ax,ay,az = seat(v,0,h)
            m.box(ax,az,ay,.13,1.15,.51,GOLD,33,t,2)
        _rod(m,seat(-.81,.5,h+.62),seat(.81,.5,h+.62),.083,SNOW,1)


def _cups(m,x,z,y,scale):
    # Four satellite tables. A break in each china rim faces the aisle.
    s = scale
    m.cyl(x,z,y,20.7*s,.36,RED,33,n=64)
    m.cyl(x,z,y+.36,20.8*s,.15,GOLD,33,n=64)
    for j,(u,v) in enumerate(polar(x,z,12.2*s,4,.44)):
        m.cyl(u,v,y+.51,7.5*s,.17,TEAL,33,n=48)
        for i,(a,b) in enumerate(polar(u,v,4.23*s,3,j*.44)):
            col = (RED,BLUE,GOLD)[(i+j)%3]
            yaw = atan2(b-v,a-u)
            q = at(a,b,yaw)
            m.cyl(a,b,y+.68,2.59*s,.14,SNOW,33,n=24)
            m.cyl(a,b,y+.82,1.75*s,.22,WOOD,n=24)
            def rim(rad,h):
                return [lift(pt,y+h) for pt in polar(a,b,rad*s,24,yaw)]
            rings = [rim(1.69,1.04),rim(2.45,2.44),rim(2.51,2.6),
                     rim(2.26,2.6),rim(1.79,1.52),rim(1.21,1.52),rim(1.21,1.04)]
            for lo,hi,c in zip(rings,rings[1:],(col,GOLD,SNOW,SNOW,RED,WOOD)):
                for k in range(2,22):
                    m.face([lo[k],hi[k],hi[k+1],lo[k+1]],c,33)
            for k in (2,22):
                for l,h in ((0,1),(1,2)):
                    m.face([rings[l][k],rings[h][k],rings[5-h][k],rings[5-l][k]],SNOW,33)
            m.cyl(a,b,y+1.04,.13,.97,IRON,33,n=8)
            m.cyl(a,b,y+2.01,.43,.1,GOLD,33,n=12)
            handle = [q(-(2.14+.28*cos(t)+1.06*sin(t))*s,0,y+1.9+.66*cos(t))
                      for t in np.linspace(0,pi,12)]
            for c,d in zip(handle,handle[1:]):
                _rod(m,c,d,.105,col,1)
    for h,rad,r2,t,c in ((.51,1.6,3.65,2.5,RED),(3.01,3.65,2.2,1.7,RED),
                         (4.71,2.2,2.35,.27,SNOW),(4.98,2.35,.48,.91,GOLD)):
        m.cyl(x,z,y+h,rad*s,t,c,33,n=32,r2=r2*s)
    m.cyl(x,z,y+5.89,.51*s,.53,TEAL,33,n=12)
    _rod(m,(x+2.8*s,y+2.5,z),(x+4.8*s,y+5.12,z),.43,RED,0)
    _rod(m,(x+4.8*s,y+5.12,z),(x+5.7*s,y+5.46,z),.36,GOLD,0)
    loop = [(x-(2.63+2.51*sin(t))*s,y+3+1.58*cos(t),z) for t in np.linspace(0,pi,16)]
    for a,b in zip(loop,loop[1:]):
        _rod(m,a,b,.24,RED,0)


def _tower(m,x,z,y,radius,angle):
    g = Point(x,z).buffer(10.5)
    family = choose(m,g,['Sund lookout'])
    for h,rad,t,col in [(0,10.5,.28,WOOD),(4.45,11.6,.51,GOLD),
                        (54.4,13,.7,TEAL),(61.1,13.6,.65,SNOW),(63.1,7,.56,TEAL)]:
        m.cyl(x,z,y+h,rad,t,col,33,n=36)
    for h,t,ra,rb in [(4.96,7,10.4,4.1),(11.96,32,4.1,2.84),
                      (43.96,10.44,2.84,12),(61.75,1.35,12,7),(66.7,3.6,5,.34)]:
        m.cyl(x,z,y+h,ra,t,'c8cfc6',33,n=36,r2=rb)
    for i in range(36):
        q = at(x,z,tau*i/36)
        for bottom,top,lo,hi in ((.28,4.45,10.16,10.16),(55.1,61.1,11.1,12.64),
                                (63.66,66.7,5,5)):
            a,b = polar(x,z,lo,36)[i],polar(x,z,hi,36)[i]
            c,d = polar(x,z,lo,36)[(i+1)%36],polar(x,z,hi,36)[(i+1)%36]
            door = bottom<1 and i in (0,17,18,35)
            m.face([lift(a,y+bottom),lift(b,y+top),lift(d,y+top),lift(c,y+bottom)],BLUE,32)
            _rod(m,q(lo,0,y+bottom),q(hi,0,y+top),.093,IRON if door else TEAL,1)
            if door:
                if i==18:
                    west_leaf = ((a[0]+c[0])/2,(a[1]+c[1])/2)
                _rod(m,q(lo,0,y+2.85),lift(c,y+2.85),.1,GOLD,1)
                _rod(m,q(lo+.13,.18,y+1.2),q(lo+.13,.18,y+1.86),.045,GOLD)
            elif bottom<1:
                m.beam(lift(a,y+.79),lift(c,y+.79),.33,1.02,WOOD,0,1)
        if i%3==0:
            _rod(m,q(4.14,0,y+11.96),q(2.92,0,y+43.96),.13,TEAL,1)
            _rod(m,q(2.92,0,y+43.96),q(12.85,0,y+54.4),.21,GOLD,0)
    m.cyl(x,z,y+70.3,.34,6.7,TEAL,33,n=12)
    m.beacons.append((x,y+77,z,.86))
    # Follow the alternating openings from the podium through all three lanes.
    gate = at(x,z,angle)
    access = [west_leaf]
    gates = _gates(radius)
    for j,(u,v) in enumerate(gates):
        if j:
            prev_u,prev_v = gates[j-1]
            mid = (prev_u+u)/2
            access.extend(gate(mid,w,0)[::2] for w in (prev_v,v))
        access.append(gate(u,v,0)[::2])
    record(m,g,'观景塔',family,'1968','127 tower-0.1 / leisure._tower','门厅+观景厅+机房',
           36,'铝肋/玻璃/混凝土','西门，东侧检修','收分机房与桅杆','换玻璃',
           door=access[0],curb=access[-1],access=access,height=77)


def _seat(m,x,z,y,t,col):
    b,q = _local(m,x,z,y,t)
    b(0,0,0,1.08,1.04,.29,col,33,1)
    b(-.44,0,.29,.2,1.04,1.14,IRON,33,1)
    for side in (-.44,.44):
        _rod(m,q(-.41,side,1.25),q(.4,side,.79),.064,GOLD,1)
        _rod(m,q(.4,side,.79),q(.4,side,.27),.059,IRON,1)
    b(.4,0,.74,.12,.94,.12,GOLD,33,1)


def _pendulum(m,x,z,y):
    for side in (-1,1):
        for dx in (-22,22):
            foot = (x+dx,y+.84,z+side*14)
            m.box(foot[0],foot[2],y,4,4,.94,'aaa595')
            _rod(m,foot,(x,y+39,z+side*6),.87,TEAL,0)
            _rod(m,foot,(x+dx*.36,y+25,z+side*9.1),.35,SNOW,1)
        _rod(m,(x-12,y+18,z+side*10.4),(x+12,y+18,z+side*10.4),.44,GOLD,0)
        _rod(m,(x,y+39,z+side*4),(x+23,y+14,z+side*3),.75,RED,0)
        _rod(m,(x,y+39,z+side*4),(x+23,y+14,z-side*3),.22,GOLD,1)
    _rod(m,(x,y+39,z-8),(x,y+39,z+8),1.04,IRON,0)
    x += 23
    m.cyl(x,z,y+12,10,1,RED,33,n=60)
    m.cyl(x,z,y+13,9.85,.19,GOLD,33,n=60)
    m.cyl(x,z,y+13.19,3.65,1.8,TEAL,33,n=30)
    for i,(a,b) in enumerate(polar(x,z,9,20)):
        _rod(m,(x,y+11,z),(a,y+12,b),.18,IRON,1)
        _seat(m,a,b,y+13.19,i*tau/20,RED)
    m.cyl(x,z,y+10.8,1.4,1.2,TEAL,33,n=20)


def _orbit(m,x,z,y):
    m.cyl(x,z,y,3,16,TEAL,33,n=30,r2=1.82)
    m.cyl(x,z,y+16,3.3,2.1,RED,33,n=30)
    m.cyl(x,z,y+18.1,3.4,2.35,GOLD,33,n=30,r2=0)
    for i,(a,b) in enumerate(polar(x,z,21,10)):
        t = i*tau/10
        q = at(x,z,t)
        h = y+13+7*sin(t)
        col = (RED,TEAL)[i%2]
        for sign in (-1,1):
            _rod(m,q(2,sign*.82,y+17),q(21,0,h+3.91),.22,SNOW,0)
            _rod(m,q(2,sign*.82,y+16.2),q(14,sign*.3,y+17+(h-13.09)*12/19),.13,GOLD,1)
        m.cyl(a,b,h+3.7,.34,.48,IRON,33,n=12)
        m.cyl(a,b,h-.55,2.52,.55,col,33,n=20)
        m.cyl(a,b,h+2.4,2.76,.35,SNOW,33,n=20)
        m.cyl(a,b,h+2.75,2.76,1.1,col,33,n=20,r2=0)
        for j,(u,v) in enumerate(polar(a,b,1.63,6,t)):
            _seat(m,u,v,h,t+j*tau/6,col)
            c,d = polar(a,b,2.31,6,t+pi/6)[j]
            m.cyl(c,d,h,.079,2.4,GOLD,33,1,8)


# Centre, rotation, tenant, roof, front bays, transverse roof section
SHOPS = (
    (2046,-2583,.27,'售票','迎宾大挑檐',4,((-3,4.8),(3.8,3.88))),
    (2062,-2578,.27,'纪念品','偏脊木屋',3,((-3,3.86),(-1,5.58),(3,3.86))),
    (2143,-2563,.1,'问讯','蝶形雨棚',2,((-3,4.8),(.5,3.88),(3.5,4.58))),
    (2159,-2562,.1,'冰品','圆拱篷',4,tuple((3*cos(t),3.85+1.69*sin(t)) for t in np.linspace(pi,0,13))),
    (2152,-2632,.09,'热食','双锯齿',3,((-3,3.85),(-.1,5.11),(0,3.85),(2.9,5.11),(3,3.85))),
    (2166,-2631,.1,'咖啡','双坡天窗',2,((-3,3.85),(-.83,4.58),(-.8,5.24),(.8,5.24),(.83,4.58),(3,3.85))),
    (2180,-2629,.13,'烘焙','折腰顶',3,((-3,3.86),(-1.78,5.18),(0,5.72),(1.78,5.18),(3,3.86))),
    (2264,-2513,-.12,'摄影','高侧窗',2,((-3,3.85),(.48,5.54),(.51,4.33),(3,3.85))),
    (2277,-2515,-.12,'寄存','平顶灯箱',4,((-3,3.9),(3,3.9))),
)


def _shop(m,i,paths):
    x,z,t,use,style,n,section = SHOPS[i]
    g = Polygon(rect(x,z,8,5,t))
    family = choose(m,g,[style])
    lo,y = m.range(g)
    b,q = _local(m,x,z,y,t)
    col = (RED,TEAL,BLUE,RED,TEAL,WOOD,RED,BLUE,TEAL)[i]
    b(0,0,lo-y,8,5,y-lo,'a09b8b')
    b(0,0,3.55,8,5,.23,WOOD)
    # Shopfront and rear service sash. A narrow jamb masks the ends
    # of the glazing, never a second wall behind a painted aperture.
    for side,count in ((1,n),(-1,3)):
        pitch = 7.56/count
        v = side*2.36
        for k in range(count+1):
            b(-3.78+k*pitch,v,0,.28,.28,3.55,WOOD)
        for k in range(count):
            u = -3.78+(k+.5)*pitch
            width = pitch-.28
            door = k==0 if side>0 else k==count-1
            sill = 0 if door else (.98 if side>0 else 1.89)
            lintel = 2.53 if door else 2.94
            if sill:
                b(u,v,0,width,.28,sill,SNOW)
                b(u,v+side*.13,sill-.1,width,.36,.11,col,33,1)
            b(u,v,lintel,width,.28,3.55-lintel,SNOW)
            b(u,v-side*.08,sill,width,.055,lintel-sill,BLUE,32)
            b(u,v,sill,.072,.16,lintel-sill,IRON,33,1)
            if door:
                b(u+.12,v+side*.08,.89,.056,.14,.61,GOLD,33,2)
                b(u,side*2.77,-.16,width,.55,.16,'baa68d')
                approach = [q(u,side*v,0)[::2] for v in (2.5,4)]
                paths.append(LineString(approach).buffer(.95))
                if side>0:
                    access = approach
            elif side>0:
                b(u,2.8,.92,width,.89,.12,WOOD)
                for a in (-.36,.36):
                    _rod(m,q(u+a*width,2.5,.43),q(u+a*width,3.1,.92),.063,IRON,1)
        b(0,v,3.28,7.84,.33,.33,col,33)
    for side in (-1,1):
        u = side*3.89
        b(u,0,0,.22,4.44,1.54,WOOD)
        b(u,0,2.88,.22,4.44,.67,WOOD)
        for v in (-1.62,1.62):
            b(u,v,1.54,.22,1.2,1.34,SNOW)
        b(u-side*.08,0,1.54,.05,2.04,1.34,BLUE,37)
        for v in (-.52,0,.52):
            b(u,v,1.54,.24,.06,1.34,SNOW,33,1)
        b(u,0,1.43,.44,2.18,.11,col,33)
        b(u,-2.62,-.1,.12,.12,section[0][1]+.1,IRON,33,1)
        _rod(m,q(u,2.48,2.56),q(u,3.73,3.03),.061,GOLD,1)
    for k in range(12):
        u = (k-5.5)*.68
        m.beam(q(u,2.5,3.39),q(u,3.82,3.05),.68,.12,col if k%2 else SNOW,33,1)
        b(u,3.82,2.85,.68,.08,.2,col if k%2 else SNOW,33,1)
    for v,h in (section[0],section[-1]):
        b(0,v,3.78,8.12,.12,h-3.78,WOOD)
    # Build roof end walls to the exact profile, including clerestories.
    for (v,h),(w,l) in zip(section,section[1:]):
        glass = abs(w-v)<.15
        m.beam(q(0,v,h),q(0,w,l),8.64,.16,BLUE if glass else col,37 if glass else 33,0)
        for side in (-1,1):
            u = 3.98*side
            face = [q(u,v,3.78),q(u,w,3.78),q(u,w,l),q(u,v,h)]
            m.face(face if side<0 else face[::-1],WOOD)
        for u in np.linspace(-4.2,4.2,9):
            m.beam(q(u,v,h+.1),q(u,w,l+.1),.057,.062,SNOW,33,2)
    top = max(h for v,h in section)+.14
    if i in (4,5,6):
        b(-2.5,-1.38,3.78,.63,.74,top-3.13,IRON,33)
        b(-2.5,-1.38,top+.65,.91,.94,.18,SNOW,33)
        top += .83
    if i==8:
        b(0,1.4,3.98,5,.52,.94,GOLD,33)
        top = 4.92
    # Riveted number plaque and luminous tally above the entrance.
    u = -3.78+3.78/n
    b(u,2.54,2.61,.88,.08,.36,IRON,33,1)
    for k in range(i+1):
        b(u-.32+k*.08,2.59,2.69,.041,.023,.2,LIGHT,47,2)
    record(m,g,use,family,('1956','1973','1998')[i//3],'Tivoli / leisure._kiosk',1,
           f'{n}前3后','木架/彩钢/玻璃','南侧柜台，北侧高窗及卸货门',style,
           '增设条纹雨篷',door=access[0],curb=access[-1],access=access,height=top)
    return g


def _gates(radius):
    return [(radius+.45+j*1.59,3.95 if j%2==0 else -3.95) for j in range(4)]


def _queue(m,x,z,y,radius,angle,paths,pad):
    # Three lanes. Outer opening at the left, inner opening at the right.
    b,q = _local(m,x,z,y,angle)
    gates = _gates(radius)
    for u,v in gates:
        low,high = ((-4.8,3.1) if v>0 else (-3.1,4.8))
        _rail(m,q(u,low,0),q(u,high,0))
    for v in (-4.8,4.8):
        _rail(m,q(radius+.45,v,0),q(radius+5.22,v,0))
    for u,v in (gates[0],gates[-1]):
        for side in (-.85,.85):
            b(u,v+side,0,.16,.16,2.83,RED,33)
        b(u,v,2.5,.43,2.14,.38,GOLD,33)
        b(u,v,2.88,.77,2.44,.13,TEAL,33)
        for offset in (-.55,0,.55):
            b(u+.23,v+offset,2.59,.08,.19,.18,LIGHT,47,2)
    # Curved perimeter with separate boarding and egress gaps.
    ring = contour(pad)
    for a,c in pairs(ring):
        mid = (np.array(a)+c)*.5
        u,v = mid-[x,z]
        if u*cos(angle)+v*sin(angle)>0 and abs(-u*sin(angle)+v*cos(angle))<5.9:
            continue
        _rail(m,lift(a,y),lift(c,y),1.13,IRON)
    g = Polygon([q(u,v,0)[::2] for u,v in rect(radius+2.15,0,6.8,9.6)])
    lo,_ = m.range(g)
    paths.append(g.buffer(2.2))
    # A distinct return lane bypasses all the switchbacks.
    _rail(m,q(radius,6.28,0),q(radius+5.22,6.28,0))
    approach = Polygon([q(u,v,0)[::2] for u,v in rect(radius+2.15,5.55,6.8,1.5)])
    m.prism(g.union(approach).difference(pad),lo,y,'ad9377',0,'d5bb98')
    return g.union(approach)


def _garden(m,site,walks,blocked):
    # Preserve the shared generator's state across this planting pass.
    state = m.rng.getstate()
    try:
        m.rng.seed(1502152)
        rng = random.Random(2152)
        garden = site.buffer(-3).difference(blocked.buffer(4)).difference(walks.buffer(3.8))
        sh.prepare(garden)
        for x in range(1920,2365,11):
            for z in range(-2840,-2399,11):
                a,b = x+rng.uniform(-2,2),z+rng.uniform(-2,2)
                if sh.contains_xy(garden,a,b) and rng.random()<.53:
                    m.tree(a,b,rng.uniform(5.3,9.8))
    finally:
        m.rng.setstate(state)


def _furniture(m,line,width,blocked):
    for i,d in enumerate(range(14,int(line.length)-9,27)):
        x,z = line.interpolate(d).coords[0]
        a,c = line.interpolate(d+1).coords[0]
        angle = atan2(c-z,a-x)+(pi if i%2 else 0)
        x,z = at(x,z,angle)(0,width/2+.87,0)[::2]
        if blocked.distance(Point(x,z))<2.4:
            continue
        y = m.ground(x,z)
        m.lamp(x,z,y)
        if i%3:
            continue
        b,q = _local(m,x,z,y,angle)
        for u in (1,2.8):
            b(u,0,-.31,.14,.58,.8,IRON,33,1)
            _rod(m,q(u,.22,.31),q(u,.41,1.12),.056,IRON,1)
        for v in (-.22,0,.22):
            b(1.9,v,.49,2.45,.19,.082,WOOD,0,1)
        for h in (.79,1.02):
            b(1.9,.31+(h-.79)*.23,h,2.45,.089,.16,WOOD,0,1)


def _pave(m,g,color):
    # Cut by the terrain lattice before triangulating junctions and holes.
    g = sh.set_precision(g,.002)
    x0,z0,x1,z1 = g.bounds
    xs,zs = np.mgrid[int(x0//8)*8:x1:8,int(z0//8)*8:z1:8]
    cells = sh.box(xs.ravel(),zs.ravel(),xs.ravel()+8,zs.ravel()+8)
    sh.prepare(g)
    for piece in sh.intersection(cells[sh.intersects(g,cells)],g,grid_size=.002):
        for patch in parts(piece):
            if patch.area>.001:
                m.plane(patch,lambda x,z:m.ground(x,z)+.16,color,46,0)


def rides(m):
    fair = p.P['amusement']
    loop = G(fair['loop'])
    avenue = substring(G(fair['avenue']),37,-6)
    paths = [loop.buffer(2.3),avenue.buffer(4.4)]
    for j in (2,3):
        paths.append(G(p.P['paths'][j]).difference(p.channels).buffer(1.7))
    # The former wheel node is a garden entrance, with no replacement ride.
    paths.append(substring(G(fair['avenue']),0,38).buffer(3.5))
    for pts,width in [
        ([(2356,-2455),(2337,-2485),(2290,-2505)],8),
        ([(2337,-2485),(2240,-2546),(2160,-2603)],4.8),
        ([(2011,-2568),(2004,-2562)],5.4), ([(2038,-2590),(2074,-2580)],5.4),
        ([(2105,-2607),(2106,-2623)],5.4), ([(2105,-2545),(2102,-2525)],5.4),
        ([(2136,-2574),(2169,-2569)],5.4), ([(2195,-2589),(2201,-2615)],5.4),
        ([(2178,-2547),(2156,-2501)],5.4), ([(2207,-2549),(2233,-2516)],5.4),
        ([(2265,-2502),(2289,-2505)],5.4), ([(2237,-2483),(2231,-2464)],5.4),
        ([(2075,-2623),(2075,-2638),(2083,-2635)],5.4),
        ([(2247,-2674),(2271,-2686)],5.4),
        ([(2083,-2665),(2065,-2665),(2037,-2665)],4),
        ([(2041,-2579),(2069,-2571),(2075,-2578)],4.2),
        ([(2132,-2560),(2168,-2557)],4.2),
        ([(2145,-2628),(2187,-2624)],4.2),
        ([(2145,-2628),(2145,-2620)],4.2),
        ([(2187,-2624),(2187,-2615)],4.2),
        ([(2259,-2508),(2285,-2511)],4.2),
        ([(1987,-2594),(1945,-2590)],4.4),
        ([(1996,-2656),(1996,-2620)],4),
        ([(2264,-2704),(2264,-2677),(2264,-2614),(2249,-2614)],4),
        ([(1956,-2620),(1956,-2614),(1964,-2618)],4),
    ]:
        paths.append(LineString(pts).buffer(width/2))

    obstacles = []
    for i in range(len(SHOPS)):
        g = _shop(m,i,paths)
        obstacles.append(g)
        paths.append(g.buffer(2.15))
    specs = {'旋转木马':(_carousel,pi),'飞椅':(_swings,pi/2),
             '转杯':(_cups,-pi/2),'观景塔':(_tower,pi)}
    plots = []
    for item in fair['rides']:
        g = G(item)
        x,z = g.centroid.coords[0]
        fn,angle = specs[item['name']]
        plots.append((x,z,(g.bounds[2]-g.bounds[0])/2,fn,angle))
    plots.extend([(1996,-2690,34,_pendulum,pi/2),
                  (2264,-2730,26,_orbit,pi/2),(1956,-2637,17,_cups,pi)])
    for x,z,radius,fn,angle in plots:
        pad = Polygon(polar(x,z,radius,96))
        if fn is _tower:
            # Photo booth predates the circular podium. Notch the podium,
            # keeping its full diameter on both survey axes.
            pad = pad.difference(obstacles[7].buffer(2.35))
        lo,y = m.range(pad)
        m.prism(pad,lo,y,'a8947e',0,'e6cc9f')
        if fn is _tower:
            fn(m,x,z,y,radius,angle)
        elif fn is _cups:
            fn(m,x,z,y,min(1,(radius-2.4)/20.8))
        else:
            fn(m,x,z,y)
        obstacles.append(pad)
        paths.append(pad.buffer(4.8))
        obstacles.append(_queue(m,x,z,y,radius,angle,paths,pad))
        # Stationary step fan outside the moving plate.
        if fn in (_cups,_swings,_carousel):
            size,height = { _cups:(min(20.8,radius-2.4),.51),
                            _swings:(26.8,.38),_carousel:(20.9,.86)}[fn]
            b,_ = _local(m,x,z,y,angle)
            n = int(np.ceil(height/.18))
            for k in range(n):
                b(size+.19+k*.33,0,0,.33,3.3,height*(n-k)/n,WOOD)
    blocked = sh.union_all(obstacles)
    walks = sh.union_all(paths).difference(blocked)
    main = avenue.buffer(4.4)
    _pave(m,walks.difference(main),'cfb999')
    _pave(m,walks.intersection(main),'e6ceaa')
    _coaster(m,fair,walks.union(blocked))
    reserve = sh.union_all([blocked,G(fair['coaster']).buffer(7),
                            Polygon(rect(2092,-2650,33,12)),Polygon(rect(2083,-2650,6,33))])
    # Span the main walk beside the ticket counter. The clear central lane
    # accommodates prams, flanked by two narrower ticket inspection lanes.
    x,z = avenue.interpolate(avenue.project(Point(2050,-2622))).coords[0]
    y = m.ground(x,z)+.16
    b,q = _local(m,x,z,y,-.026)
    for v in (-4.2,-1.8,1.8,4.2):
        b(0,v,-.39,.79,.64,.88,'ae9580')
        b(0,v,.49,.37,.37,3.63,TEAL,33)
        b(0,v,4.12,.64,.61,.22,GOLD,33)
        for sign in (-1,1):
            _rod(m,q(0,v,3.14),q(sign*1.64,v,4.36),.098,RED,1)
    for sign in (-1,1):
        b(0,sign*3,0,1.02,.34,.98,RED,33)
        for u in (-.43,.43):
            b(u,sign*3,.98,.18,.4,.22,GOLD,33)
        for k in range(12):
            v = (k-5.5)*.86
            m.beam(q(0,v,5.46),q(sign*2.21,v,4.34),.86,.18,RED if k%2 else SNOW,33,0)
    b(0,0,4.29,4.4,10.32,.13,TEAL,33)
    b(0,0,5.5,.23,10.45,.13,GOLD,33)
    reserve = reserve.union(Polygon(rect(x,z,4.6,10.5,-.026)))
    _furniture(m,loop,4.6,reserve)
    _furniture(m,avenue,8.8,reserve)
    _garden(m,G(fair),walks,reserve)
    # South bank road stubs. The river span belongs to the bridge package.
    for points,width in [([(2327,-2294),(2316,-2250)],19.2),
                         ([(2272,-2320),(2327,-2300),(2375,-2289)],10.8)]:
        rows = r.tr.frame(m,LineString(points),4,22.71)
        r.tr.strip(m,rows,-width/2,width/2,'000000',25 if width<15 else 24,road=True)
