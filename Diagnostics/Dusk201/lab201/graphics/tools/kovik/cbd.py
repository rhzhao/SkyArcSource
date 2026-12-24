"""Lora's nine occupied plots. Add fittings to the shells in architecture.business."""
from math import atan2, cos, hypot, pi, sin
from shapely.affinity import scale
from shapely.geometry import LineString, Polygon
from mesh import G, at, contour, pairs, polar, rect

STONE, STEEL, TEAK = 'e7dfd0', '36474e', 'a9724d'
LIGHT, GLASS = 'ffdba1', '294b57'
# Accent, number of entry bays and displacement of the lobby in units of frontage.
FRONTS = {
    'N1': ('dfd9c7', 7, 0), 'N2': ('c89062', 5, -.14),
    'N3': ('b6c5c4', 6, 0), 'N4': ('e7e6da', 9, .07),
    'N5': ('548078', 5, .16), 'N6': ('ad7953', 7, -.09),
    'S1': ('92b3b0', 8, .11), 'S2': ('ccdad7', 6, -.08),
    'S3': ('dab579', 10, 0),
}


class Edge:
    """Positive depth points into a counterclockwise footprint."""
    def __init__(self, m, a, b):
        self.m = m
        dx, dz = b[0]-a[0], b[1]-a[1]
        self.length = hypot(dx, dz)
        self.angle = atan2(dz, dx)
        self.point = at((a[0]+b[0])/2, (a[1]+b[1])/2, self.angle)

    def box(self, u, v, y, width, depth, h, color, mat=33, lod=2):
        x, _, z = self.point(u, v, y)
        self.m.box(x, z, y, width, depth, h, color, mat, self.angle, lod)

    def beam(self, a, b, w, h, color, lod=2):
        self.m.beam(self.point(*a), self.point(*b), w, h, color, 33, lod)


def street(m, g, north):
    # A single straight edge faces the central avenue on each side of it.
    edges = [Edge(m, a, b) for a, b in pairs(contour(g)) if abs(a[0]-b[0]) > 40]
    return max(edges, key=lambda e: e.point(0, 0, 0)[2] * (1 if north else -1))


def lobby(m, podium, key, y):
    f = street(m, podium, key.startswith('N'))
    trim, count, offset = FRONTS[key]
    center, width = f.length*offset, 4.2*count
    # Two-storey glazed vestibule, thick limestone reveals and timber soffit.
    # The closest lot line is 3.36 m from the wall.
    f.box(center, -.55, y-.28, width, 1.14, 9.45, GLASS, 59)
    f.box(center, -1.65, y+4.12, width+3, 2.58, .46, trim)
    f.box(center, -1.84, y+3.96, width+2.2, 2.02, .16, TEAK, 0, 1)
    f.box(center, -2.88, y+4.07, width+2.7, .13, .15, LIGHT, 47, 1)
    f.box(center, -.89, y+9.15, width+1.45, 1.84, .65, trim)
    f.box(center, -1.26, y+4.98, width, .38, .23, STEEL)
    for i in range(count+1):
        u = center + i*4.2-width/2
        if i in (0, count):
            f.box(u, -.96, y-.32, 1.33, 1.96, 9.51, STONE, 46)
        else:
            f.box(u, -1.22, y-.25, .23, .35, 9.42, trim)
            if i % 2:
                f.box(u, -2.47, y-.28, .4, .4, 4.27, STEEL, 33, 1)
    for u in (center-3.3, center+3.3):
        f.box(u, -1.25, y-.25, 3.1, .24, 3.44, STEEL, 0, 1)
        for s in (-1, 1):
            f.box(u+s*.74, -1.4, y-.1, 1.29, .15, 2.98, '537681', 33, 1)
    # Facade bays either side of the lobby continue to the upper promenade.
    bays = round(f.length/6.4)
    for i in range(bays):
        u = f.length*((i+.5)/bays-.5)
        if abs(u-center) > width/2+1.8:
            f.box(u, -.38, y-.28, .72, .88, 19.97, trim)
        else:
            f.box(u, -.32, y+9.8, .45, .74, 9.89, trim)


def terrace(m, podium, tower, key, cap):
    trim = FRONTS[key][0]
    # Preserve a continuous path between the planted parapet and the tower.
    edge = podium.simplify(.16).buffer(-.55, join_style=2)
    deck = edge.buffer(-.42, join_style=2).difference(tower.buffer(2.7, join_style=2))
    m.prism(edge.difference(edge.buffer(-.31, join_style=2)), cap, cap+1.18,
            STEEL, 33, trim, lod=2)
    m.plane(deck, cap+.09, 'baac96', 46, 2)
    strip = deck.buffer(-.78, join_style=2)
    m.prism(strip.difference(strip.buffer(-1.6, join_style=2)), cap+.09, cap+.82,
            '978c78', 46, '687952', lod=2)

    # Use the deeper setback. The lake corner has a narrow triangular east deck.
    north = key in ('N1', 'N3', 'N5')
    if key == 'S1':
        f = max((Edge(m,a,b) for a,b in pairs(contour(podium))), key=lambda e: sin(e.angle))
    else:
        f = street(m, podium, north)
    small = key.startswith('S')
    depth = 6 if key == 'S1' else 10 if small else 17
    center = 10 if key == 'S1' else 13 if small else 21
    twin = key in ('N3', 'S2')
    width = f.length*(.26 if twin else .46)
    for u in (-.19*f.length,.19*f.length) if twin else (0,):
        f.box(u, center, cap+.1, width+3, depth+2, .34, 'a48365', 0)
        # Sheltered garden seats and a pergola with a glazed windbreak.
        f.box(u, center+depth*.44, cap+.44, width-.6, .39, 3.32, '658889', 59)
        for s in (-1, 1):
            f.box(u, center+s*depth*.45, cap+3.76, width+.7, .36, .43, trim)
            for t in (-1, 0, 1):
                f.box(u+t*(width*.5-.33), center+s*depth*.45, cap+.44, .4, .4, 3.32, STEEL)
            f.box(u+s*width*.33, center, cap+.44, 1.42, depth*.56, .64, TEAK, 0, 1)
        n = round(width/2.15)
        for i in range(n+1):
            f.box(u+width*(i/n-.5), center, cap+4.18, .53, depth+.64, .43,
                  TEAK if i%4 else trim, 33, 1)
        for s in (-1, 1):
            f.box(u+s*(width*.5+3.4), center, cap+.09, 2.5, depth+2, .81, STONE, 46)
            f.box(u+s*(width*.5+3.4), center, cap+.9, 2.06, depth+1.5, .57, '526d4b', 0)


def lake_decks(m, tower, key, cap, top):
    # Follow the shore from the east corner. Simplify only the outer rails,
    # keeping the inner edge recessed slightly into the curtain wall.
    ring = contour(tower)
    east = max(range(len(ring)), key=lambda i: ring[i][1]-ring[i-1][1])
    arc = [ring[east]]
    for b in ring[east+1:]+ring[:east]:
        if b[0] >= arc[-1][0] or abs(b[1]-arc[-1][1]) > 20:
            break
        arc.append(b)
    line = LineString(arc).simplify(.16)
    def ribbon(inner, outer):
        a = list(line.offset_curve(-inner, join_style=2).coords)
        b = list(line.offset_curve(-outer, join_style=2).coords)
        return Polygon(a + b[::-1])
    trim = FRONTS[key][0]
    levels = {'S1': (2, 4, 6), 'S2': (4, 9, 14, 19, 22), 'S3': (4, 8, 12)}
    for i, level in enumerate(levels[key]):
        y = cap+level*4.06
        reach = 2.52+(.83 if i%2 == 0 else 0)
        m.prism(ribbon(-.28, reach), y-.32, y+.23, trim, 33, 'b59877', lod=2)
        m.prism(ribbon(reach-.25, reach-.08), y+.23, y+1.31, '446873', 33, STONE, lod=1)
    if key == 'S1':
        # A light, curved colonnade encloses the open lake-facing roof garden.
        m.prism(ribbon(-.87, 2.53), top+4.68, top+5.36, STONE, 33, 'bfa282', lod=2)
        posts = line.offset_curve(.78)
        for i in range(19):
            x, z = posts.interpolate(1.6+(posts.length-3.2)*i/18).coords[0]
            m.cyl(x, z, top, .2, 4.68, trim, 33, 2, 8)


def facade(m, tower, key, cap, top):
    f = street(m, tower, key.startswith('N'))
    w = f.length
    trim = FRONTS[key][0]

    def frame(center, width, bottom, end, color, span=1.35):
        for s in (-1, 1):
            f.box(center+s*width/2, -.84, bottom, span, 1.82, end-bottom, color)
        for y in (bottom, end-span):
            f.box(center, -.87, y, width-span, 1.78, span, color)

    if key == 'N1':
        # Offset stone portals over the west entrance.
        frame(-.22*w, .43*w, cap, top+2.65, trim, 2.36)
        frame(.26*w, .42*w, cap+4.06*5, top-4.06*3, 'bda889', 1.76)
    elif key in ('N2', 'N5'):
        # Counterposed copper and verdigris winter gardens on the two towers.
        sign = 1 if key == 'N2' else -1
        for i in range(5):
            y = cap+i*5*4.06
            u = sign*(.27-i*.114)*w
            f.box(u, -1.03, y, w*.31, 2.12, 18.92, '32545e', 59)
            for side in (-1, 1):
                f.box(u+side*w*.155, -1.21, y, .91, 2.55, 19.5, trim)
            for h in (0, 18.71):
                f.box(u, -1.29, y+h, w*.31, 2.72, .84, trim)
            for k in range(4):
                f.box(u+sign*(w*.14-k*1.46), -2.3, y+.84, .32, .64, 17.87, trim, 33, 1)
    elif key == 'N3':
        for s in (-1, 1):
            for i in range(3):
                y = cap+i*8*4.06
                frame(.232*w*s, .418*w, y, min(y+29.4, top), STONE if i%2 else trim)
    elif key in ('N4', 'S3'):
        # Inclined perimeter braces meet on double-height transfer beams.
        rows = 6 if key == 'N4' else 3
        for i in range(rows):
            y0 = cap+(top-cap)*i/rows
            y1 = cap+(top-cap)*(i+1)/rows
            for j in range(4):
                x0, x1 = .23*w*(j-2), .23*w*(j-1)
                if (i+j)%2:
                    x0, x1 = x1, x0
                f.beam((x0,-1.18,y0+.59), (x1,-1.18,y1-.59), 1.46, 1.65, trim)
            f.box(0, -.98, y0, .94*w, 2.2, 1.18, trim)
        f.box(0, -.98, top-1.18, .94*w, 2.2, 1.18, trim)
    elif key == 'N6':
        # Deep sunbreaks turn the gateway corner and rise in three steps.
        for i in range(3):
            u = w*(.296-.296*i)
            frame(u, w*.25, cap+4.06*i*3, top-4.06*(2-i)*3, trim, 1.72)
    else:
        for i in range(4):
            u = (.225*i-.3375)*w
            frame(u, w*.187, cap+4.06*(i%2), top-4.06*((i+1)%2), trim, 1.16)
    if key.startswith('S'):
        lake_decks(m, tower, key, cap, top)

    # Deep returns on the flank of each block face the narrow cross streets.
    for a, b in pairs(contour(tower)):
        if abs(a[1]-b[1]) < 60:
            continue
        side = Edge(m, a, b)
        sign = 1 if (b[1] > a[1]) == key.startswith('N') else -1
        length = side.length
        n = 4 if key in ('N2', 'N4', 'S2') else 2
        for i in range(n):
            v = sign*(length/2-2.7-i*2.65)
            side.box(v, -.79, cap, 1.13, 1.74, top-cap-4.06*i, trim)
        for k in range(3):
            y = cap+round((top-cap)*(k+.5)/(3*4.06))*4.06
            side.box(-sign*length*.27, -.91, y, .27*length, 1.98, .86, trim)
            side.box(-sign*length*.27, -1.49, y+.86, .27*length, .19, 1.01, STEEL, 33, 1)


def skylight(m, x, z, base, width, depth, heights, trim, yaw=0):
    """Ribbed roof over the lift core. The sampled transverse section gives
    both the arched lights of the twin courts and the convention hall folds."""
    q = at(x, z, yaw)
    half = depth/2
    section = [(width*(i/(len(heights)-1)-.5), base+h) for i,h in enumerate(heights)]
    for i, ((u, a), (v, b)) in enumerate(zip(section, section[1:])):
        m.face([q(u,-half,a),q(u,half,a),q(v,half,b),q(v,-half,b)],
               '486977' if a < b else '798e92', 33, 3)
        for side in (-half, half):
            wall = [q(u,side,base),q(u,side,a),q(v,side,b),q(v,side,base)]
            m.face(wall if side < 0 else wall[::-1], GLASS, 33, 3)
        n = round(depth/5)
        for k in range(n+1):
            w = depth*(k/n-.5)
            m.beam(q(u,w,a+.07), q(v,w,b+.07), .31, .29, trim, 33, 2)
    for u, h in section:
        m.beam(q(u,-half,h+.06), q(u,half,h+.06), .31, .33, trim, 33, 2)
    for u,h in (section[0],section[-1]):
        side = [q(u,half,base),q(u,half,h),q(u,-half,h),q(u,-half,base)]
        m.face(side if u < 0 else side[::-1], trim, 33, 3)


def lantern(m, key, x, z, top, core, trim):
    # A chamfered atrium and an oval on the lake side. Leave the central
    # antenna exposed and start each upright on the surface below it.
    if key == 'N4':
        outline = [(21,-41), (26,-36), (26,36), (21,41),
                   (-21,41), (-26,36), (-26,-36), (-21,-41)]
        loop = [(x+u, z+v) for u,v in outline]
    else:
        z -= 7
        loop = polar(x, z, 24.5, 36, b=39)
    def inset(t):
        return [(x+(a-x)*t, z+(b-z)*t) for a,b in loop]
    for a,b in pairs(loop):
        n = max(1,round(hypot(b[0]-a[0],b[1]-a[1])/5.5))
        for i in range(n):
            tx = x+.94*(a[0]+(b[0]-a[0])*i/n-x)
            tz = z+.94*(a[1]+(b[1]-a[1])*i/n-z)
            bottom = top+6 if core.contains(Polygon(rect(tx,tz,1,1))) else top
            m.box(tx,tz,bottom,.74,.74,top+11.4-bottom,trim,33,0,3)
    for h, size, material in ((6.6, .65, STEEL), (8.7, .39, trim), (10.4, 1.26, trim)):
        outer = inset(1.0 if h < 10 else 1.035)
        inner = inset(.84 if h < 10 else .77)
        m.band(outer, outer, top+h, top+h+size, material, 33, 3)
        m.band(inner, inner, top+h+size, top+h, STEEL, 33, 3)
        m.band(outer, inner, top+h+size, top+h+size, material, 33, 3)
        m.band(inner, outer, top+h, top+h, STEEL, 33, 3)
    m.band(inset(1.02), inset(1.02), top+10.2, top+10.4, LIGHT, 47, 2)


def crown(m, tower, key, top, core_y):
    trim = FRONTS[key][0]
    core = scale(tower, .46, .54)
    if key == 'S1':
        core = core.intersection(tower.buffer(-1.2))
    x, z = core.centroid.coords[0]
    if key in ('N4','S2'):
        lantern(m, key, x, z, top, core, trim)
    elif key == 'N1':
        # Open limestone gates and a deep overhanging louvred canopy.
        for s in (-1,1):
            for j in range(4):
                m.box(x+s*19, z+22*j-33, top, 1.45, 1.45, 9.2, trim, 33, 0, 3)
            m.box(x+s*19,z,top+9.2,2.5,76,1.36,trim,33,0,3)
            m.box(x,z+s*33,top+9.2,35.5,2.5,1.36,trim,33,0,3)
        for i in range(19):
            m.box(x, z+(i-9)*3.88, top+10.56, 45, 1.15, .75, 'ba9876', 33, 0, 2)
    elif key == 'N2':
        # Wind split down the ridge, wide enough to clear the beacon mast.
        skylight(m, x-6.3, z, core_y, 9.8, 48, [7.8,6.7,5.1,3.0], trim)
        skylight(m, x+6.3, z, core_y, 9.8, 48, [2.9,2.35,1.2], trim)
    elif key == 'N3':
        for side in (-1, 1):
            arch = [.64+4.15*sin(pi*i/8) for i in range(9)]
            skylight(m, x+side*6.2, z, core_y, 11.6, 51, arch, trim)
    elif key == 'N5':
        skylight(m, x, z, core_y, 28, 52, [6.62,3.8,1.45,3.8,6.62], trim)
    elif key == 'N6':
        # Successive copper portals climb toward the eastern edge of the CBD.
        for i in range(7):
            tz, h = z+11*(i-3), 6.4+i*.99
            for s in (-1,1):
                m.box(x+s*18,tz,top,1.65,1.84,h,trim,33,0,3)
                if i < 6:
                    m.beam((x+s*18,top+h,tz),(x+s*18,top+h+.99,tz+11),1.12,.83,STEEL,33,3)
            m.box(x,tz,top+h,41,1.84,1.44,trim,33,0,3)
            if i < 6:
                for u in range(-15,16,5):
                    m.beam((x+u,top+h+.84,tz),(x+u,top+h+1.83,tz+11),1.36,.47,'abbaa9',33,2)
    elif key == 'S1':
        # The clipped plant room has only a short straight north wall.
        for i in range(7):
            m.box(x-13+i*4.42,core.bounds[1]+4.2,core_y,3.8,6.4,.43,STEEL,33,0,2)
    elif key == 'S3':
        skylight(m, x, z, core_y, 58, 21, [.85,5.9,.85,5.9,.85,5.9,.85,5.9,.85], trim, pi/2)

    # Narrow beds and a bank of dark solar collectors on clear roof areas.
    # Test whole rectangles against the cut corners of the lake plots.
    if key != 'S1':
        clear = tower.buffer(-2.3).difference(core.buffer(1.5))
        left, _, right, _ = tower.bounds
        for side in (-1,1):
            tx = left+4.6 if side < 0 else right-4.6
            for i in range(-3,4):
                tz = z+i*12.8
                if not clear.covers(Polygon(rect(tx,tz,4.2,11.64))):
                    continue
                if side > 0:
                    m.box(tx,tz,top,4,11.5,.69,STEEL,33,0,2,'74875d')
                else:
                    m.box(tx,tz,top,3.96,11.4,.3,'596267',33,0,2)
                    for k in (-1,0,1):
                        m.box(tx,tz+k*3.7,top+.3,3.78,3.53,.24,'253f50',33,0,1)


def build(m, p):
    for j, lot in enumerate(p['lots']):
        key = lot['id']
        if key == 'S4':
            continue
        podium, tower = G(lot['podium']), G(lot['upper'])
        y = m.base(podium)
        cap = y+20.4
        top = cap+4.06*(lot['storeys']-5)
        lobby(m, podium, key, y)
        terrace(m, podium, tower, key, cap)
        facade(m, tower, key, cap, top)
        crown(m, tower, key, top, top+3+j%4)
