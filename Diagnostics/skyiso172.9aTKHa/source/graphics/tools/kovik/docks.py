"""Kovik west port. Frames run inland (u) and along the quay towards the stern (v)."""
from math import atan2, cos, sin, pi
from random import Random

from mesh import G, Polygon, at, basis, contour, lift, polar, rect
from architecture import roof

YARD = 6.02
APRON = 6.10
STEEL, GLASS, DARK = '637379', '365767', '323e44'
CREAM, WHITE, AMBER = 'e2d7b9', 'e8e8dd', 'e6b340'
BOXES = ('9b4531', 'bc5032', 'a6603d', '374f6a', '557991', '81715c',
         '2f6268', '387e7c', 'ce9941', 'cfc9b6', '823f3c', '5a715e')


class Frame:
    def __init__(self, mesh, x, z, yaw=0):
        self.m, self.x, self.z, self.a = mesh, x, z, yaw
        self.p = at(x, z, yaw)

    def xy(self, u, v):
        return self.p(u, v, 0)[::2]

    def uv(self, x, z):
        a, b = x-self.x, z-self.z
        return a*cos(self.a)+b*sin(self.a), b*cos(self.a)-a*sin(self.a)

    def offset(self, u, v):
        return Frame(self.m, *self.xy(u, v), self.a)

    def box(self, u, v, y, w, d, h, color, mat=0, lod=0, top=None, shell=False):
        r = rect(*self.xy(u, v), w, d, self.a)
        self.m.extrusion(r, y, y+h, color, mat, top, lod)
        if shell:
            self.m.shell(Polygon(r), y, y+h, color)

    def stripe(self, u, v, y, w, d, color, lod=1):
        r = rect(*self.xy(u, v), w, d, self.a)
        self.m.face([lift(q, y) for q in reversed(r)], color, lod=lod)

    def beam(self, start, end, size, color, lod=1, deep=None):
        self.m.beam(self.p(*start), self.p(*end), size, deep or size, color, 33, lod)

    def drum(self, u, v, y, r, h, color, r2=None, lod=1, n=8):
        self.m.cyl(*self.xy(u, v), y, r, h, color, 33, lod, n, r2)


def berth_frame(m, line):
    (x,z), (a,b) = line.coords
    return Frame(m, x, z, atan2(x-a, b-z))


def quay(f, length, cargo):
    # The wall itself is the vertical seaward face of the surveyed apron.
    # The rubber panels fit into the ship's 1.68 m stand-off.
    f.box(.45, length/2, 5.37, .84, length, .86, 'c0b9a7')
    f.stripe(1.85, length/2, APRON+.055, .32, length, AMBER, 2)
    for v in range(8, round(length), 16):
        f.box(-.56, v, .6, 1.2, 2.7, 4.7, '273034', lod=2)
        f.box(-1.21, v, .92, .34, 2.45, 4.1, '394140', lod=1)
        f.drum(1.05, v, APRON, .47, .84, '453f37')
        f.drum(1.05, v, APRON+.8, .65, .21, AMBER)
        f.stripe(.46, v, 6.26, .78, 4.2, AMBER)
    for u in ((5.4, 43.3) if cargo else (4.2, 28)):
        f.stripe(u, length/2, APRON+.044, .46, length, DARK if cargo else CREAM, 2)
        if cargo:
            f.box(u, length/2, APRON+.045, .18, length, .15, 'afa995', 33, 1)
    for v in range(5, round(length), 10):
        for u in ((15,24,33) if cargo else (16,)):
            f.stripe(u, v, APRON+.044, .22, 4.5, CREAM)


def quay_crane(f, trolley, paint):
    # Paired rail bogies under the four legs, cantilevered girders above.
    for x, top in ((5.4, 9.5), (43.3, 35.5)):
        f.box(x, 0, 10.2, 1.8, 20.3, 1.9, paint, 33)
        for s in (-1, 1):
            v = s*8.4
            f.box(x, v, 6.3, 2.3, 6.9, 1.8, DARK, 33, 2)
            f.box(x, v, 8, 2.7, 7.6, 2.4, AMBER, 33)
            f.beam((x, v, 11), (top, 4.96*s, 42), 2.05, paint, 0, 3.7)
            f.beam((x, v, 12), (top, -4.96*s, 38), .67, paint, 2, 1.5)
        f.box(top, 0, 39.5, 3.5, 13, 2.4, paint, 33)
    for s in (-1,1):
        v = s*4.96
        f.box(2, v, 41.6, 88, 1.45, 2.05, paint, 33)
        f.box(2, v, 43.65, 88, 1.68, .34, CREAM, 33, 2)
        f.beam((9.5, v, 42), (13.4, v, 69), 1.68, paint, 0, 3)
        f.beam((34, v, 42), (13.4, v, 69), 1.48, paint, 0, 2.4)
        for tip in (-41, -19, 45):
            f.beam((13.4, v, 69), (tip, v, 43.8), .29, DARK, 2, .43)
        f.beam((5.4, s*8, 12), (35.5, v, 39.7), .8, paint, 2, 1.5)
        for u in (trolley-1.8, trolley+1.8):
            f.beam((u,s*3.5,27.2), (u,s*3.5,41), .13, DARK, 1)
    f.box(13.4, 0, 68, 2.94, 12.2, 2.3, CREAM, 33)
    f.box(38, 0, 44, 13, 10.2, 5.3, CREAM, 33, top='86796b', shell=True)
    f.box(38, 0, 45, 13.2, 10.5, 1, paint, 33, 2)
    f.box(trolley, 0, 40.7, 6.5, 11.5, 2, STEEL, 33)
    f.box(trolley+3, 4.8, 37.5, 2.8, 3.3, 3.2, GLASS, 59, 2, WHITE)
    f.box(trolley, 0, 26.5, 3.7, 12.1, .95, AMBER, 33)
    f.box(-41.5, 0, 41.6, 1.45, 11.7, 2.1, CREAM, 33)
    for x, y in ((13.4,70.45), (-41.5,43.9)):
        f.m.beacons.append((*f.p(x,0,y), .65))


def container(f, u, v, y, color, doors=0):
    f.box(u, v, y, 2.44, 12.19, 2.54, color, 33)
    if doors:
        # Exposed door leaves, locking rods and ISO data plate.
        end = v+doors*6.13
        for dx in (-.63,.63):
            f.m.face([f.p(u+dx+x,end,y+h) for x,h in
                      ((-.045,.09),(.045,.09),(.045,2.45),(-.045,2.45))], CREAM, lod=1)
        f.m.face([f.p(u+x,end,y+h) for x,h in
                  ((.78,1.68),(1.1,1.68),(1.1,2.14),(.78,2.14))], WHITE, lod=1)


def stacks(m, port, frame, rng):
    for index,obj in enumerate(port['cargoStacks']):
        g = G(obj)
        x,z,w,d,_ = basis(g)
        f = Frame(m, x, z, frame.a)
        m.plane(g, YARD+.06, '686963')
        for side in (-1,1):
            f.stripe(side*(w/2-.3), 0, YARD+.105, .28, d, AMBER)
            f.stripe(0, side*(d/2-.48), YARD+.105, w-.95, .35, AMBER)
        top = 0
        # Each surveyed block has seven 40-foot bays, in three pairs of rows.
        for j in range(7):
            company = rng.choice(BOXES)
            for i in range(6):
                count = rng.choice([0,1,2,2,3,3,3,4,4,5])
                top = max(top, count)
                for k in range(count):
                    u,v = (i-2.5)*2.72, (j-3)*13.1
                    color = company if rng.random()<.33 else rng.choice(BOXES)
                    container(f, u, v, YARD+.06+2.59*k, color,
                              -1 if j==0 else 1 if j==6 else 0)
        m.shell(g, YARD, YARD+2.59*(top-1), '785743')
        if index in (3,7,12,17,22):
            # Rubber-tyred cranes straddle the marked bays. Clear a five-high
            # stack even under the spreader, with wheels in the side aisles.
            crane = f.offset(0,(index%5-2)*13.1)
            for s in (-1,1):
                crane.box(0,s*2.9,22.6,23.9,1.51,2.06,'d69337',33)
                crane.box(10.68*s,0,YARD+1.52,1.45,12,1.54,'be792e',33)
                for dv in (-5,5):
                    crane.box(10.68*s,dv,YARD,1.62,3.31,1.53,DARK,33,2)
                    crane.beam((10.68*s,dv,YARD+2.97),(10.68*s,dv*.58,23),
                               1.21,'d69337',0,2.76)
            crane.box(3,0,24.66,8,7.2,1.92,CREAM,33,top=STEEL)
            crane.box(3,0,20.21,2.55,12.2,.86,AMBER,33)
            for dv in (-2,2):
                crane.beam((3,dv,20.85),(3,dv,24.72),.17,DARK)
            crane.box(-9.8,0,19.4,2.96,2.96,3.48,GLASS,59,2,WHITE)
    # Clear circulation spines between the stack blocks.
    for u, end in ((55.36,560), (140.8,528)):
        for v in range(11,end,11):
            frame.stripe(u,v,YARD+.08,.28,5.7,CREAM,2)
        for v in range(17,end,106):
            frame.m.lamp(*frame.xy(u-5.3,v), YARD)
    for i,(u,v) in enumerate(((59,77),(52,148),(59,331),(52,438),(144,59),
                              (137,189),(144,306),(137,452),(28,74),(20,218),
                              (11,381),(28,515))):
        trailer(frame.offset(u,v), APRON if u<48 else YARD, BOXES[i], WHITE)


def hull(f, ship, paint, passenger):
    # Keep the plan's tapered bow, flat sides and chamfered transom at deck
    # level. Each lower strake recedes more sharply at the bow and stern.
    q = contour(ship)
    uv = [f.uv(*p) for p in q]
    length = 2*max(v for u,v in uv)
    beam = 2*max(u for u,v in uv)
    deck = 10.6 if not passenger else 11.4
    def ring(t):
        return [f.xy(u*(1-.078*t if abs(u)<beam/2-.1 else 1),
                     v-t*(-9 if v<0 else 4)*(2*v/length)**8)
                for u,v in uv]
    a,b,c = ring(1),ring(.8),ring(.74)
    m = f.m
    m.band(a,b,-1.8,1.05,'8e382c')
    m.band(b,c,1.05,1.62,'312e2b')
    m.band(c,q,1.62,deck,paint)
    m.plane(ship, deck, '8a9795' if passenger else '75564c')
    m.shell(ship, -.3, deck, paint)
    m.band(q,q,deck,deck+.83, WHITE if passenger else 'aea08a')
    for s in (-1,1):
        f.box(s*(beam/2-.36), 9.8, deck, .69, length-39, .69, paint, lod=2)
        for v in (-length*.355, length*.42):
            f.drum(s*(beam/2-2),v,deck,.4,1.1,DARK)
        # Two pairs of mooring lines to the quay edge, forward and aft.
        v = s*(length/2-33)
        half_quay = 144 if passenger else 160
        f.box(beam/2-.43,v,deck,.98,5.2,1.13,DARK,33,2)
        for off in (-1,1):
            f.beam((beam/2, v+off*2, deck+.92),
                   (beam/2+2.73, s*(half_quay-16)+off*8, APRON+.55), .14, '978369')
    return length,beam,deck


def mast(f, v, y, h):
    f.drum(0, v, y, .42, h, WHITE, .15, 2)
    for offset,w in ((.48,6.5), (.8,4)):
        f.box(0,v,y+h*offset,w,.32,.29,WHITE,33,1)
    f.m.beacons.append((*f.p(0,v,y+h), .43))


def freighter(f, ship, index, rng):
    paint = ('253e51','2a5052')[index]
    length,w,y = hull(f,ship,paint,False)
    n = 11-index
    for j in range(12):
        v = -83.5+j*13.75
        f.box(0,v,y,w-3,13.1,.76,STEEL,33)
        height = rng.choice([2,3,3,4,4,5])
        for k in range(height):
            owner = rng.choice(BOXES)
            for i in range(n):
                if k==height-1 and rng.random()<.19:
                    continue
                container(f, (i-(n-1)/2)*2.63, v, y+.76+2.59*k,
                          owner if rng.random()<.43 else rng.choice(BOXES),
                          -1 if j==0 else 1 if j==11 else 0)
    f.m.shell(Polygon(rect(*f.xy(0,-8),w-4,164,f.a)),y,y+6.8,'77463a')
    # Aft accommodation block. Navigation bridge wings extend to the rail.
    f.box(0,95,y,w-7,18,16.5,WHITE,57,top=STEEL,shell=True)
    for h in (3.8,7.8,11.8,16.5):
        f.box(0,95,y+h,w-5.2,19,.27,CREAM,33,2)
    f.box(0,90,y+16.7,w-.95,9,2.6,GLASS,59,top=WHITE)
    f.box(0,90,y+19.3,w-.46,9.7,.49,WHITE,33)
    f.box(-4,106,y+5,7.8,9.7,17,paint,33,shell=True)
    f.box(-4,106,y+22,7.9,9.9,2.85,'be5730',33)
    for u in (-6,-3):
        f.drum(u,106,y+24.85,1.02,1.5,DARK)
    for s in (-1,1):
        f.box(s*(w/2-2),99,y+5.62,2.76,8.4,2.22,'df6c2e',33,2,CREAM)
        f.drum(s*3,-length/2+22,y,1.65,1.93,STEEL)
    mast(f, 90, y+19.78, 9.5)
    mast(f, -length/2+14, y, 11.5)


def liner(f, ship):
    length, w, deck = hull(f,ship,'273e52',True)
    m = f.m
    for side in (-1,1):
        for j in range(57):
            u, v = side*(w/2+.06), (j-28)*3.4+11
            for y in (6.1,8.95):
                m.face([f.p(u,v+a,y+b) for a,b in
                        ((-.51,0),(.51,0),(.51,.7),(-.51,.7))], '819a9f', lod=1)
    # Recessed promenade behind the lifeboats with a double-height atrium.
    f.box(0,9,deck,25.6,194,6,WHITE,57,top=CREAM,shell=True)
    for side in (-1,1):
        for v in (-67,-53,-27,-13,1,15,29,64,78,92):
            u = side*14.4
            q = polar(*f.xy(u,v),1.42,8,f.a,b=5.7)
            m.extrusion(q,14.32,15.88,'df6728',33,WHITE,2)
            f.box(u,v,15.87,1.88,6.7,.72,'f29443',33,2,CREAM)
            for dv in (-4.3,4.3):
                f.beam((side*12.6,v+dv,13.5),(u,v+dv,14.58),.26,STEEL)
    # Receding stern terraces, rounded bridge front and continuous balcony rails.
    for j in range(6):
        y = deck+6+3.14*j
        a,b = -90+1.1*j, 106-2.7*j
        def plan(r):
            return [f.xy(u,v) for u,v in ((0,a-1),(.73*r,a+1),(r,a+7),
                    (r,b-4),(.78*r,b),(-.78*r,b),(-r,b-4),(-r,a+7),(-.73*r,a+1))]
        m.extrusion(plan(14.32),y,y+.46,WHITE,0,'bca98c')
        m.extrusion(plan(12.86),y+.46,y+3.14,GLASS,59,'dedcd3')
        m.band(plan(14.32),plan(14.32),y+.46,y+1.34,'9baead',0,2)
        m.band(plan(14.38),plan(14.38),y+1.33,y+1.56,WHITE,0,2)
        for side in (-1,1):
            for v in range(round(a)+8,round(b)-4,4):
                m.face([f.p(u*side,v,h+y) for u,h in
                        ((12.8,.45),(14.31,.45),(14.31,3.14),(12.8,3.14))],WHITE,lod=1)
    m.shell(Polygon(plan(13.1)),deck+6,y+3.14,WHITE)
    sun = y+3.14
    m.extrusion(plan(14.48),sun,sun+.52,WHITE,0,'bd986a')
    sun += .52
    f.box(0,-74,sun,19,16,3,WHITE,57,shell=True)
    f.box(0,-81,sun+2.94,31.64,7.1,2.45,GLASS,59,top=WHITE)
    f.box(0,-81,sun+5.39,32.3,7.88,.56,WHITE,33)
    mast(f,-80,sun+5.95,9.6)
    mast(f,-length/2+16,deck,11)
    # Twin lidos and deck chairs between glazed windbreaks.
    for v in (-25,11):
        f.box(0,v,sun,11,22,.69,WHITE,top='4ba6b0')
        f.box(0,v,sun+.69,9.5,20,.12,'4198aa')
        for side in (-1,1):
            for k in range(-10,11,2):
                f.box(8*side,v+k,sun,2.26,1.08,.41,'dadacf',lod=1,top='608894')
    for side in (-1,1):
        f.box(side*12,3,sun,2.8,104,1.47,WHITE,33,2)
        f.box(side*12,3,sun+1.47,2.82,104,1.24,'81a5ab',0,2)
        f.drum(side*6,-52,sun,2.36,2.4,WHITE)
        for i in range(5):
            t = pi*i/5
            f.drum(side*6,-52,sun+5.3-3*cos(t),3*sin(t)+.04,
                   3*(cos(t)-cos(t+pi/5)),WHITE,3*sin(t+pi/5),2,12)
    f.box(0,59,sun,17.4,33,3.42,WHITE,57,top='abb5ac',shell=True)
    # Funnel raked aft, with two dark exhaust caps.
    def oval(t):
        return polar(*f.xy(0,59+t*4),6.3-1.2*t,16,f.a,b=10.7-1.85*t)
    for a,b,color in ((0,.55,'af4732'),(.55,.7,WHITE),(.7,1,DARK)):
        m.band(oval(a),oval(b),sun+3.42+12*a,sun+3.42+12*b,color,33)
    m.plane(Polygon(oval(1)),sun+15.42,DARK)
    for v in (59.8,66.2):
        f.drum(0,v,sun+15.4,2.65,1.05,'27292b',lod=2,n=12)


def customs(m, port, shore):
    g = G(port['hall'])
    x,z,w,d,_ = basis(g)
    f = Frame(m,x,z,shore.a)
    eave = YARD+13.6
    m.prism(g,YARD-.1,YARD+1.12,'928578',48)
    m.prism(g,YARD+1.12,eave,'567987',59,cap=False)
    m.shell(g,YARD,eave+2.8,'99a7a4')
    for side in (-1,1):
        u = side*w/2
        for h in (5.3,12.85):
            f.box(u,0,YARD+h,1.18,d,.77,WHITE,33)
        for v in range(-96,97,8):
            f.box(u,v,YARD,.85,.51,13.6,CREAM,33,2)
        for v in (-66,0,66):
            f.box(u,v,YARD,2.46,13,4.69,GLASS,59,top=WHITE)
    # Barrel-vaulted customs hall, central skylight and exposed transverse ribs.
    def arch(i,v):
        t = (i-7)/7
        return (t*w/2,v,eave+6.8*(1-t*t))
    for i in range(14):
        a,b,c,d1 = arch(i,-d/2),arch(i,d/2),arch(i+1,d/2),arch(i+1,-d/2)
        m.face([f.p(*pt) for pt in (a,b,c,d1)],
               '6e969e' if 5<=i<9 else 'b9beba',33)
        for side in (-1,1):
            v = side*d/2
            m.face([f.p(*arch(i,v)),f.p(*arch(i+1,v)),f.p(0,v,eave)],GLASS,59)
        for v in range(-96,97,16):
            f.beam(arch(i,v),arch(i+1,v),.56,WHITE,2,.65)
    f.box(w/2+4,0,YARD+5.38,8.9,d*.89,.49,'f3e9d2',33,top='779da4')
    for v in range(-88,89,16):
        f.drum(w/2+7,v,YARD,.29,5.4,STEEL)
    # Passenger bridges span the port road, between pairs of lifeboats.
    for v in (104,193):
        shore.box(18.7,v,10.72,47.8,5.3,.68,STEEL,33)
        shore.box(18.7,v,11.4,47.8,4.84,3.1,'688f97',59,shell=True)
        shore.box(18.7,v,14.5,47.8,5.45,.47,WHITE,33)
        for u in (6,31):
            shore.box(u,v,APRON,1.1,4.2,4.65,STEEL,33)
        for u in range(-4,42,4):
            for s in (-1,1):
                shore.beam((u,v+2.5*s,11.3),(u+4,v+2.5*s,14.5),.24,WHITE)
    # Eight coach bays on the city grid, connected to the entrance forecourt.
    street = Frame(m,0,0)
    for i in range(8):
        u = 817.52+i*11.84
        street.stripe(u,-2946.4,YARD+.055,9.44,27.2,'a29e90',2)
        for s in (-1,1):
            street.stripe(u+s*3.42,-2946.4,YARD+.102,.24,24.5,CREAM)
        if i%3==1:
            continue
        f = street.offset(u,-2945)
        f.box(0,0,YARD+.52,2.57,14.3,2.8,'2b6d77' if i%2 else WHITE,33,2)
        f.box(0,0,YARD+1.8,2.63,14.38,1.34,DARK,0,2)
        f.box(0,0,YARD+3.32,2.57,14.3,.34,WHITE,33,2)
        f.box(0,3,YARD+3.66,1.63,3.6,.29,'a3aca7',33,1)
        for v in (-4.5,3.3,4.65):
            f.box(0,v,YARD+.056,2.62,.92,.94,DARK,lod=1)
    for x in (832,888):
        for i in range(8):
            z = -2924.8+i*9.44
            street.stripe(x,z,YARD+.042,5.3,5.3,'7b8262')
            m.tree(x,z,8.7)
        m.lamp(x,-2847,YARD)


def trailer(f, y, color, cab):
    f.box(0,0,y+.77,2.32,15.86,.49,DARK,33,2)
    for v in (-6.0,-3.1,5.3,6.7):
        f.box(0,v,y,2.53,1,1.02,'2f3230',lod=1)
    f.box(0,-6.49,y+1.26,2.49,3.06,2.38,cab,33,2)
    f.box(0,-6.83,y+2.14,2.55,2.45,.91,GLASS,0,2)
    f.box(0,-7.96,y+.83,2.51,.4,.59,STEEL,33,1)
    container(f,0,1.69,y+1.26,color,1)


def gate(m, g, rng):
    # Exported gate polygon is the eight-lane staging area. Adjacent control
    # buildings use the offsets of gatehouse and inspection in the v5 drawing.
    x,z = g.centroid.coords[0]
    f = Frame(m,x,z)
    m.plane(g,YARD+.068,'73787a')
    y = YARD+.068
    for i in range(9):
        u = (i-4)*8.32
        f.stripe(u,0,y+.055,.24,101,CREAM,2)
        f.box(u,38,y,1.28,15,.29,'bdb9ae',lod=2)
        f.box(u,36,y+.26,1,1,6.9,STEEL,33)
        if i<8:
            f.box(u+.46,41,y+.29,1.91,4.3,3.2,'769397',59,2,WHITE)
            f.box(u+1.8,40,y+.3,.33,.38,1.4,'cf523b',33,1)
            f.box(u+4.25,40,y+1.54,5.21,.25,.23,CREAM,33,1)
            for j in range(2+i%3):
                trailer(f.offset(u+4.16,-39.5+j*19.8),y,rng.choice(BOXES),rng.choice((WHITE,'bd4828',AMBER)))
    f.box(0,38,y+7.12,69.4,19.7,1.11,'3b6469',33,top='759296',shell=True)
    for i in range(8):
        u = (i-3.5)*8.32
        f.box(u,28,y+6.55,3,.65,1.4,DARK,33,2)
        f.box(u,27.66,y+6.87,1.4,.13,.68,'86d6a5' if i%3 else 'cb673f',47,2)
    for u,v,w,d in ((-73.6,4.8,50.4,80),(76.4,-6.4,54.4,48)):
        side = f.offset(u,v)
        side.box(0,0,YARD,w,d,8.72,'8b877d',58,top=STEEL,shell=True)
        for i in range(6):
            side.box((i-2.5)*8.16,0,YARD+8.72,2.76,d-4,.51,'9bafb1',33,2)
        for i in range(5):
            a = (i-2)*8.16
            for s in (-1,1):
                side.box(a,s*d/2,YARD,5.4,.64,5.56,'34484d',33,2)
                side.box(a,s*(d/2+.63),YARD+5.56,6.25,1.83,.36,AMBER,33,1)
        if u<0:
            side.box(11,0,YARD+8.72,15.7,52,6.6,'bdb7a6',57,top='837c73',shell=True)
            side.box(11,0,YARD+15.32,16.7,53,.55,CREAM,33)
        for dv in (-.42*d,.42*d):
            m.lamp(*side.xy(-.5*w-1.2,dv),YARD)


def freight_sheds(m, port):
    for j, obj in enumerate(port['warehouses']):
        g = G(obj)
        x,z,w,d,a = basis(g)
        f = Frame(m,x,z,a)
        wall = ('8e4834','a56446','88503d')[j]
        eave = YARD+10.25
        m.prism(g,YARD-.06,YARD+1.28,'857c6c',48)
        m.prism(g,YARD+1.28,eave,wall,58,cap=False)
        roof(m,g,eave,4.9,wall,('545859','655956','4b575d')[j])
        m.shell(g,YARD,eave+2.3,wall)
        # Ridge ventilators, saw-cut masonry piers and covered loading docks.
        for v in (-48,0,48):
            f.box(0,v,eave+4,3.6,38,2,'789398',59,2)
            f.box(0,v,eave+6,4.25,39,.38,STEEL,33,2)
        for s in (-1,1):
            u = s*w/2
            f.box(u+s*1.37,0,YARD,3.02,d-1,1.28,'999488',48,top='aca691')
            f.box(u+s*1.81,0,YARD+6.54,4.03,d-1,.38,'474e4e',33,top='748080')
            f.box(u,0,eave-.42,.86,d+.31,.57,CREAM,33,2)
            for i in range(12):
                v = (i-5.5)*12
                f.box(u,v,YARD+1.28,1.02,5.82,4.74,'344239',33,2)
                f.box(u+s*.55,v,YARD+1.28,.18,5.27,4.43,
                      '5c6b68' if i%5 else '253236',33,2)
                f.box(u,v+5.7,YARD+.28,.95,1.18,9.84,wall,0,2)
                f.box(u,v,YARD+6.03,1.16,6.27,.41,'d5bb96',lod=1)
                f.beam((u+s*.26,v+5.7,YARD+3.54),(u+s*3.48,v+5.7,YARD+6.55),
                       .21,DARK)
            for u in (-9,9):
                f.box(u,s*d/2,YARD,1.08,.85,11.45,wall,lod=2)


def intermodal(m, yard):
    # The transport module owns the rails. Use the start and bearing of each
    # actual siding, including the 5.76 m separation between adjacent tracks.
    track_frames = []
    for obj in yard[:6]:
        line = G(obj)
        x,z = line.coords[0]
        a,b = line.coords[-1]
        track_frames.append(Frame(m,x,z,atan2(a-x,z-b)))
    for idx,first,last in ((0,-672,-192),(2,-480,-32),(5,-624,-272)):
        f = track_frames[idx]
        tint = ('ac4a35','425e65','a67646')[idx//2]
        count = int((last-first)/20.96)
        for k in range(count):
            v = first+10.48+20.96*k
            f.box(0,v,7.36,2.88,19.74,.68,DARK,33,2)
            for dv in (-6.7,6.7):
                f.box(0,v+dv,6.53,2.31,2.93,.85,'393832',33,1)
            if idx==0:
                container(f,0,v-3.27,8.04,tint if k%3 else '6d8792')
                f.box(0,v+6.03,8.04,2.44,6.06,2.54,BOXES[k%len(BOXES)],33)
            elif idx==2:
                f.box(0,v,8.04,2.88,18.83,2.72,tint,33,top='756c5c')
                f.box(0,v,10.76,2.51,18.54,.09,'4e4840',lod=1)
            else:
                f.box(0,v,8.04,2.91,18.95,2.97,tint,33,top='abaaa1')
                f.box(0,v,8.06,3.05,4.25,2.55,'89593d',33,1)
        m.shell(Polygon(rect(*f.xy(0,first+count*10.48),3,count*20.96,f.a)),
                6.53,10.87,tint)
    for i,v in enumerate((-624,-496,-352,-160)):
        f = track_frames[0].offset(0,v)
        for u in (-24.6,34.4):
            f.box(u,0,YARD,2.71,17.9,1.99,'934334',33)
            for s in (-1,1):
                f.beam((u,7.6*s,YARD+1.99),(u,2.48*s,21.7),1.42,'bd5337',0,2.4)
        for s in (-1,1):
            f.box(5,2.48*s,21.1,63.4,1.46,2.28,CREAM,33)
        f.box(9,0,23.38,20,6.48,1.56,'a8563d',33)
        u = (-11,0,11.52,28.8)[i]
        f.box(u,0,19.23,4.56,5,1.86,GLASS,59,2)
        for dv in (-1.7,1.7):
            f.beam((u,dv,14.4),(u,dv,19.4),.18,DARK)
        f.box(u,0,13.89,2.52,11.94,.69,AMBER,33)


def build(m,p,cargo_only=False):
    port = p['port']
    rng = Random(7105)
    # The 16 m lattice can be submerged near the lip. Solid vertical quay
    # walls stop at the mapped apron; no horizontal deck extends out to sea.
    for obj,color in ((port,'87867d'),(port['railYard'],'82796c'),(port['cruise'],'b1ac9e')):
        m.prism(G(obj),-2.5,YARD,'79766b',48,roof=color)
    for obj, berth, cargo in zip(port['aprons'],(p['berths'][0],p['berths'][2]),(True,False)):
        if cargo_only and not cargo:continue
        m.plane(G(obj),APRON,'a6a497')
        quay(berth_frame(m,G(berth)),basis(G(obj))[3],cargo)
    for i,obj in enumerate(p['berths']):
        if cargo_only and i>=2:break
        line = G(obj)
        f = berth_frame(m,line)
        g = G(obj['ship'])
        x,z,_,_,_ = basis(g)
        ship = Frame(m,x,z,f.a)
        if i<2:
            if i==0:
                stacks(m,port,f,rng)
            freighter(ship,g,i,rng)
            for j,off in enumerate((-67.2,0,67.2)):
                crane = f.offset(0,line.length/2+off)
                quay_crane(crane,(-22.8,-8.3,-16.7,13.5)[i+j],
                           ('bf4d32','ad462d')[i])
                if i+j==3:
                    container(crane,13.5,0,23.96,'9c5037',1)
        else:
            liner(ship,g)
            customs(m,port,f)
    if cargo_only:return
    gate(m,G(port['gate']),rng)
    freight_sheds(m,port)
    intermodal(m,p['railway']['yard'])
