"""Detail pass over the college, north blocks, station shops and south bank."""
import random
from math import atan2, cos, hypot, pi, sin, tau

import shapely as sh
from shapely.geometry import LineString, Polygon

from architecture import PROFILES
from mesh import G, at, basis, contour, pairs, rect


ZINC = '4c6267'
CEDAR = 'b88355'
PINE = 'd4be97'
COPPER = '4b7c73'
GLASS = '527681'


class Frame:
    """Local metres along/across a roof, or along/out from a facade."""
    def __init__(self, m, x, z, yaw):
        self.m, self.yaw, self.p = m, yaw, at(x, z, yaw)

    def box(self, u, v, y, w, d, h, color, mat=0, lod=1, roof=None):
        x, _, z = self.p(u, v, y)
        self.m.box(x, z, y, w, d, h, color, mat, self.yaw, lod, roof)

    def area(self, u, v, w, d):
        x, _, z = self.p(u, v, 0)
        return Polygon(rect(x, z, w, d, self.yaw))


def clock(m, x, z, yaw, e):
    # A brick shaft, stone clock stage and a patinated, open-sided lantern.
    f = Frame(m, x, z, yaw)
    f.box(0, 0, e, 7.9, 7.9, 1, 'bfab8c', 46, 0)
    f.box(0, 0, e+1, 7.3, 7.3, 13, '954730', 54, 0)
    f.box(0, 0, e+14, 7.9, 7.9, .55, PINE, 46, 0)
    f.box(0, 0, e+14.55, 7.4, 7.4, 7.1, 'a45236', 0, 0)
    f.box(0, 0, e+21.65, 8.1, 8.1, .65, 'deccab', 46, 0)
    for side in range(4):
        p = at(x, z, yaw + side*pi/2)
        def dial(t, r, depth=3.83):
            return p(-r*sin(t), depth, e+18.1+r*cos(t))
        for i in range(24):
            a, b = i*tau/24, (i+1)*tau/24
            m.face([dial(a, 0), dial(a, 2.52), dial(b, 2.52)], '233d40', 0, 2)
            m.face([dial(a, 2.52), dial(a, 2.77), dial(b, 2.77), dial(b, 2.52)], 'd5ac62', 33, 2)
            if i%2 == 0:
                m.face([dial(a-.044, 2, 3.9), dial(a-.044, 2.37, 3.9),
                        dial(a+.044, 2.37, 3.9), dial(a+.044, 2, 3.9)], 'ffdc8b', 47, 1)
        for t, length in ((11*pi/36, 1.38), (-pi/3, 1.96)):
            m.face([dial(t-pi/2, .15, 3.95), dial(t, length, 3.95),
                    dial(t+pi/2, .15, 3.95), dial(t+pi, .29, 3.95)], 'ffe0a0', 47, 2)
    for u in (-3.36, 3.36):
        for v in (-3.36, 3.36):
            f.box(u, v, e+1, .68, .68, 13, 'ba7249', 0, 2)
            f.box(u*.68, v*.68, e+24, .54, .54, 3.5, ZINC, 33, 0)
    for y, w, h, top in ((22.3, 8.4, 1.7, 5.7), (27.5, 6.5, 2.4, 2.8), (29.9, 2.8, 6.2, .38)):
        m.band(rect(x,z,w,w,yaw), rect(x,z,top,top,yaw), e+y, e+y+h, COPPER, 33)
    f.box(0, 0, e+24, 5.7, 5.7, .22, ZINC, 33, 0)
    m.cyl(x,z,e+24.2,.89,1.9,'b88b45',33,2,10,.37)
    m.cyl(x,z,e+26.1,.12,1.4,ZINC,33,2,8)
    m.cyl(x,z,e+36,.24,1.45,'dfb462',33,2,8)


def link(m, a, b, clear):
    # Solve the overlap of two facing walls in the first wall's frame. The
    # span is wall-to-wall even where one lab has an irregular clipped plan.
    for u, v in pairs(contour(a)):
        dx, dz = v[0]-u[0], v[1]-u[1]
        length = hypot(dx, dz)
        if length < 7:
            continue
        c, s = dx/length, dz/length
        for j, k in pairs(contour(b)):
            span = (j[0]-u[0])*s - (j[1]-u[1])*c
            if not 8 < span < 14 or abs((k[0]-j[0])*s - (k[1]-j[1])*c) > .01:
                continue
            lo = max(0, (k[0]-u[0])*c + (k[1]-u[1])*s)
            hi = min(length, (j[0]-u[0])*c + (j[1]-u[1])*s)
            if hi-lo < 7:
                continue
            mid = (hi+lo)/2
            f = Frame(m, u[0]+mid*c, u[1]+mid*s, atan2(-c,s))
            if not clear(f.area(span/2, 0, span+.3, 4.4)):
                continue
            y = max(m.base(a),m.base(b))+5.95
            f.box(span/2,0,y,span+.1,3.78,.43,ZINC,33,0)
            f.box(span/2,0,y+.43,span+.1,3.42,2.81,GLASS,59,0)
            f.box(span/2,0,y+3.24,span+.1,3.84,.28,COPPER,33,0)
            for side in (-1,1):
                for i in range(4):
                    m.beam(f.p(i*span/4,side*1.77,y+.4+2.84*(i%2)),
                           f.p((i+1)*span/4,side*1.77,y+3.24-2.84*(i%2)),.21,.19,PINE,33,2)
            return


def portico(m, g, clear):
    # Clipped teaching blocks lack an entrance in the standard building pass.
    # Work directly on a surveyed segment, with a stone stair to its sill.
    y = m.base(g)
    for a,b in sorted(pairs(contour(g)),key=lambda pair: -LineString(pair).length):
        length = hypot(a[0]-b[0],a[1]-b[1])
        if length < 15:
            break
        width = min(13.,length*.58)
        f = Frame(m,(a[0]+b[0])/2,(a[1]+b[1])/2,atan2(a[1]-b[1],a[0]-b[0]))
        entry = f.area(0,2,width+1,3.99)
        lo,hi = m.range(entry)
        if y-lo > 1.32 or hi > y+.25 or entry.intersects(g) or not clear(entry):
            continue
        for n in range(3):
            d = 3.86-n*.49
            top = y+.12+.24*n
            f.box(0,d/2,lo,width-.32*n,d,top-lo,'c7b592',46,2)
            lo = top
        f.box(0,.22,y+.6,width-.8,.48,6.4,'416872',59,2)
        for i in range(5):
            f.box((width-.65)*(.25*i-.5),.64,y+.6,.53,1.31,6.5,'d5ba8f',46,2)
        f.box(0,.76,y+7.1,width+.14,1.55,.47,'b79b77',46,2)
        f.box(0,1.99,y+3.74,width-.86,2.99,.3,COPPER,33,2)
        for u in (-.29*width,.29*width):
            m.beam(f.p(u,.48,y+5.79),f.p(u,3.34,y+4.01),.12,.12,ZINC,33)
        return


def dormers(f, w, d, e):
    # Half-hip clear at either end. Back edges land on the existing roof plane.
    side = 1 if sin(f.yaw) > 0 else -1
    front = .36*w
    pitch = min(5.9,.19*w)*2/w
    y = e+pitch*(w/2-front)
    depth = 1.42/pitch
    p, face = f.p, f.m.face
    for v in (-.21*d, .21*d):
        a, b = (p(side*front,v+t,y) for t in (-1.56,1.56))
        l, r = (p(side*front,v+t,y+1.42) for t in (-1.56,1.56))
        u, z = (p(side*(front-depth),v+t,y+1.42) for t in (-1.56,1.56))
        face([a,b,r,l][::-side],'d9c6a1',0,2)
        face([a,l,u][::-side],COPPER,33,2)
        face([b,z,r][::-side],COPPER,33,2)
        face([l,r,z,u][::-side],COPPER,33,2)
        f.box(side*(front+.04),v,y+.17,.13,2.7,1.06,'344f59')
        f.box(side*(front+.13),v,y+.17,.09,.12,1.06,PINE)


def terrace(f, w, d, e, rng, glasshouse):
    # The existing service core occupies ±.215 w, ±.18 d. The PV arrays
    # occupy +.24 to +.40 w. This L shape wraps their two free sides.
    leaves = rng.choice(('758953','839550','627b4a','899458'))
    timber = rng.choice((CEDAR,'bc9468','ab7751'))
    t = rng.choice((-1,1))
    f.box(-.35*w,0,e,.22*w,.91*d,.29,timber,0,2)
    f.box(-.35*w,-t*.25*d,e+.29,.215*w,.4*d,.24,'706e59',0,2,leaves)
    f.box(-.013*w,-t*.347*d,e,.41*w,.216*d,.46,'948f75',0,2,leaves)
    f.box(-.45*w,t*.20*d,e+.29,.17,.49*d,.96,ZINC,33)
    f.box(-.35*w,t*.45*d,e+.29,.21*w,.14,.96,ZINC,33)
    if glasshouse:
        f.box(-.015*w,t*.34*d,e,.394*w,.217*d,2.87,GLASS,59,2)
        f.box(-.015*w,t*.34*d,e+2.87,.424*w,.232*d,.31,'ded7be',0,2,COPPER)
        for i in (-1,0,1):
            f.box((-.015+i*.11)*w,t*.34*d,e+3.18,.084*w,.16*d,.12,'365566')
    else:
        f.box(-.33*w,t*.35*d,e+.29,.15*w,1.3,.72,'ac8864',0,1,'4e743f')
        f.box(-.33*w,t*.12*d,e+.29,.15*w,.77,.48,'8a6047')


def courtyard(f, width, y):
    # Raised cedar deck against the short wall, clear of both balcony stacks.
    w = min(13.,width*.64)
    deck = f.area(0,2.81,w,5.62)
    floor = f.m.range(deck)[0]
    f.box(0,2.81,floor,w,5.62,y+.57-floor,'8e8371',46,2,CEDAR)
    f.box(0,.15,y+.57,.61*w,.32,2.43,GLASS,59)
    for s in (-1,1):
        f.box(s*(w/2-.58),2.8,y+.57,.98,5.53,.92,'b09877',0,2,'58733d')
        f.box(s*w*.24,5,y+.57,w*.27,.77,.51,'774c36')
    for u in (-.31*w,.01*w):
        f.box(u,4.35,y+.57,.22,.22,2.45,'825634')
    f.box(-.15*w,4.35,y+3,.37*w,.24,.21,'966742')
    for i in range(5):
        f.box(w*(.017-.084*i),2.37,y+3.2,.24,4.74,.18,PINE)


def shop(f, u, width, y, e, rng, bay):
    color = rng.choice(('9e4533','ce9043','406b60','823832','435767'))
    f.box(u,.13,y+.54,width,.32,2.5,'395867',59,2)
    for s in (-1,0,1):
        f.box(u+s*(width/2-.18),.32,y+.54,.24,.23,2.36,PINE)
    p = f.p
    for a, b in ((u-width/2,u-.18),(u+.18,u+width/2)):
        f.m.face([p(a,.18,y+3.1),p(a,1.89,y+2.64),p(b,1.89,y+2.64),p(b,.18,y+3.1)],color,0,2)
        f.m.face([p(a,1.89,y+2.64),p(a,1.89,y+2.36),p(b,1.89,y+2.36),p(b,1.89,y+2.64)],color,0,2)
        f.box((a+b)/2,.37,y+2.55,(b-a)*.68,.14,.13,'ffcc80',47)
    if bay:
        # Station shop houses have a glazed stair bay between bronze fins.
        w = width*.36
        f.box(u,.47,y+3.62,w,.99,e-y-4.4,GLASS,59,2)
        for s in (-1,1):
            f.box(u+s*w/2,.54,y+3.62,.34,1.14,e-y-4.32,'ac8057',33,2)
        f.box(u,.56,e-.78,w+.52,1.18,.28,PINE,0,2)


def build(m, p):
    lots = p['ordinaryBuildings']
    plans = [G(o) for o in lots]
    # Keep balcony, curb, tree crown and railway clearances when projecting
    # outside the wall. Reservations also keep facing neighbours apart.
    roads = [G(o).buffer((4.3,7.32,10.75)[o['roadClass']]+.35) for o in p['roads']]
    streets = sh.STRtree(roads)
    rail = p['railway']
    station = G(rail['station'])
    protected = [G(rail['reserve']),station,G(p['river']).buffer(8),
                 G(p['lake']).buffer(22),G(p['sports']),G(p['southPark']),G(p['hillside'])]
    protected += [G(o) for o in p['lots']+p['parks']+p['cbd']['blocks']]
    protected += [G(p['industrialQuarter']),G(p['amusement']),G(p['historic']['wall']['reserve'])]
    protected += [G(o).buffer(2) for o in p['paths']]
    protected += [sh.Point(x,z).buffer(r+.4) for x,_,z,_,r,*_ in m.trees]
    obstacles = sh.STRtree([g.buffer(1.57) for g in plans]+roads+protected)
    reserved = []

    def clear(area, *owners):
        if any(k not in owners for k in obstacles.query(area,predicate='intersects')):
            return False
        if any(area.intersects(other) for other in reserved):
            return False
        reserved.append(area)
        return True

    # Studios around the technology campus, in the approved v5 parcel order.
    for i, j in ((1434,1433),(1421,1420),(1419,1418),(1376,1375),(1402,1401),(1381,1383)):
        if lots[i]['zone'] == lots[j]['zone'] == 'education':
            link(m, plans[i], plans[j], lambda g: clear(g,i,j))

    # Garden, dormer, courtyard and shop frequencies per eligible parcel.
    rates = {'north': (.17,.31,.17,.07), 'nova': (.4,.22,.24,.32),
             'mixed': (.34,.18,0,.41), 'south': (.3,.21,.2,.15),
             'education': (1,.7,0,0)}
    for i, obj in enumerate(lots):
        zone = obj['zone']
        if zone not in rates:
            continue
        g = plans[i]
        x,z,w,d,yaw = basis(g)
        if zone == 'education' and 380 < g.area <= .96*w*d:
            portico(m,g,lambda area: clear(area,i))
        if w < 16 or d < 23 or g.area < .99999*w*d:
            continue
        # Replay the first three draws from architecture.neighbourhood, without
        # consuming its generator or guessing the eaves from the footprint.
        palette, low, high, _, chance = PROFILES[zone]
        r = random.Random(23187+i)
        r.choice(palette.split())
        levels = r.randint(low,high)
        pitched = r.randrange(100) < chance
        y = m.base(g)
        e = y+3.36*levels+.52
        f = Frame(m,x,z,yaw)
        rng = random.Random(76213+i)
        garden, loft, court, retail = rates[zone]
        if zone == 'nova' and g.distance(station) < 240:
            retail = .88
        if i == 1434 and zone == 'education' and not pitched:
            tx,_,tz = f.p(-w*.12,-d*.335,e)
            clock(m,tx,tz,yaw,e)
        elif pitched:
            if rng.random() < loft:
                dormers(f,w,d,e)
        elif rng.random() < garden:
            terrace(f,w,d,e,rng,zone in ('mixed','education') or rng.random() < .42)

        # Only use the short ends. Both long faces already carry balconies or
        # an entrance canopy in the underlying architecture pass.
        if zone == 'education':
            continue
        ends = []
        for s in (-1,1):
            cx,_,cz = f.p(0,s*d/2,0)
            end = Frame(m,cx,cz,yaw if s > 0 else yaw+pi)
            tx,_,tz = end.p(0,37,0)
            ray = LineString([(cx,cz),(tx,tz)])
            origin = sh.Point(cx,cz)
            hits = streets.query(ray, predicate='intersects')
            dist = min((origin.distance(roads[k]) for k in hits), default=100)
            ends.append((dist,end))
        ends.sort(key=lambda item:item[0])
        dist, front = ends[0]
        if dist < 34 and rng.random() < retail:
            size = min(14.,w*.73)
            u = rng.uniform(-.07,.07)*w
            opening = front.area(u,dist*.5,3,dist)
            if (dist > 2.4 and all(k == i for k in obstacles.query(opening,predicate='intersects')
                                    if k < len(plans)) and clear(front.area(u,1.08,size+.6,2.2),i)):
                shop(front,u,size,y,e,rng,zone in ('nova','mixed') and rng.random()<.74)
        dist, back = ends[-1]
        if dist > 10 and rng.random() < court:
            footprint = back.area(0,3,min(13.,w*.64)+.6,6.3)
            lo,hi = m.range(footprint)
            if hi < y+.42 and y-lo < 1.35 and clear(footprint,i):
                courtyard(back,w,y)
