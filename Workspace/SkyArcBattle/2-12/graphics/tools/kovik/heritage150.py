"""North bank merchant rows, Notes146 03–07 and Notes147 10/12.
R07/09/11–13/15–17/23/25. Pedestrian district, no hotel, parking or hillside
terraces (R14/18/24). 127 facades.json, city_fronts.street and Old exchange
suggest recessed lights, service piers and articulated roof crowns. 147 nora
supplies the square's carved profiles and fitted dormer cheeks.
https://whc.unesco.org/en/urban-heritage-atlas/Amsterdam/
Narrow merchant fronts, stepped, bell and neck parapets. Dates and conversions
are design assumptions. Common masonry line, slate or clay by block. Corner
shops turn their displays onto the lane, deliveries use the yard. No interiors.
"""
from shapely.ops import nearest_points
from mesh import *
import revision148 as r

p = r.prev


def _plots(m, revision):
    from shapely.affinity import translate
    a, P, square, channels = p.a, p.P, p.square, p.channels
    area, nora, architecture = p.area, p.nora, p.architecture
    plans = []

    town = G(P["oldTown"]).intersection(a.north).difference(a.fair)
    castle = G(a.history["castle"])
    wall = G(a.history["wall"]["reserve"])
    streets = [G(o).intersection(town) for o in P["roads"] if o["name"] != "西渡大桥"]
    # 04: three crooked lanes connecting the two sides of the merchant block.
    block = Polygon([(1248, -3056), (1402, -3065), (1392, -2880), (1370, -2840), (1295, -2840)])
    lanes = [
        LineString(p)
        for p in [
            [(1260, -3000), (1307, -2988), (1344, -3004), (1399, -2990)],
            [(1274, -2935), (1314, -2945), (1360, -2918), (1394, -2904)],
            [
                (1250, -3047),
                (1297, -3043),
                (1322, -3027),
                (1307, -2988),
                (1314, -2945),
                (1344, -2905),
                (1357, -2878),
                (1388, -2872),
            ],
        ]
    ]
    network = sh.union_all(streets)

    def snap(p):
        on_street = nearest_points(Point(p), network)[1]
        assert on_street.distance(Point(p)) < 2
        return on_street.coords[0]

    lanes = [LineString([snap(l.coords[0]), *l.coords[1:-1], snap(l.coords[-1])]) for l in lanes]
    streets.extend(lanes)
    streets = [g for s in streets for g in parts(s.difference(square.union(channels))) if g.length > 2]
    streets = revision.streets(streets)
    width = 3.2
    # 03: alternate paving courses; gable ends on all four edges face the square.
    m.prism(square, 21.7, 22.29, "9d8d7c", 48)
    for i in range(20):
        for j in range(16):
            m.box(
                1568 + i * 4,
                -2823 + j * 4,
                22.285,
                3.92,
                3.92,
                0.04,
                ("887767" if i in (1,18) or j in (1,14) else
                 ("b5a08b", "ad9781", "b4a08a")[(i*3+j*i+j)%3]),
                lod=1,
            )
    p.sculpture(m, 1606, -2793, 22.33, 1)

    market(m)
    perimeter = [LineString([u, v]) for u, v in pairs(contour(square))]
    route = sh.union_all(streets)
    reserved = sh.union_all(
        [
            castle.buffer(4),
            wall,
            channels,
            G(P["river"]).buffer(6),
            a.lake.buffer(15),
            square,
            route.buffer(width / 2 + 0.45),
        ]
    )
    low, high = area(5), area(7)
    # Keep the original 146 parcels and party walls, including irregular corner lots.
    # Only the square, block 04 and changes to the water network supersede them.
    divide = nora.lots(P)
    replace = sh.union_all([block, square.buffer(16, join_style=2), reserved])
    replace = replace.union(revision.civic)
    sh.prepare(replace)
    original = [(i, j, g) for i, hull in a.houses for j, g in enumerate(divide(hull))]
    saved = [(i, j, g) for i, j, g in original if not replace.intersects(g)]
    tree = sh.STRtree([g for i, j, g in saved])
    protected = replace
    built = []
    fronts = []
    counts = [0, 0]

    def house(g, key, original=None, style=None):
        control = random.Random(key)
        centre = (original if original is not None else g).centroid
        style = style or random.Random(key)
        wall = style.choice(architecture.BRICK)
        levels = style.choice([3, 3, 4, 4, 4, 5])
        if low.contains(centre):
            levels = control.randint(1, 4)
            counts[0] += 1
        if high.contains(centre):
            levels += control.randint(2, 4)
            counts[1] += 1
        plans.append((key, wall, levels, revision.double(g)))
        built.append(g)

    # Replay the 146 per-block style sequence even when a neighbour is replaced.
    styles = {}
    for i, j, g in original:
        if j == 0:
            r = random.Random(23187 + i)
        styles[i, j] = r.getstate()
        r.choice(architecture.BRICK)
        r.choice([3, 3, 4, 4, 4, 5])
        r.choice(architecture.TILE + architecture.SLATE)
        r.random()
        w, d = basis(g)[2:4]
        if g.area > 0.89 * w * d:
            for _ in range(2):
                r.randrange(3)
                if r.random() < 0.46:
                    r.randrange(3)
    extensions = []
    for index, (i, j, g) in enumerate(saved):
        x, z, w, d, t = basis(g)
        q = at(x, z, t)
        # A curb-facing end moves outward. Its rear wall, frontage and bearings stay fixed.
        dist, sign = min((Point(q(0, side * d / 2, 0)[::2]).distance(route), side) for side in [-1, 1])
        length = 0
        new = g
        if dist < 16 and g.distance(route) >= dist - 2.3:
            reach = min(5.6, dist - width / 2 - 0.85)
            for k in range(int(reach * 4), 0, -1):
                delta = sign * k / 4
                dx, dz = -sin(t) * delta, cos(t) * delta
                candidate = g.union(translate(g, dx, dz)).convex_hull.simplify(0.001)
                if protected.intersects(candidate):
                    continue
                neighbours = tree.query(candidate, predicate="intersects")
                if any(
                    n != index and candidate.intersection(tree.geometries[n]).area > 0.0001
                    for n in neighbours
                ):
                    continue
                if any(
                    candidate.intersection(other).area > 0.0001
                    for other in extensions
                    if candidate.intersects(other)
                ):
                    continue
                if m.range(candidate)[1] - m.range(candidate)[0] > 4.8:
                    continue
                new = candidate
                length = abs(delta)
                extensions.append(new)
                break
        if length:
            fronts.append(length)
        style = random.Random()
        style.setstate(styles[i, j])
        house(new, 23187 + i + 100000 * j, g, style)
    print(
        "146 retained / original, extended, median advance",
        len(saved),
        len(original),
        len(fronts),
        np.median(fronts),
    )
    land = town.union(high).difference(reserved).difference(sh.union_all(built).buffer(0.22))
    land = land.difference(revision.civic)
    sh.prepare(land)
    rng = random.Random(147)
    extra = []

    def frontage(line, setback, zone):
        n = max(1, round(line.length / 7.95))
        for j in range(n):
            s = line.length * (j + 0.5) / n
            b, c = line.interpolate(max(0, s - 1)), line.interpolate(min(line.length, s + 1))
            t = atan2(c.y - b.y, c.x - b.x)
            p = line.interpolate(s)
            for side in [-1, 1]:
                w = min(10, line.length / n - 0.28)
                if w < 6:
                    continue
                for d in (rng.uniform(16, 20), 14, 12):
                    x, z = at(p.x, p.y, t)(0, side * (d / 2 + setback), 0)[::2]
                    g = Polygon(rect(x, z, w, d, t))
                    if not zone.contains(g.centroid) or not land.covers(g):
                        continue
                    if any(g.intersects(v) for v in extra):
                        continue
                    floor, ceil = m.range(g)
                    if ceil - floor > 4.6 or floor < 4:
                        continue
                    extra.append(g.buffer(0.10, join_style=2))
                    house(g, 300000 + len(extra))
                    break

    rim = square.buffer(21)
    for edge in perimeter:
        frontage(edge, 0.9, rim)
    for line in lanes:
        frontage(line, 2.50, block)
    for line in streets:
        if line.distance(block) < 16:
            frontage(line, 2.5, block)
    coverage = sum(g.area for g in built)
    print("05,07 counts, new, total, area", counts, len(extra), len(built), round(coverage), flush=True)
    assert len(saved) > 0.85 * len(original) and len(fronts) > 300
    assert abs(sh.union_all(built).area - coverage) < 0.01
    assert min(counts) > 0
    assert all(g.distance(route) >= width / 2 + 0.44 for g in built)
    return built, plans, route


def market(m):
    # Leave the sculpture, the two central walks and five metres at each
    # shopfront clear. The striped canopies are open on all four sides.
    for col,x in enumerate((1575.,1637.)):
        for row,z in enumerate((-2816.,-2809.,-2802.,-2784.,-2777.,-2770.)):
            q=at(x,z,pi/2)
            shade=('8d392b','345e57','ac733f','455c70')[(col*3+row)%4]
            for u in (-2,2):
                for v in (-1.2,1.2):
                    m.box(*q(u,v,0)[::2],22.31,.10,.10,2.52,WOOD,43,lod=1)
                for v in (-1.66,1.66):
                    m.beam(q(u,0,25.56),q(u,v,24.82),.12,.14,WOOD,43,1)
            for i in range(10):
                a,b=-2.4+.48*i,-1.92+.48*i
                c=shade if i%2==0 else 'e4d7ae'
                for v in (-1.7,1.7):
                    m.face([q(a,0,25.6),q(b,0,25.6),q(b,v,24.84),q(a,v,24.84)],c)
                    m.face([q(a,v,24.84),q(b,v,24.84),q(b,v,24.58),q(a,v,24.58)],c)
            m.box(x,z,22.32,.97,3.8,.88,'865339',43)
            for i in range(4):
                m.box(x,z-1.4+i*.93,23.2,.83,.86,.16,'b58b56',44,lod=1)
                for j in range(3):
                    m.cyl(x-.26+j*.26,z-1.42+i*.93,23.36,.14,.16,
                          ('b95639','6b8053','c99a48','8d6649')[i],0,2,6)
    for x in (1584.,1628.):
        for z in (-2814.,-2772.):
            m.lamp(x,z,22.32)
            for sign in (-1,1):
                for v in (-.74,.74):
                    m.box(x+sign*2.1+v,z,22.32,.1,.51,.41,IRON,33,lod=2)
                m.box(x+sign*2.1,z,22.72,2.12,.56,.09,'88583c',43,lod=1)


def _streets(m, route, revision, lots):
    # A common intersection surface, two open gutters and dressed edge stones.
    # Cut before draping so there are no coincident strips at junctions.
    mask = p.square.union(revision.civic).union(p.channels)
    outside = route.buffer(1.6, quad_segs=3).difference(mask)
    for radius, color in ((1.40, 'c8bca7'), (1.26, '786f64'), (0, 'ad9c87')):
        inside = route.buffer(radius, quad_segs=3).difference(mask)
        _drape(m, outside.difference(inside), color, .22)
        outside = inside
    apron = revision.fronts.buffer(1).difference(mask).difference(route.buffer(1.6))
    apron = apron.difference(G(p.a.history["castle"])).difference(sh.union_all(lots))
    _drape(m, apron, 'aa9988', .10)


class Edge:
    def __init__(self, a, b):
        self.line = LineString([a, b])
        self.w = self.line.length
        self.angle = atan2(b[1]-a[1], b[0]-a[0])
        self.q = at(*a, self.angle)
        self.n = max(1, round(self.w / 2.56))
        self.pitch = self.w / self.n

    def point(self, u, out=0):
        return self.q(u, -out, 0)[::2]

    def box(self, m, u, out, y, w, d, h, color, lod=1, mat=0):
        x, z = self.point(u, out)
        m.box(x, z, y, w, d, h, color, mat, self.angle, lod)


def _edges(g):
    return [Edge(a,b) for a,b in pairs(contour(g)) if a != b]


def _extend(built, route, revision):
    # Rebuild the exterior after the sweep. Doors are cut in the final street
    # wall, never left behind a new solid bay. The former wall becomes internal.
    inside = revision.fronts.buffer(7).difference(sh.union_all([
        route.buffer(1.63), revision.civic, G(p.a.history["castle"]),
        G(p.a.history["wall"]["reserve"]), p.channels, p.square]))
    vacant = inside.difference(sh.union_all(built))
    roads = sh.STRtree([LineString([a,b]) for l in parts(route)
                        for a,b in zip(l.coords, list(l.coords)[1:])])
    result, bays = [], []
    for original in built:
        g = original
        if revision.fronts.intersects(g):
            for edge in _edges(original):
                if edge.w < 3:
                    continue
                mid = edge.w/2
                ray = LineString([edge.point(mid),edge.point(mid,15)])
                hits = roads.query(ray, predicate='intersects')
                if not len(hits):
                    continue
                dist = min(edge.line.centroid.distance(ray.intersection(roads.geometries[k])) for k in hits)
                if dist < 1.9:
                    continue
                sweep = Polygon([edge.point(0), edge.point(edge.w),
                                 edge.point(edge.w,dist+3), edge.point(0,dist+3)])
                clip = vacant.intersection(sweep)
                for other in bays:
                    if other.intersects(clip):
                        clip = clip.difference(other)
                for ext in parts(clip):
                    if not 1 <= ext.area <= edge.w*15 or ext.intersection(edge.line.buffer(.02)).area < .025:
                        continue
                    merged = sh.union(g, ext, grid_size=.00001)
                    if merged.geom_type != 'Polygon' or merged.interiors:
                        continue
                    g = merged
                    bays.append(ext)
        result.append(g.simplify(.00002))
    print('heritage street bays', len(bays), round(sum(b.area for b in bays)), flush=True)
    assert len(bays) > 60
    return result


def _access(edges, roads, obstacles, index, width):
    # Prefer a short end unless this forces a walk through a neighbour.
    options = []
    for edge in edges:
        if edge.w < 1.65:
            continue
        for j in dict.fromkeys([0, edge.n-1, edge.n//2]):
            u = edge.pitch*(j+.5)
            door = Point(edge.point(u))
            start = Point(edge.point(u,.07))
            k = roads.nearest(start)
            curb = nearest_points(start, roads.geometries[k])[1]
            path = LineString([door,curb])
            near = obstacles.query(path.buffer(.54,cap_style=2),predicate='intersects')
            blocked = any(i != index for i in near) or start.distance(curb) >= door.distance(curb)
            penalty = max(0,edge.w-width-1)*.65 + (j == edge.n//2 and edge.n>2)
            options.append((blocked, path.length+penalty, edge, j, path))
    blocked, _, front, j, path = min(options,key=lambda a:a[:2])
    return front, j, path, blocked


STONE = 'e2d4b9'
IRON = '435253'
WOOD = '59382d'


def _wall(m, edge, base, floors, wall, trim, role, entry, shop, old, family):
    """Local u right, v into house. Four wall panels leave a real opening."""
    q, box = edge.q, edge.box

    def panel(l, b, r, t, color, depth=0, mat=0, lod=0):
        if mat==0 and color==wall:
            mat=40
        elif mat==0 and color==WOOD:
            mat=43
        m.face([q(l,depth,b),q(l,depth,t),q(r,depth,t),q(r,depth,b)],color,mat,lod)

    for row, (bottom,top) in enumerate(zip(floors,floors[1:])):
        paint = wall if row < old else trim
        if role == 'blind' or edge.pitch < 1.48:
            panel(0,bottom,edge.w,top,paint)
            continue
        for j in range(edge.n):
            pitch = edge.pitch
            u = (j+.5)*pitch
            door = row == 0 and j == entry
            display = shop and row == 0 and not door
            stair = role == 'yard' and j == entry and row > 0
            if (role == 'flank' and (j%3 != 1 and not display)) or (
                    edge.n >= 7 and j == edge.n//2 and row and not stair):
                panel(u-pitch/2,bottom,u+pitch/2,top,paint)
                if row%3 == 1:
                    for k in range(4):
                        box(m,u,.04,bottom+1.6+k*.10,.61,.09,.06,IRON)
                continue
            span = min(pitch-.44, 1.24 if door else pitch*.81 if display else
                       .74 if stair else 1.49 if family in ('织坊','双脊') else 1.17)
            sill = bottom + (0 if door else .44 if display else 1.22 if stair else .83)
            head = min(top-.39, bottom+(2.83 if door or display else 2.31 if row == len(floors)-2 else 2.60))
            l, h = u-span/2, u+span/2
            depth = .54 if door else .47 if display else .43 if role in ('front','corner') else .29
            panel(u-pitch/2,bottom,l,top,paint)
            panel(h,bottom,u+pitch/2,top,paint)
            if not door:
                panel(l,bottom,h,sill,paint)
            panel(l,head,h,top,paint)
            ring = [(l,sill),(h,sill),(h,head),(l,head)]
            # Sandstone sill, two brick returns, dark lintel soffit. The inner
            # rebate catches less sky than the exposed lip.
            for side,((a,b),(c,d)) in enumerate(pairs(ring)):
                color = ('b3a18a','634838','3e3329','705140')[side]
                m.face([q(a,0,b),q(c,0,d),q(c,depth,d),q(a,depth,b)],color)
            if role in ('front','corner') and not door and not display:
                for pos in (l-.07,h+.07):
                    box(m,pos,.089,sill,.14,.20,head-sill,STONE if row==0 else trim,1,48)
            if door:
                panel(l,sill,h,sill+2.17,WOOD,depth)
                panel(l,sill+2.17,h,head,'587477',depth,37)
                box(m,u,-depth+.04,sill+2.13,span,.09,.10,trim)
                box(m,h-.16,-depth+.09,sill+.93,.047,.13,.26,'b99958',1,33)
                box(m,h+.11,.035,sill+1.55,.19,.08,.24,'385161')
                box(m,u,.07,head,span+.38,.19,.16,STONE)
            else:
                panel(l,sill,h,head,'475b64' if role=='yard' else '58717a',depth,32 if display else 37)
                box(m,u,-depth*.5+.11,sill-.13,span+.24,depth+.23,.138,STONE)
                if role in ('front','corner') and not display:
                    box(m,u,.114,head,span+.31,.27,.154,STONE if row==0 else trim)
                    if family in ('钟形','曲颈','山花') and row==1:
                        for side in (-1,1):
                            box(m,u+side*(span/2+.135),.082,sill+.02,.22,.15,head-sill-.02,WOOD,1,43)
                if not stair:
                    box(m,u,-depth+.043,sill,.064,.09,head-sill,trim)
                box(m,u,-depth+.045,head-.46,span,.095,.065,trim)
                if display:
                    box(m,u,-.10,sill,span,.24,.17,WOOD)
                    for sign in (-1,1):
                        box(m,u+sign*span*.37,.23,head+.05,.08,.53,.115,IRON)
                    box(m,u,.42,head+.165,span+.15,.20,.29,trim)
                    box(m,u,.34,head+.46,span+.27,.76,.11,IRON,2,33)
                elif family in ('阶梯','钟形','山花') and role not in ('front','corner'):
                    box(m,u,.036,head,span+.22,.12,.13,STONE)
    if role != 'blind':
        box(m,edge.w/2,.045,floors[-1]-.21,edge.w,.14,.21,STONE,2)
        if old < len(floors)-1:
            box(m,edge.w/2,.06,floors[old]-.24,edge.w,.18,.24,'bdac90',2)
        if role == 'yard':
            box(m,.115,.075,base,.095,.13,floors[-1]-base,IRON,2,33)


def _detour(edges, roads, obstacles):
    """Flood the local courtyard from real kerbs on a half-metre grid."""
    from scipy.ndimage import binary_dilation
    center = edges[0].line.centroid
    x,z = round(center.x),round(center.y)
    radius = max(64, int(center.distance(roads.geometries[roads.nearest(center)]))+40)
    limit = sh.box(x-radius-1,z-radius-1,x+radius+1,z+radius+1)
    nearby = obstacles.geometries.take(obstacles.query(limit))
    solid = sh.union_all([g.intersection(limit) for g in nearby]).buffer(.47,quad_segs=2)
    curb = sh.union_all(roads.geometries.take(roads.query(limit))).intersection(limit)
    if curb.is_empty:
        return
    sh.prepare(solid)
    xx,zz = np.mgrid[x-radius:x+radius:.5,z-radius:z+radius:.5]
    free = ~sh.intersects_xy(solid,xx,zz)
    target = curb.buffer(.36)
    sh.prepare(target)
    wave = sh.intersects_xy(target,xx,zz) & free
    seeds = {}
    for edge in edges:
        if edge.w < 1.65:
            continue
        for j in range(edge.n):
            u = edge.pitch*(j+.5)
            a,b = edge.point(u,.82)
            cell = round((a-x+radius)*2), round((b-z+radius)*2)
            if min(cell)>=0 and max(cell)<len(xx) and free[cell]:
                seeds[cell] = (edge,j,edge.point(u))
    if not seeds:
        return
    distance = np.full(xx.shape,999,dtype=int)
    distance[wave] = 0
    for step in range(1,4*radius+65):
        for cell,(edge,j,door) in seeds.items():
            if not wave[cell]:
                continue
            points = [door]
            while True:
                points.append((xx[cell],zz[cell]))
                if distance[cell] == 0:
                    break
                i,k = cell
                cell = min(((i+a,k+b) for a,b in ((0,1),(0,-1),(1,0),(-1,0))
                            if 0<=i+a<len(xx) and 0<=k+b<len(xx)),key=distance.__getitem__)
            points.append(nearest_points(Point(points[-1]),curb)[1].coords[0])
            return edge,j,LineString(points).simplify(.24),False
        wave = binary_dilation(wave,mask=free) & (distance==999)
        if not wave.any():
            break
        distance[wave] = step


# Cross sections expressed as fractions of the actual transverse span.
PROFILES = {
    '阶梯': [(0,0),(.5,1),(1,0)],
    '钟形': [(0,0),(.5,1),(1,0)],
    '曲颈': [(0,0),(.5,1),(1,0)],
    '山花': [(0,0),(.5,1),(1,0)],
    '折腰': [(0,0),(.18,.72),(.5,1),(.82,.72),(1,0)],
    '双脊': [(0,0),(.25,.76),(.5,.18),(.75,.76),(1,0)],
    '织坊': [(0,0),(.32,.92),(.32,.35),(.74,1),(1,0)],
    '偏脊': [(0,0),(.33,.91),(1,0)],
    '晒台': [(0,0),(.15,.47),(.85,.47),(1,0)],
    '仓阁': [(0,0),(.5,1),(1,0)],
    '排窗': [(0,0),(.50,1),(1,0)],
    '灯脊': [(0,0),(.37,.61),(.37,.85),(.5,1),(.63,.85),(.63,.61),(1,0)],
}


def _roof(m, g, front, e, family, wall, tile, stone):
    # Slice the true polygon into pitched strips. Close each end only where
    # the strip meets an exterior wall, including the oblique corner cuts.
    c,s = cos(front.angle),sin(front.angle)
    x,z = front.point(0)
    def uv(a,b):
        return (a-x)*c+(b-z)*s, (b-z)*c-(a-x)*s
    local = [uv(*a) for a in contour(g)]
    left, back, right, far = Polygon(local).bounds
    w, d = right-left, far-back
    h = min(5.9, .59*w)
    q = front.q
    profile = PROFILES[family]
    # On clipped parcels there is no room for the projecting frontispiece.
    # Carry a distinctive loft section through the whole roof instead.
    h*=dict(阶梯=1.08,钟形=.73,偏脊=1.04,曲颈=1.24,仓阁=1.14,晒台=.79).get(family,1.)
    if family=='钟形':
        profile=[(0,0),(.19,.44),(.37,.86),(.5,.94),(.63,.86),(.81,.44),(1,0)]
    if family=='曲颈':
        profile=[(0,0),(.25,.39),(.36,.55),(.4,1),(.60,1),(.64,.55),(.75,.39),(1,0)]
    if family=='灯脊':
        h *= 1.19
    if family=='排窗':
        profile=[(0,0),(.23,.78),(.48,1),(.52,1),(.77,.78),(1,0)]
    if family=='仓阁':
        profile=[(0,0),(.26,.84),(.5,1),(.74,.84),(1,0)]
    if abs(w-front.w)>.03:
        profile={'钟形':[(0,0),(.32,.59),(.44,.94),(.56,.94),(.68,.59),(1,0)],
                 '曲颈':[(0,0),(.28,.68),(.44,1),(.56,1),(.72,.68),(1,0)],
                 '山花':[(0,0),(.21,.52),(.5,1),(.79,.52),(1,0)]}.get(family,profile)
    for (i,a),(j,b) in zip(profile,profile[1:]):
        u,v = left+i*w,left+j*w
        if i == j:
            cut = LineString([front.point(u,-back+1),front.point(u,-far-1)])
            for part in parts(g.intersection(cut)):
                if part.length > .01:
                    l,t = part.coords[0],part.coords[-1]
                    m.face([lift(l,e+a*h),lift(l,e+b*h),lift(t,e+b*h),lift(t,e+a*h)],'54757c',37)
            continue
        def level(t):
            return e+h*(a+(b-a)*(t-u)/(v-u))
        strip = Polygon([q(l,k,0)[::2] for l,k in
                         ((u,back-1),(v,back-1),(v,far+1),(u,far+1))])
        roof = g.intersection(strip)
        for patch in parts(roof):
            if patch.area > .00001:
                m.plane(patch,lambda x,z:level(uv(x,z)[0]),tile,33 if family=='晒台' else 0)
        for (l,k),(r1,t) in pairs(local):
            if abs(l-r1)<1e-7:
                if not u <= l < v:
                    continue
                start,end = 0,1
            else:
                near,away = sorted(((u-l)/(r1-l),(v-l)/(r1-l)))
                start,end = max(0,near),min(1,away)
            if end-start < .000001:
                continue
            def pos(f):
                return l+(r1-l)*f,k+(t-k)*f
            l0,k0 = pos(start)
            l1,k1 = pos(end)
            y0,y1 = level(l0),level(l1)
            if max(y0,y1) <= e+.0001:
                continue
            pts = [q(l0,k0,e)]
            if y0 > e+.0001:
                pts.append(q(l0,k0,y0))
            if y1 > e+.0001:
                pts.append(q(l1,k1,y1))
            pts.append(q(l1,k1,e))
            m.face(pts,wall,40)
            m.beam(q(l0,k0,y0),q(l1,k1,y1),.15,.13,stone,lod=2)
    if abs(w-front.w)<.03 and h>2.35 and abs(left)<.02:
        def face(u,y,v=.15):
            return q(w/2-u,-v,e+y)
        if family in ('钟形','曲颈'):
            p.nora.parapet(m,face,w,h,wall,stone,p.nora.BELL if family=='钟形' else p.nora.NECK)
        if family in ('阶梯','山花'):
            for i in range(4):
                span = w*(1-i*.25)
                front.box(m,w/2,0,e+i*h/4,span,.29,h/4+.21,wall,0)
                front.box(m,w/2,0,e+(i+1)*h/4+.21,span+.08,.36,.19,stone,2)
            if family=='山花':
                p.nora.pediment(m,face,w,h,wall,stone)
        if family in ('钟形','曲颈','阶梯','山花','仓阁','排窗'):
            front.box(m,w/2,.19,e+.36,1.14,.21,1.34,'475966',2,37)
            front.box(m,w/2,.52,e+.87*h-.1,.16,1.06,.19,WOOD)
            p.nora.loft(m,face,h,stone,front.angle)
        if family in ('排窗','仓阁') and g.area>.998*w*d and d>5:
            frame = lambda u,v,y:q(u+w/2,v+d/2,y)
            for v in ((-.24*d,0,.24*d) if family=='排窗' and d>9 else (0,)):
                p.nora.dormer(m,frame,e,h,w,-1,v,IRON,stone)
    # A flue follows the inner kitchen wall and clears the ridge.
    pt = g.intersection(Polygon([q(a,b,0)[::2] for a,b in
        ((left+w*.52,back+d*.58),(left+w*.81,back+d*.58),
         (left+w*.81,back+d*.86),(left+w*.52,back+d*.86))])).representative_point()
    if not pt.is_empty and g.boundary.distance(pt)>.55:
        for offset in ((-.38,.38) if family=='偏脊' else (0,)):
            cx,cz = pt.x+c*offset,pt.y+s*offset
            m.box(cx,cz,e,.57,.74,h+.64,wall,0,front.angle,2)
            m.box(cx,cz,e+h+.64,.71,.89,.17,stone,0,front.angle,2)
    return h


def _drape(m, g, color, dy):
    # Snap submillimetre road slivers before subdivision at terrain seams.
    g = sh.set_precision(g,.001)
    if g.is_empty:
        return
    x,z,end,bottom = g.bounds
    for a in range(int(x//96)*96,int(end)+1,96):
        for b in range(int(z//96)*96,int(bottom)+1,96):
            patch = g.intersection(sh.box(a,b,a+96,b+96),grid_size=.001)
            if patch.area>.001:
                if not patch.is_valid:
                    patch = patch.buffer(0)
                sh.prepare(patch)
                for u in range(a,a+96,16):
                    for v in range(b,b+96,16):
                        if not patch.intersects(sh.box(u,v,u+16,v+16)):
                            continue
                        for tri in (((u,v),(u+16,v),(u,v+16)),
                                    ((u+16,v+16),(u+16,v),(u,v+16))):
                            for poly in parts(patch.intersection(Polygon(tri),grid_size=.001)):
                                if poly.area > .00001:
                                    m.plane(poly,lambda x,z:m.ground(x,z)+dy,color,46)


def _frontages(lots, route):
    """Associate lots on one side of one lane, never across the carriageway."""
    from scipy.spatial import cKDTree
    from collections import defaultdict
    from register150 import center
    centres = np.array([center(g) for g in lots])
    links = defaultdict(set)
    for i, ids in enumerate(cKDTree(centres).query(centres, k=5)[1]):
        for j in ids[1:]:
            # Exclude in both directions, regardless of build order.
            links[i].add(j)
            links[j].add(i)
    lines = [s for s in parts(route) if s.length > .5]
    streets = sh.STRtree(lines)
    frontage = defaultdict(list)
    for i,g in enumerate(lots):
        c = g.centroid
        k = int(streets.nearest(c))
        road = lines[k]
        t = road.project(c)
        a, b = road.interpolate(max(0,t-1)), road.interpolate(min(t+1,road.length))
        side = (c.x-a.x)*(b.y-a.y) > (c.y-a.y)*(b.x-a.x)
        frontage[k,side].append((t,i))
    # Keep both sides of a street distinct. A short corner return can share
    # its building campaign with the nearest run, without changing its entry.
    sections = []
    for (k,side), row in sorted(frontage.items()):
        runs = []
        for t,i in sorted(row):
            if not runs or t-runs[-1][-1][0]>29:
                runs.append([])
            runs[-1].append((t,i))
        for run in runs:
            sections.extend([list(group) for group in np.array_split(
                [i for _,i in run], (len(run)+7)//8)])
    # Cohorts represent a construction campaign, not an invented continuous
    # road. Match tiny remnants by the closest address and record corner lots.
    extra = set()
    while min(map(len,sections))<5:
        a = min(range(len(sections)),key=lambda k:len(sections[k]))
        short = sections.pop(a)
        def distance(s):
            return np.linalg.norm(centres[short,None,:]-centres[s][None,:,:],axis=2).min()
        candidates = [(distance(s)+max(0,len(s)+len(short)-8)*7,k)
                      for k,s in enumerate(sections)]
        _,b = min(candidates)
        group = sections[b]+short
        extra.update(short)
        if len(group)<=8:
            sections[b] = group
        else:
            # Preserve compact groups on a street corner. A 9-house return
            # borrows one address from the next campaign at its outer end.
            if len(group)==9:
                _,c = min((distance(s)+15*max(0,len(s)-7),j)
                          for j,s in enumerate(sections) if j!=b and len(s)<8)
                i = min(group,key=lambda i:np.linalg.norm(centres[sections[c]]-centres[i],axis=1).min())
                sections[c].append(i)
                extra.add(i)
                group.remove(i)
                sections[b]=group
            else:
                coord=centres[group]
                order=np.argsort(coord[:,np.ptp(coord,axis=0).argmax()],kind='stable')
                sections[b]=[group[j] for j in order[:len(group)//2]]
                sections.append([group[j] for j in order[len(group)//2:]])
    assert all(5<=len(s)<=8 for s in sections)
    sides = {i:side for (_,side),row in frontage.items() for _,i in row}
    plan = {}
    for section in sections:
        side = sum(sides[j] for j in section)*2>=len(section)
        x,z = centres[section[0]]
        ident = 'N%04x%04x' % (round(8*x),round(-8*z))
        if Point(x,z).distance(p.square) < 70:
            preferred = ('曲颈','钟形','山花')
            why = '广场商会街面，石框与装饰山墙'
            material = p.architecture.SLATE
        elif Point(x,z).distance(G(p.P['river'])) < 96:
            preferred = ('仓阁','织坊','双脊')
            why = '河侧仓屋转店住，保留装卸山墙与宽窗'
            material = p.architecture.TILE
        elif sum(basis(lots[j])[2] for j in section)/len(section) < 8:
            preferred = ('偏脊','折腰','阶梯')
            why = '窄进深街巷，错脊与阁楼'
            material = p.architecture.TILE
        elif side:
            preferred = ('灯脊','排窗','晒台')
            why = '内街作坊，屋面采光与工作台'
            material = p.architecture.SLATE
        else:
            preferred = ('阶梯','山花','钟形')
            why = '砖砌商宅，共用檐线收口'
            material = p.architecture.TILE
        for i in section:
            plan[i] = (ident, preferred, why+('，邻巷转角同期营建' if i in extra else ''), material)
    return plan, links


def heritage(m, revision):
    from register150 import choose, record
    built, plans, route = _plots(m, revision)
    lots = _extend(built, route, revision)
    from register150 import registry
    registry(m)
    street, links = _frontages(lots,route)
    assigned = {}
    curb = route.buffer(1.6,quad_segs=3)
    roads = sh.STRtree([LineString([a,b]) for l in parts(curb.boundary.union(p.square.boundary))
                        for a,b in zip(l.coords,list(l.coords)[1:])])
    protected = [p.channels,revision.civic,G(p.a.history['castle']),
                 G(p.a.history['wall']['reserve']),G(p.P['river']),p.a.lake]
    obstacles = sh.STRtree(lots+protected)
    paths = []
    unresolved = []
    for i,(g,original,(key,wall,old,double)) in enumerate(zip(lots,built,plans)):
        rng = random.Random(key)
        edges = _edges(g)
        width = basis(original)[2]
        front,j,path,blocked = _access(edges,roads,obstacles,i,width)
        if blocked:
            front,j,path,blocked = _detour(edges,roads,obstacles) or (front,j,path,True)
        door,kerb = path.coords[0],path.coords[-1]
        if blocked:
            unresolved.append(key)
        else:
            paths.append(path.buffer(.61,cap_style=2,join_style=3))
        levels = old*2 if double else old
        lo,base = m.range(g)
        shop = g.distance(p.square)<2 or rng.random()<.58
        floors = [base]+[base+3.32*k+(.72 if shop else 0) for k in range(1,levels+1)]
        e = floors[-1]
        # The street wall and the working rear court constrain the section.
        # Keep the historical 295 m penalty, then discriminate adjacent
        # silhouettes even when many more houses than types share a street.
        pool = list(PROFILES)
        if width<6.1:
            pool = [k for k in pool if k not in ('双脊','织坊','排窗')]
        street_id, preferred, why, tile_group = street[i]
        banned = {assigned[k] for k in links[i] if k in assigned}
        # Avoid adjacent gables with the same section even when they have
        # different crest ornament. Give the secondary trades their own roof.
        xy = tuple(g.centroid.coords[0])
        nearby = list(m.catalogue.near(*xy))
        local = {r['family'] for r,dist in nearby
                 if r['street_group'] and r['street_group']!=street_id and dist<47}
        def available(opts):
            return [k for k in opts if k in pool and k not in banned]
        theme = available(preferred)
        distinct = [k for k in theme if k not in local]
        eligible = distinct or theme or [k for k in available(pool) if k not in local] or available(pool)
        family = choose(m,g,eligible)
        if family not in preferred:
            why += '，邻屋已占主型，改用'+family+'区分门牌'
        # Pair-specific comparisons use the complete set in Registry.write.
        why += f'，临街{front.w:.1f}米/{front.n}跨，' + ('首层通铺' if shop else '独立门厅')

        assert family not in banned, (key, family)
        assigned[i] = family
        tile = rng.choice(tile_group)
        trim = rng.choice(('c59473','ae806a','cdab8b','b38874'))
        stone = rng.choice((STONE,'cbbbb0','d5c5a5'))
        # Set the threshold on the local landing. On rising terrain the
        # plinth steps down toward the street, leaving a full height door.
        rise = base-m.ground(*door)-.20
        if rise > .15:
            count = int(np.ceil(rise/.17))
            tread = min(.32, path.length/count)
            for k in range(count):
                a,b = path.interpolate(k*tread),path.interpolate((k+1)*tread)
                y = base-k*rise/count
                floor = min(m.ground(a.x,a.y),m.ground(b.x,b.y))-.04
                if y>floor:
                    m.box((a.x+b.x)/2,(a.y+b.y)/2,floor,1.34,a.distance(b),y-floor,
                          stone,48,atan2(b.y-a.y,b.x-a.x)-pi/2,1)
        m.prism(g,lo,base,'84796b',48,cap=False)
        yard = max(edges,key=lambda edge:edge.line.centroid.distance(front.line)*min(edge.w,3))
        for edge in edges:
            mid = Point(edge.point(.5*edge.w,.17))
            party = any(k!=i for k in obstacles.query(mid,predicate='intersects'))
            if edge is front:
                role = 'front'
            elif party:
                role = 'blind'
            elif edge is yard:
                role = 'yard'
            elif mid.distance(roads.geometries[roads.nearest(mid)]) < 3.5:
                role = 'corner'
            else:
                role = 'flank'
            entry = j if role=='front' else edge.n-1 if role=='yard' else -1
            _wall(m,edge,base,floors,wall,trim,role,entry,shop and role in ('front','corner'),old,family)
        h = _roof(m,g,front,e,family,wall,tile,stone)
        m.shell(g,base,e+.3*h,wall,3)
        change = ('原檐以上翻层；' if double else '')+('向街加建；' if g.area>original.area+.1 else '')
        record(m,g,'店住' if shop else '街宅',family,'17–19世纪推定','Amsterdam / nora',
               levels,front.n,f'砖{wall} 石{stone} 瓦{tile} 木门',
               f'沿街第{j+1}跨，院侧楼梯及后勤，方位{round(front.angle*180/pi-90)}°',
               family,change+('底层改铺' if shop else '原建'),
               '院内通道待核' if blocked else '',
               door=door,curb=None if blocked else kerb,height=e+h-base,access=list(path.coords),
               street_group=street_id,design_basis=why+' · '+'、'.join(preferred))
    print('heritage paths',len(paths),'unresolved',unresolved,flush=True)
    _streets(m,route,revision,lots)
    walks = sh.union_all(paths).difference(sh.union_all(lots+protected+[curb,p.square]))
    _drape(m,walks,'c5b6a2',.20)
    revision.oldtown(m,built,route)
