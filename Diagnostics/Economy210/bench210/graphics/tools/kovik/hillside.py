"""Kovik hill houses. Local +u looks out over the valley, v follows the frontage."""
from math import cos, hypot, pi, sin
from random import Random

from mesh import at, basis, rect
from terrain import G


# Render, timber, standing seam, fascia, glass. Keep the two roof volumes related.
FINISHES = [
    ('ddd5c7', 'a26c46', '53595b', 'ece7dc', '486973'),
    ('bcae99', '80583e', '45494a', 'd6c8b4', '506d74'),
    ('e1dbcd', 'b88455', '827e74', '574d42', '446169'),
    ('868781', 'b6875f', '454948', 'c7c5b8', '49636b'),
    ('cec3ad', '9b653e', '726b62', 'e1decb', '57717a'),
    ('e5ded0', '795642', '999893', 'ddd5c9', '4c6b78'),
    ('645c54', 'ad7552', '4d5458', 'b7b2a5', '455f65'),
]
STEEL = '363d3e'


class House:
    def __init__(self, m, obj, seed):
        self.m = m
        self.g = G(obj)
        self.floors = obj['storeys']
        self.r = Random(seed)
        self.wall, self.wood, self.roof, self.trim, self.glass = self.r.choice(FINISHES)
        x, z, width, length, yaw = basis(self.g)
        self.u, self.v = width/2, length/2

        # Prefer the bay to the west, except on spurs that fall away to the east.
        if cos(yaw) > 0:
            yaw += pi
        dx, dz = cos(yaw)*self.u, sin(yaw)*self.u
        if m.ground(x+dx, z+dz) - m.ground(x-dx, z-dz) > 1.5:
            yaw += pi
        self.yaw = yaw
        self.q = at(x, z, yaw)

        # The two rows of houses trace their drives in opposite directions.
        entry, road = sorted(G(obj['access']).coords, key=lambda p: hypot(p[0]-x, p[1]-z))
        self.side = 1 if (entry[0]-x)*cos(yaw)+(entry[1]-z)*sin(yaw) > 0 else -1
        self.door = (entry[1]-z)*cos(yaw)-(entry[0]-x)*sin(yaw)
        self.turn = ((road[1]-entry[1])*cos(yaw)-(road[0]-entry[0])*sin(yaw)) / hypot(
            road[0]-entry[0], road[1]-entry[1])
        u, v = self.u*self.side, self.door
        self.hand = -1 if v > 0 else 1
        if abs(v) < self.v-6:
            crossfall = self.grade(u,v+5)-self.grade(u,v-5)
            self.hand = (-1 if crossfall > 0 else 1) if abs(crossfall) > .16 else self.r.choice([-1, 1])
        # A level threshold clears the high corner of the garage on a cross slope.
        high = max(self.grade(u, max(-self.v,min(self.v,v+i*self.hand))) for i in (-3.1, 0, 3.1, 5.55))
        self.sill = max(m.ground(*entry)+.34, high+.21)

    def grade(self, u, v):
        x, _, z = self.q(u, v, 0)
        return self.m.ground(x, z)

    def panel(self, u, a, b, y, top, color, mat=0, lod=1):
        q = self.q
        pts = [q(u, a, y), q(u, a, top), q(u, b, top), q(u, b, y)]
        self.m.face(pts if u > 0 else pts[::-1], color, mat, lod)

    def slab(self, back, front, a, b, y, depth, edge, cap, slope=0, mat=0, lod=0):
        """Slab including its soffit. y is the height of the upper surface at u=0."""
        ring = [(back, a), (front, a), (front, b), (back, b)]
        top = [self.q(u, v, y+u*slope) for u, v in ring]
        low = [(x, t-depth, z) for x, t, z in top]
        self.m.face(top[::-1], cap, mat, lod)
        self.m.face(low, '877865', 0, lod)
        for i in range(4):
            self.m.face([low[i-1], top[i-1], top[i], low[i]], edge, 0, lod)

    def garage(self):
        m, r, q = self.m, self.r, self.q
        s, v, y = self.side, self.door, self.sill
        u = s*self.u
        hand = self.hand
        w = r.uniform(2.15, 2.83)
        # Leave a walk-in door at the approach when a diagonal drive meets a corner.
        if self.v-abs(v) < w+.5:
            door = hand*(1-self.v)
            car = door+hand*(w+1.35)
        else:
            car = v
            door = car+hand*(w+1.35)
        a, b = min(car-w, door-.98)-.25, max(car+w, door+.98)+.25
        a, b = max(a, -self.v), min(b, self.v)
        self.approach = (a-.32, b+.32)
        self.panel(u+s*.05, a, b, y-.34, y+2.87, STEEL)
        self.panel(u+s*.08, car-w, car+w, y, y+2.45, self.wood)
        for i in range(1, 5):
            self.panel(u+s*.11, car-w, car+w, y+i*.49, y+i*.49+.035, '563e30')
        self.panel(u+s*.11, door-.67, door+.67, y, y+2.43, self.wood)
        self.panel(u+s*.14, door-.53, door-.18, y+.26, y+2.34, self.glass, 59)
        self.panel(u+s*.17, door+.42, door+.49, y+.87, y+1.48, 'c8b380', 33)
        self.panel(u+s*.13, door+.75, door+.89, y+1.54, y+1.91, 'ffd297', 47)
        self.slab(min(u,u+s*1.26), max(u,u+s*1.26), a, b, y+2.96, .18,
                  self.trim, self.roof, lod=1)

        # Only flare the last few metres of the existing access strip.
        end = u + s*3.5*(1-self.turn**2)**.5
        center = v + self.turn*3.5
        def toe(t):
            return q(end, t, self.grade(end, t)+.23)
        apron = [q(u,a,y), q(u,b,y), toe(center+1.54), toe(center-1.54)]
        if s < 0:
            apron.reverse()
        m.face(apron, 'a69f91', 46, 1)
        for i in (0, 2):
            x0, _, z0 = apron[i]
            x1, _, z1 = apron[i-1]
            bottom = min(m.ground(x0,z0),m.ground(x1,z1))-.31
            m.face([(x0,bottom,z0), apron[i], apron[i-1], (x1,bottom,z1)], '897f72', 0, 1)

    def room(self, back, front, a, b, y, height, angle, lounge, overhang, end):
        """Two interlocking roof pitches with a glazed living bay and a private wing."""
        m, r, q = self.m, self.r, self.q
        top = y+height
        wall = self.wall if lounge else r.choice([self.wall, self.wood])
        ring = [(back, a), (front, a), (front, b), (back, b)]
        for i, (u, v) in enumerate(ring):
            x, z = ring[i-1]
            view = i == 2 or (i == end and lounge)
            color, mat = (self.glass, 59) if view else (wall, 57)
            m.face([q(x,z,y), q(x,z,top+x*angle), q(u,v,top+u*angle), q(u,v,y)], color, mat)
        left, right = (a-.59, b) if end == 1 else (a, b+.59)
        cap = self.roof if angle or not lounge else r.choice(['a29f94', '89877e', self.roof])
        self.slab(back-.55, front+overhang, left, right, top+.29, .29, self.trim, cap, angle, 60)

        # Deep mullions on the glass wall, cedar fins over the bedroom glazing.
        eave = top+front*angle
        if lounge:
            count = max(3, round((b-a)/3.5))
            for i in range(count+1):
                t = a+.08+(b-a-.16)*i/count
                self.panel(front+.06, t-.075, t+.075, y, eave, STEEL, 33)
            self.panel(front+.08, a, b, eave-.23, eave, STEEL)
            if r.random() < .36:
                # Flue and separate folded metal cap at the uphill end of the roof.
                x = back+1.47
                cx, _, cz = q(x,(a+b)/2,0)
                y0 = top+x*angle
                m.box(cx,cz,y0,.92,1.57,1.26,'716a60',0,self.yaw,2)
                m.box(cx,cz,y0+1.26,1.1,1.74,.16,STEEL,33,self.yaw,2)
        else:
            c = (a+b)/2
            stop = c+(b-a)*.13
            self.panel(front+.08, a, stop, y, eave, '45372e')
            n = min(9, round((stop-a)/.58))
            for i in range(n):
                t = a+(stop-a)*(i+.5)/n
                x, _, z = q(front+.13,t,0)
                m.box(x,z,y,.32,.21,eave-y,self.wood,0,self.yaw,1)
            # A bank of framed skylights follows the actual roof plane.
            if r.random() < .62:
                self.slab(-2.72,2.71,c-1.32,c+1.32,top+.36,.09,STEEL,'828481',angle,lod=2)
                for i in range(3):
                    x = -2.6+i*1.78
                    pts = [(x,c-1.18),(x,c+1.18),(x+1.63,c+1.18),(x+1.63,c-1.18)]
                    m.face([q(u,v,top+.38+u*angle) for u,v in pts], '42525a', 33, 2)

    def terrace(self, face, a, b, y, pool):
        m, r, q = self.m, self.r, self.q
        u = self.u
        lip = u+r.uniform(1.88 if self.side == 1 else 1.05, 2.45)
        self.slab(u+.11, lip, a, b, y, .32, self.trim, 'b29471')
        if pool:
            length = min(9.2, (b-a)*.63)
            mid = (a+b)/2+r.uniform(-.55, .55)
            self.slab(lip-3.78,lip-.46,mid-length/2-.26,mid+length/2+.26,
                      y+.09,.1,'b5ab95','d7d0bc')
            for pad, h, color in [(.08,.12,'487674'), (0,.14,'52a3a3')]:
                near, far = lip-3.52-pad, lip-.72+pad
                v0, v1 = mid-length/2-pad, mid+length/2+pad
                m.face([q(near,v0,y+h), q(near,v1,y+h), q(far,v1,y+h), q(far,v0,y+h)], color)
        # Continuous rail with returns and an under-slung steel girder.
        m.beam(q(lip,a,y+1), q(lip,b,y+1), .095,.095, STEEL, 33, 1)
        self.panel(lip, a, b, y+.04, y+.98, '698186', 33)
        for t in (a, b):
            m.beam(q(face,t,y+1), q(lip,t,y+1), .09,.09, STEEL, 33, 1)
            pts = [q(face,t,y), q(face,t,y+.98), q(lip,t,y+.98), q(lip,t,y)]
            m.face(pts if t == a else pts[::-1], '698186', 33, 1)
        m.beam(q(lip-.38,a,y-.45), q(lip-.38,b,y-.45), .32,.28, STEEL, 33, 2)
        n = max(2, round((b-a)/5.2))
        for i in range(n+1):
            t = a+.25+(b-a-.5)*i/n
            self.panel(lip+.06, t-.05, t+.05, y, y+1, STEEL, 33)
            if self.side == 1 and self.approach[0] < t < self.approach[1]:
                continue
            x, _, z = q(lip-.38, t, 0)
            footing = m.ground(x,z)-.45
            m.box(x,z,footing,.31,.33,y-.44-footing,STEEL,33,self.yaw,2)
            if y-footing > 5.2:
                m.beam(q(lip-.38,t,y-2.6), q(u,t,y-.36), .18,.23, STEEL, 33, 1)
        # A partial pergola shades the seating end; leave pool decks open to the sun.
        if not pool and r.random() < .41:
            start = a+.48 if r.random() < .5 else b-5.28
            for t in (start, start+4.8):
                x, _, z = q(lip-.4,t,0)
                m.box(x,z,y,.17,.17,2.72,STEEL,33,self.yaw,2)
            m.beam(q(lip-.4,start-.25,y+2.65),q(lip-.4,start+5.05,y+2.65),.17,.2,STEEL,33,2)
            for i in range(7):
                t = start+.8*i
                m.beam(q(face,t,y+2.83),q(lip-.16,t,y+2.83),.23,.18,self.wood,0,2)

    def build(self):
        m, r = self.m, self.r
        u, v = self.u, self.v
        # Include intermediate grades along the long edges of the retaining wall.
        heights = [self.grade(u*i/2,v*j/3) for i in range(-2,3) for j in range(-3,4)]
        step = r.uniform(3.28, 3.59)
        living = max(self.sill+(self.floors-1)*step, max(heights)+.48)
        base = living-(self.floors-1)*step
        stone = r.choice(['81796e', 'a49986', '928d80', '76746b'])
        m.prism(self.g, min(heights)-.62, base+.15, stone, 46, cap=False)
        m.prism(self.g, base+.15, living-.32, self.wall, 57, cap=False)
        for i in range(1, self.floors-1):
            x, _, z = self.q(0,0,0)
            floor = base+i*step
            m.extrusion(rect(x,z,2*u+.25,2*v+.25,self.yaw),floor-.23,floor,self.trim,lod=2,cap=False)
        self.slab(-u-.11,u+.11,-v-.11,v+.11,living,.32,self.trim,'b29471')
        self.garage()

        left, right = -v+r.uniform(.4,1.25), v-r.uniform(.4,1.25)
        hand = r.choice([-1,1])
        split = hand*v*r.uniform(.15,.47)
        a, b, c, d = (left, split, split, right) if hand > 0 else (split, right, left, split)
        pool = b-a > 12 and r.random() < .25
        face = u-(r.uniform(3.9,4.6) if pool else r.uniform(1.14,3.14))
        pitch = r.choice([0,0,0,.076,.119,-.067])
        wing_pitch = r.choice([0,-pitch,.065])
        h = 3.4+abs(pitch)*u
        other = r.uniform(3.02,3.96)+abs(wing_pitch)*u
        self.room(-u+r.uniform(.5,2),face,a,b,living,h,pitch,True,
                  r.uniform(.88,2.18),1 if hand > 0 else 3)
        self.room(-u+.62,u-r.uniform(.19,.89),c,d,living,other,wing_pitch,False,
                  .62,3 if hand > 0 else 1)
        self.terrace(face,a,b,living,pool)
        m.shell(self.g,self.sill,living+max(h,other)+.29,self.wall,4)


def build(m, p):
    for i, obj in enumerate(p['hillside']['homes']):
        House(m, obj, 7235+i).build()
