"""Kovik's sports grounds and lakeside fair. Dimensions and stationing in metres."""
from math import acos, atan2, cos, hypot, pi, sin, tau
import random

import numpy as np
import shapely as sh
from scipy.interpolate import CubicSpline, PchipInterpolator
from shapely.geometry import LineString, Point
from shapely.ops import substring

from mesh import G, at, basis, contour, lift, pairs, polar, rect
from transport import path


SNOW = 'f4eee0'
GOLD = 'e7a845'
IRON = '384755'
TEAL = '207783'
RED = 'c54a38'
SEA = '4b7586'
LIGHT = 'ffe1a1'


def _join(m, lower, upper, colors, mat=0, lod=0):
    """Connect corresponding sections, ordered clockwise on the plan (+z south)."""
    for i, ((a, b), (c, d)) in enumerate(zip(pairs(lower), pairs(upper))):
        m.face([a, c, d, b], colors[i % len(colors)], mat, lod)


def _disc(m, ring, center, color, mat=0, lod=0):
    for a, b in pairs(ring):
        m.face([a, center, b], color, mat, lod)


def _arena(m, g):
    # Keep the exact ellipse and rotation in the plan. A continuous foyer wraps
    # the bowl, with the two wide entrances facing the northern and southern walks.
    x, z = g.centroid.coords[0]
    y = m.base(g)
    outline = contour(g)
    n = len(outline)
    angles = [tau*i/n for i in range(n)]

    def point(i, radius, height):
        a, b = outline[i % n]
        return (x + radius*(a-x), y+height, z + radius*(b-z))

    def ring(r, h, wave=0):
        return [point(i, r, h+wave*cos(2*t)) for i, t in enumerate(angles)]

    m.prism(g, y-1.1, y, 'a29b90', 46, 'cdc4b4')
    m.shell(g.buffer(-7), y, y+34, 'c6b7a3', 4)
    _join(m, ring(.883, 0), ring(.883, 1.1), ['958e82'])
    _join(m, ring(.883, 1.1), ring(.883, 9.5), [SEA], 59)
    _join(m, ring(.883, 9.5), ring(.937, 9.5), ['976641'])
    _join(m, ring(.937, 9.5), ring(.94, 10.4), [SNOW], 33)
    # Flared timber cladding. Each fold sits proud of a narrow glass reveal.
    _join(m, ring(.94, 10.4), ring(.964, 25, 2.3), ['334e59'], 59)
    for i, t in enumerate(angles):
        a, b = point(i, .942, 10.4), point(i+1, .942, 10.4)
        c = point(i, .976, 25.1+2.3*cos(2*t))
        d = point(i+1, .976, 25.1+2.3*cos(2*angles[(i+1) % n]))
        u = tuple(.56*l+.44*r for l, r in zip(a, b))
        v = ((c[0]+d[0])*.5+.014*(c[0]-x), (c[1]+d[1])*.5,
             (c[2]+d[2])*.5+.014*(c[2]-z))
        if i % 6 != 0:
            m.face([a, c, v, u], ['b67547','bd8154','c58a5d'][i % 3])
            m.face([u, v, d, b], ['d8a170','cf935f'][i % 2])
            m.beam(u, v, .17, .27, 'f2cc99', 0, 2)
        m.beam(point(i, .984, 25+2.3*cos(2*t)), point(i, .943, 10),
               .34, .38, '724d39', 0, 2)
        if i % 2 == 0:
            for side in (-1, 1):
                m.beam(point(i, .908, 0), point(i+side, .927, 9.7),
                       .66, .82, 'e8d8bb', 0, 2)
    _join(m, ring(.964, 25, 2.3), ring(.962, 30, 3.4), [SEA], 59)
    _join(m, ring(.962, 30, 3.4), ring(1, 30, 3.4), [IRON], 33)
    _join(m, ring(1, 30, 3.4), ring(1, 31.5, 3.4), [SNOW], 33)

    # Shallow double-curved standing-seam roof. The raised central skylight
    # has its own cap and mullions, leaving no open area in the roof.
    def roof(r):
        return ring(r, 31.5+11*(1-r*r), 3.4*r*r)

    sections = [roof(r) for r in (1, .87, .74, .61, .48, .365)]
    for a, b in zip(sections, sections[1:]):
        _join(m, a, b, ['a4b2b6','9daeb2','a6b5ba','a6b5ba'], 33)
        for i in range(0, n, 2):
            m.beam(a[i], b[i], .32, .36, 'd7ddda', 33, 2)
    rim = ring(.35, 42.5)
    _join(m, sections[-1], rim, [SNOW], 33)
    _join(m, rim, ring(.34, 42.5), [IRON], 33)
    middle = ring(.19, 46.4)
    _join(m, ring(.34, 42.5), middle, [SEA,'527d8c'], 33)
    _disc(m, middle, (x, y+47.3, z), '688d99', 33)
    for i in range(0, n, 4):
        m.beam(rim[i], middle[i], .54, .51, SNOW, 33, 2)
        m.beam(middle[i], (x, y+47.3, z), .35, .4, SNOW, 33, 2)
    _join(m, ring(.19, 46.4), ring(.19, 46.78), [SNOW], 33, 2)
    _join(m, ring(.19, 46.78), ring(.18, 46.78), [SNOW], 33, 2)
    for i in (n//4, 3*n//4):
        a, _, b = point(i, .947, 0)
        yaw = atan2(outline[0][1]-z, outline[0][0]-x)
        q = at(a, b, yaw)
        m.box(a, b, y+5.85, 36, 13, .8, SNOW, 33, yaw, roof='527476')
        sign = 1 if i == n//4 else -1
        for u in (-16,-8,0,8,16):
            cx, _, cz = q(u, sign*4.9, 0)
            m.box(cx, cz, y, .57, .57, 5.9, IRON, 33, yaw, 2)
            cx, _, cz = q(u, -sign*4.5, 0)
            m.box(cx, cz, y, 5, 2.9, 3.4, '284053', 59, yaw, 2)
            m.box(cx, cz, y+3.44, 5.2, 3.1, .24, LIGHT, 47, yaw, 2)


def _pitch(m, s):
    g = G(s['outdoor'])
    x, z, width, length, yaw = basis(G(s['pitch']))
    y = m.base(g)
    yaw %= pi
    local = at(x, z, yaw)
    w, d = width/2, length/2
    m.prism(g, y-1.2, y, 'a0a19b', 46, 'aaa69a')
    m.shell(g, y-.22, y, '61864c', 4)

    def q(u, v, dy):
        return local(u, v, y+dy)

    def box(u, v, h, a, b, c, color, mat=0, lod=0):
        X, Y, Z = q(u, v, h)
        m.box(X, Z, Y, a, b, c, color, mat, yaw, lod)

    def turf(u, v, a, b, level, color):
        m.face([q(i,j,level) for i,j in rect(u,v,a,b)[::-1]], color)

    def line(a, b):
        angle = atan2(b[1]-a[1], b[0]-a[0])
        pts = rect((a[0]+b[0])/2, (a[1]+b[1])/2,
                   hypot(b[0]-a[0], b[1]-a[1])+.12, .24, angle)
        m.face([q(*p,.21) for p in pts[::-1]], SNOW)

    def arc(u, v, r, start=0, end=tau, n=48):
        def pt(i, side):
            t = start+(end-start)*i/n
            return q(u+cos(t)*(r+side*.12), v+sin(t)*(r+side*.12), .21)
        for i in range(n):
            m.face([pt(i,1),pt(i,-1),pt(i+1,-1),pt(i+1,1)], SNOW)

    turf(0,0,width+10,length+15,.035,'447d49')
    for i in range(18):
        turf(0, (i-8.5)*length/18, width, length/18, .088,
             ['588f4c','6aa451'][i % 2])
    for a,b in pairs(rect(0,0,width,length)):
        line(a,b)
    line((-w,0),(w,0))
    arc(0,0,9.15)
    turf(0,0,.57,.57,.24,SNOW)
    for side in (-1,1):
        v = d*side
        for span, depth in ((20.16,16.5),(9.16,5.5)):
            for u in (-span,span):
                line((u,v), (u,v-side*depth))
            line((-span,v-side*depth),(span,v-side*depth))
        turf(0,v-11*side,.54,.54,.21,SNOW)
        a = acos(5.5/9.15)
        arc(0,v-11*side,9.15,-side*pi/2-a,-side*pi/2+a,18)
        # Thin netting hangs from the rear bar, with a sloping top.
        for u in (-3.66,3.66):
            for off, height in ((0,2.44),(2,1.8)):
                box(u,v+side*off,.1,.15,.15,height,SNOW,33,2)
            m.beam(q(u,v,2.54), q(u,v+side*2,1.9), .1,.1,SNOW)
        box(0,v,2.47,7.5,.16,.16,SNOW,33,2)
        for j in range(5):
            box(0,v+side*2,.31+.4*j,7.34,.045,.045,'e6e6d5',0,1)
        for j in range(-7,8):
            box(j*.48,v+side*2,.1,.045,.045,1.8,'e6e6d5',0,1)
        for u in (-w,w):
            mid = atan2(-side,-u/w)
            arc(u,v,1.15,mid-pi/4,mid+pi/4,8)
            box(u,v,.15,.08,.08,1.65,SNOW,0,1)
            m.face([q(u,v,1.8),q(u,v,1.38),q(u+.64,v+.08,1.57)],RED,0,1)

    # Repeated seat blocks separated by exposed concrete stairways. The two
    # stands occupy the straight sections of the rounded outdoor footprint.
    for side in (-1,1):
        for i in range(11):
            u = side*(w+5.6+i*.8)
            level = .7+i*.47
            box(u,0,0,.82,92,level,'bdb9af')
            for j in range(8):
                col = ['3a6879','447c8a','478598','447c8a'][(j+i//4)%4]
                if i in (2,8):
                    col = 'e7b861'
                box(u,(j-3.5)*11.5,level,.67,10.04,.32,col,0,2)
        box(side*48.3,0,0,.52,93,6.4,IRON,33)
        for v in range(-45,46,10):
            box(side*48.3,v,5.8,.34,.34,5.05,SNOW,33,2)
            m.beam(q(side*48.3,v,8),q(side*42,v,11.56),.27,.34,SNOW,33,2)
            m.beam(q(side*48.3,v,10.8),q(side*38.8,v,12),.31,.36,IRON,33,2)
        for i in range(9):
            a,b = i*10-45,i*10-35
            for u,h,rise in ((48.7,10.96,.41),(43.8,11.58,.32)):
                pts = [q(side*u,a,h),q(side*u,b,h),q(side*(u-4.9),b,h+.62),
                       q(side*(u-4.9),a,h+.62)]
                m.face(pts if side < 0 else pts[::-1], 'd5dadd' if i%2 else SNOW,33)
                m.beam(pts[2],pts[3],.23,rise,TEAL,33,2)
        # Four corner floodlight towers.
        for end in (-1,1):
            u,v = side*41, end*55
            box(u,v,0,1.25,1.25,1.25,'9d998c')
            X,Y,Z = q(u,v,.9)
            m.cyl(X,Z,Y,.53,21,IRON,33,n=8,r2=.24)
            box(u,v,19.8,1,6.6,2.65,IRON,33)
            for i in range(-3,4):
                for h in (20.54,21.76):
                    box(u-side*.58,v+i*.91,h-.48,.3,.78,.95,'ffeacf',47,2)
            m.beacons.append(q(u,v,22.61)+(.48,))
    for u in (-5,5):
        box(u,-d-13,0,.5,.52,6,IRON,33)
    box(0,-d-13,5,13,1,5.4,IRON,33)
    box(0,-d-12.4,5.4,12,.25,4.6,'162632')
    for u,col in [(-3.1,GOLD),(3.1,'73c9c7')]:
        box(u,-d-12.23,6,4.7,.16,.44,col,0,2)
        for i in (-1,1):
            box(u+i*.61,-d-12.22,7,.22,.16,2.1,SNOW,47,1)
            box(u,-d-12.22,8.03+i*.98,1.27,.16,.22,SNOW,47,1)


def _rod(m, a, b, radius, color, lod=2):
    # Give steeply inclined struts and suspension chains their actual thickness.
    a, b = np.asarray(a), np.asarray(b)
    axis = b-a
    axis = axis/np.linalg.norm(axis)
    side = np.cross(axis, (0,1,0) if abs(axis[1]) < .99 else (0,0,1))
    side *= radius/np.linalg.norm(side)
    up = np.cross(side, axis)
    section = [side+up, -side+up, -side-up, side-up]
    _join(m, [a+r for r in section], [b+r for r in section], [color], 33, lod)


def _coaster(m, plan):
    # Round off the kink at the station before fitting the periodic centreline.
    # The two passes over the same point at 450 and 774 m differ by 22 m.
    route = np.array(G(plan['coaster']).coords[:-1])
    def turn(t):
        return (1-t)**2*route[-2]+2*t*(1-t)*route[0]+t*t*route[2]
    route = np.vstack([turn(.5),turn(.75),route[2:-1],turn(.25),turn(.5)])
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(route,axis=0),axis=1))]
    count = 384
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
    for off, h, radius, color, sides in [(0,-.99,.47,'cc4429',6),
                                         (-.89,0,.16,'ffc353',4),(.89,0,.16,'ffc353',4)]:
        rings = [C+(off+u)*R+(h+v)*U for u,v in polar(0,0,radius,sides,pi/4)]
        sections = list(zip(*rings))
        for a,b in pairs(sections):
            _join(m,a,b,[color],33)
    for i in range(count):
        _rod(m,point(i,-1,-.17),point(i,1,-.17),.115,'e37135')
        for side in (-1,1):
            _rod(m,point(i,side*.72,-.18),point(i,0,-1),.094,RED)
    loop = G(plan['loop'])
    for i in range(0,count,6):
        # Do not put supports through the lower track or across the public walk.
        idx = (np.abs(t-t[i])>18) & (np.abs(t-t[i])<s[-1]-18)
        if np.min(np.hypot(x[idx]-x[i],z[idx]-z[i])) < 6:
            continue
        top = point(i,0,-1.15)
        spread = min(5.8, (y[i]-ground)*.15)
        offsets = [-spread,spread]
        for sign in (-1,1):
            base = C[i]+sign*spread*B[i]
            if Point(*base[::2]).distance(loop)<3.7:
                offsets = [-sign*1.3,-sign*max(spread,3.25)]
                break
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
        i = int(np.argmin(abs(t-144))) - j
        car(i,0,.42,0,2.27,.65,2.14,GOLD)
        car(i,0,.85,.79,2.18,.37,.41,SNOW)
        for side in (-1,1):
            car(i,side*.5,1.18,-.65,.84,1.12,.28,'28394b',2)
            car(i,side*.5,.86,-.21,.8,.32,.76,'324b5c',2)
            car(i,side*1,1,0,.22,.58,2.03,TEAL,2)

    # Raised loading platforms flank the straight section of track.
    center = int(np.argmin(abs(t-835)))
    yaw = atan2(dz[center],dx[center])
    q = at(x[center], z[center], yaw)
    for side in (-1,1):
        a,b,c = q(0,side*3.3,ground-.3)
        m.box(a,c,b,30,3.64,6.05,'996342',58,yaw,roof='d4c5af')
        for k in (-14,-7,0,7,14):
            _rod(m,q(k,side*4.7,ground+5),q(k,side*4.7,ground+10.2),.22,IRON)
    for k in range(12):
        a,b,c = q(10,-5.2-.55*k,ground)
        m.box(a,c,b-.2,4,.56,5.97-.47*k,'c3beb0',yaw=yaw,lod=2)
    for k in range(6):
        a,b,c = q(5*k-12.5,0,ground+10)
        m.box(a,c,b,5,12,.6,RED if k%2 else SNOW,33,yaw)


def _canopy(m,x,z,y,r,n,colors):
    """Scalloped valance, radial fabric panels and a gold cap."""
    def ring(scale,h):
        return [lift(p,y+h) for p in polar(x,z,r*scale,n)]
    edge = ring(1,0)
    _join(m, ring(1,-1.28), ring(1,-.97), [GOLD],33)
    _join(m, ring(1,-.97), edge, colors)
    _join(m, edge, ring(1,.32), [SNOW],33)
    _join(m, ring(1,.32), ring(.29,r*.29), colors)
    _join(m, ring(.29,r*.29), ring(.27,r*.29+.55), [GOLD],33)
    _join(m, ring(.27,r*.29+.55), ring(.25,r*.29+1.7), [TEAL],33)
    _disc(m, ring(.25,r*.29+1.7), (x,y+r*.29+4,z), SNOW,33)
    for i,(a,b) in enumerate(pairs(ring(1,-1.28))):
        c = ((a[0]+b[0])/2,y-2.1,(a[2]+b[2])/2)
        m.face([a,b,c],colors[i%len(colors)],0,2)
        m.box(a[0],a[2],y-.72,.39,.39,.43,LIGHT,47,lod=2)
    m.cyl(x,z,y+r*.29+3.9,.42,2.64,GOLD,33,n=8,r2=.12)
    m.face([(x,y+r*.29+6.48,z),(x+2.64,y+r*.29+5.85,z),
            (x,y+r*.29+5.13,z)],RED,0,2)


def _carousel(m,x,z,y):
    m.cyl(x,z,y,20.8,.52,'986238',33,n=48)
    m.cyl(x,z,y+.5,20.9,.18,GOLD,33,n=48)
    m.cyl(x,z,y+.67,20.6,.19,'d4aa79',n=48)
    m.cyl(x,z,y+.85,5.1,18.25,TEAL,59,n=24)
    for h in (1,2.5,6.9,8.4):
        m.cyl(x,z,y+h,5.33,.32,GOLD,33,n=24)
    for a,b in polar(x,z,7.5,12):
        m.cyl(a,b,y+.8,.25,16.7,SNOW,33,2,8)
        _rod(m,(a,y+8,b),(x+2.88*(a-x),y+11.66,z+2.88*(b-z)),.18,GOLD)
    _canopy(m,x,z,y+11.7,21.7,36,[RED,SNOW])
    # Two offset ranks of leaping horses, with individual saddle blankets.
    for row,(r,n) in enumerate(((16.8,18),(11.8,12))):
        for i,(a,b) in enumerate(polar(x,z,r,n,.13*row)):
            yaw = atan2(b-z,a-x)+pi/2
            q = at(a,b,yaw)
            h = y+2.66+(i%3)*.39
            coat = [SNOW,'945738','373944','d0aa77'][i%4]
            blanket = [TEAL,RED,GOLD][i%3]
            m.cyl(a,b,y+.84,.096,13.13+1.94*row,GOLD,33,2,6)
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
    _canopy(m,x,z,y+29.35,17.9,36,[TEAL,SNOW,GOLD,SNOW])
    for i in range(36):
        t = tau*i/36
        inner = i%2
        r = 25.2-3.7*inner
        a,b = x+r*cos(t),z+r*sin(t)
        h = y+12.6-1.65*inner
        seat = at(a,b,t)
        hook = at(x,z,t+.076)
        for side in (-1,1):
            _rod(m,hook(16.57-2.3*inner+.6*side,0,y+28.04-.58*inner),
                 seat(.76*side,0,h+.53),.069,IRON)
            _rod(m,seat(.76*side,-.61,h),seat(.76*side,0,h+.53),.084,SNOW)
        col = [RED,TEAL,GOLD][i%3]
        m.box(a,b,h-.28,1.84,1.45,.44,col,33,t,2)
        u,v,w = seat(0,-.54,h+.15)
        m.box(u,w,v,1.84,.31,1.04,col,33,t,2)
        _rod(m,seat(-.81,.5,h+.62),seat(.81,.5,h+.62),.083,SNOW,1)


def _cups(m,x,z,y):
    m.cyl(x,z,y,20.72,.64,RED,33,n=48)
    m.cyl(x,z,y+.64,20.95,.23,GOLD,33,n=48)
    m.cyl(x,z,y+.87,20.4,.12,'ebcba2',n=48)
    for j,(u,v) in enumerate(polar(x,z,12.2,4,.44)):
        m.cyl(u,v,y+.98,7.5,.19,'527e88',33,n=24)
        for i,(a,b) in enumerate(polar(u,v,4.24,3,j*.44)):
            col = [RED, '588ba5',GOLD,'368c82'][(i+j)%4]
            m.cyl(a,b,y+1.17,2.62,.24,SNOW,33,n=16)
            m.cyl(a,b,y+1.41,1.66,1.83,col,33,n=16,r2=2.51)
            m.band(polar(a,b,2.51),polar(a,b,2.18),y+3.24,y+3.24,SNOW,33)
            m.band(polar(a,b,2.18),polar(a,b,1.35),y+3.24,y+1.75,'fae3be')
            m.cyl(a,b,y+1.56,1.4,.23,IRON,n=16)
            m.cyl(a,b,y+1.73,.3,1.28,GOLD,33,2,8)
            m.cyl(a,b,y+2.93,.58,.16,'593c3e',33,2,8)
            # Turn handles radially outwards from their own spinning plate.
            q = at(a,b,atan2(b-v,a-u))
            handle = [q(2.1+.29*cos(pi*k/8)+1.16*sin(pi*k/8),0,
                        y+2.4+.68*cos(pi*k/8)) for k in range(9)]
            for c,d in zip(handle,handle[1:]):
                _rod(m,c,d,.139,col)
    for h,r,t,r2,col in [(1,2.1,2.2,3.6,TEAL),(3.2,3.6,1.3,3.1,TEAL),
                         (4.5,3.1,1.1,2,SNOW),(5.6,2.3,.95,.67,GOLD)]:
        m.cyl(x,z,y+h,r,t,col,33,n=20,r2=r2)
    m.cyl(x,z,y+6.54,.69,.61,RED,33,n=10)
    _rod(m,(x+2.5,y+3,z),(x+4.75,y+5.64,z),.61,TEAL)
    _rod(m,(x+4.75,y+5.64,z),(x+5.64,y+5.89,z),.54,TEAL)
    handle = [(x-2.41-2.1*sin(pi*k/10),y+3.64+1.73*cos(pi*k/10),z) for k in range(11)]
    for a,b in zip(handle,handle[1:]):
        _rod(m,a,b,.31,TEAL)


def _tower(m,x,z,y):
    # A slim concrete shaft, an outward-leaning glass lookout and an open deck.
    profile = [(0,13.2,0,''),(.75,13.2,0,'99948b'),(.75,10.5,0,SNOW),
               (5.1,10.5,59,SEA),(5.1,11.6,33,GOLD),(5.7,11.6,33,SNOW),
               (6.5,5.6,33,TEAL),(13,3.86,0,'d5d4cb'),(44,2.95,0,'d5d4cb'),
               (49,4.4,0,SNOW),(54.2,12,33,TEAL),(55,12.1,33,GOLD),
               (55.5,11,33,IRON),(61,12.7,59,'437484'),(61.8,13.4,33,SNOW),
               (62.5,13.4,33,GOLD),(63.5,8.4,33,TEAL),(63.5,4.3,0,'a5b3b1'),
               (66.6,4.3,59,SEA),(67.4,4.6,33,SNOW),(70.3,.73,33,TEAL),
               (77,.16,33,SNOW)]
    for (h,r,_,_), (h2,r2,mat,col) in zip(profile,profile[1:]):
        m.band(polar(x,z,r,32),polar(x,z,r2,32),y+h,y+h2,col,mat)
    for i,(a,b) in enumerate(polar(0,0,1,24)):
        def point(r,h):
            return (x+a*r,y+h,z+b*r)
        _rod(m,point(11,55.5),point(12.7,61),.12,SNOW)
        if i%3==0:
            _rod(m,point(4.4,49),point(12,54.2),.25,SNOW)
            _rod(m,point(3.86,13),point(2.95,44),.18,'739191')
    m.beacons.append((x,y+77,z,.86))


def _plant(m, p, parcel, reserves, seed):
    # Keep trees out of the track envelope, entrances and shared public paths.
    site = G(parcel).buffer(-4)
    reserves += [G(a).buffer(4.4) for a in p['paths'] if G(a).intersects(site)]
    free = site.difference(sh.union_all(reserves))
    sh.prepare(free)
    rng = random.Random(seed)
    x0,z0,x1,z1 = site.bounds
    for x in np.arange(x0+4,x1,12):
        for z in np.arange(z0+4,z1,12):
            a,b = float(x)+rng.uniform(-3,3), float(z)+rng.uniform(-3,3)
            if sh.contains_xy(free,a,b) and rng.random()<.54:
                m.tree(a,b,rng.uniform(5.5,10.2))


def _sports(m,p):
    s = p['sports']
    indoor, outdoor = G(s['indoor']),G(s['outdoor'])
    _arena(m,indoor)
    _pitch(m,s)
    reserves = [indoor.buffer(8), outdoor.buffer(7)]
    for poly in (indoor,outdoor):
        path(m,poly.buffer(1.65).exterior,3.8,'c8bcaa',.15,step=5,lod=0)
    # The cross-town pedestrian links are emitted by transport.streets.
    for pts in [[(1821,-3743),(1814,-3770)], [(1864,-3582),(1819,-3530)],
                [(1941,-3690),(1981,-3722)], [(1789,-3501),(1793,-3531)],
                [(1771,-3358),(1762,-3282),(1756,-3238)]]:
        walk = LineString(pts)
        path(m,walk,7.5,'d4cabb',.2,lod=0)
        reserves.append(walk.buffer(7))
        for t in range(12,int(walk.length),22):
            a,b = walk.interpolate(t).coords[0]
            m.lamp(a+4,b,m.ground(a+4,b))
    _plant(m,p,s,reserves,1012)


def _kiosk(m,x,z,angle,col):
    y = m.ground(x,z)
    q = at(x,z,angle)
    m.box(x,z,y-.2,8,5,3.8,'e3c491',0,angle)
    m.box(x,z,y+3.58,8.7,5.72,.34,col,33,angle,roof='687880')
    a,b,c = q(0,2.54,y+1.1)
    m.box(a,c,b,6,.16,1.91,'293b47',59,angle,2)
    a,b,c = q(0,2.97,y+1)
    m.box(a,c,b,6.41,1.22,.24,col,0,angle,2)
    for i in range(11):
        a,b,c = q((i-5)*.74,3.16,y+3.06)
        m.box(a,c,b,.74,1.98,.44,col if i%2 else SNOW,0,angle,2)


def _fair(m,p):
    fair = p['amusement']
    loop = G(fair['loop'])
    # The existing wheel and loading pavilions occupy the start of the avenue.
    avenue = substring(G(fair['avenue']),37,-6)
    path(m,loop,4.6,'ceb797',.14,lod=0)
    path(m,avenue,8.8,'e4cba4',.21,lod=0)
    reserves = [loop.buffer(5.4), avenue.buffer(8.1), G(fair['coaster']).buffer(10),
                G(fair['wheel']).buffer(66),LineString([(2054,-2642),(2109,-2641)]).buffer(8)]
    _coaster(m,fair)
    rides = {'旋转木马':_carousel, '飞椅':_swings, '转杯':_cups, '观景塔':_tower}
    for item in fair['rides']:
        g = G(item)
        x,z = g.centroid.coords[0]
        base = m.base(g)+.08
        m.prism(g,base-.93,base,'b19c85',46,'e3ceac')
        rides[item['name']](m,x,z,base)
        reserves.append(g.buffer(4.8))

    walks = [[(2011,-2568),(2004,-2562)],[(2038,-2590),(2074,-2580)],
             [(2105,-2607),(2106,-2623)],[(2105,-2545),(2102,-2525)],
             [(2136,-2574),(2169,-2569)],[(2195,-2589),(2201,-2615)],
             [(2178,-2547),(2156,-2501)],[(2207,-2549),(2233,-2516)],
             [(2265,-2502),(2289,-2505)],[(2237,-2483),(2231,-2464)],
             [(2075,-2623),(2075,-2638)],[(2247,-2674),(2271,-2686)]]
    for pts in walks:
        walk = LineString(pts)
        path(m,walk,5.4,'d6bea0',.18,lod=0)
        reserves.append(walk.buffer(5.3))
    # Small concessions along the broader walks, leaving the entrances clear.
    for i,(x,z,ang) in enumerate([(2046,-2583,.27),(2062,-2578,.27),
                                   (2143,-2563,.1),(2159,-2562,.1),
                                   (2152,-2632,.09),(2166,-2631,.1),(2180,-2629,.13),
                                   (2264,-2513,-.12),(2277,-2515,-.12)]):
        _kiosk(m,x,z,ang,[RED,TEAL,GOLD][i%3])
        reserves.append(Point(x,z).buffer(9))
    for line,off,spacing in [(loop,2.6,42),(avenue,4.8,23)]:
        for i,t in enumerate(range(12,int(line.length)-7,spacing)):
            x,z = line.interpolate(t).coords[0]
            a,b = line.interpolate(t+1).coords[0]
            side = off if i%2 else -off
            x,z = x-side*(b-z),z+side*(a-x)
            if not any(g.contains(Point(x,z)) for g in reserves[2:]):
                m.lamp(x,z,m.ground(x,z))
    _plant(m,p,fair,reserves,2152)


def build(m,p):
    _sports(m,p)
    _fair(m,p)
