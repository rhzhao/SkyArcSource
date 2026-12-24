"""Compile the 06 estuary survey and the 1214p1 downtown plan."""
from pathlib import Path
import collections, csv, json, math, re, struct, subprocess, zlib
import numpy as np

WET = 0.75     # m above the water stage, as in Mesh::build_plot
here = Path(__file__).resolve().parent
assets = Path('graphics/assets')
studio = json.loads(Path('fixtures/world/Studio06.json').read_text())
assert studio['format'] == 'SkyArc Studio 06'
regions = {r['name'].split('·')[0].strip(): r['polygonXZ'] for r in studio['regions']}


def inside(poly, u, v):
    hit, j = False, len(poly) - 2
    for i in range(0, len(poly), 2):
        if (poly[i+1] > v) != (poly[j+1] > v) and \
                u < (poly[j]-poly[i])*(v-poly[i+1])/(poly[j+1]-poly[i+1])+poly[i]:
            hit = not hit
        j = i
    return hit


frozen = here/'studio06-sites.csv'
sites = {}
for r in list(csv.reader(open(frozen)))[1:]:
    name = r[1]
    x, y, z, u, t, v = map(float, r[2:8])
    cx, cz = map(float, name.split('@')[1].split('/')) if '@' in name else ((x+u)/2, (z+v)/2)
    sites[name] = dict(name=name, box=(x, z, u, v), y=y, top=t, cx=cx, cz=cz,
                       area=(u-x)*(v-z), kind=re.split(r'[@.]', name)[0])
parts = {}
for line in (assets/'day-sites.csv').read_text().splitlines():
    name, ids = line.split(',', 1)
    parts[name] = [int(i) for i in ids.split()]
facade = {}
index = 0
for k, rows in json.loads((assets/'facades.json').read_text())['groups'].items():
    if k.startswith('house-'):
        continue
    for j, *_ in rows:
        facade[f'{k}.{j}'] = index
        index += 1

# Studio terrain layer: [49002, cx, cz, nodes, lots, lakes, key, h, ...].
layer = studio['layer']
assert layer[0] == 49002 and layer[4] == 0 and layer[5] == 0
NODES = 3073
heights = {int(layer[6+2*i]): layer[7+2*i] for i in range(int(layer[3]))}
assert len(layer) == 6 + 2*len(heights)


def edited(x, z, ground):
    """Bilinear Studio height, or None away from the edited nodes. Brush
    strokes leave unedited nodes; those keep the site's surveyed base."""
    a, b = x/16. + 1536, z/16. + 1536
    i, j = math.floor(a), math.floor(b)
    s, t = a-i, b-j
    total = weight = 0.
    for k, w in [(i + NODES*j, (1-s)*(1-t)), (i+1 + NODES*j, s*(1-t)),
                 (i + NODES*(j+1), (1-s)*t), (i+1 + NODES*(j+1), s*t)]:
        if w > 1e-6:
            total += heights.get(k, ground)*w
            weight += w*(k in heights)
    return total if weight else None


def wet(cx, cz, w, d, yaw, ground):
    # Region 6 lies west of the eastern river stage table: the water is sea
    # level there. The current terrain under every region 6 site is dry.
    sn, cs = math.sin(yaw), math.cos(yaw)
    nx, nz = max(2, math.ceil(w/6)), max(2, math.ceil(d/6))
    for i in range(nx+1):
        for j in range(nz+1):
            u, v = (i/nx-.5)*w, (j/nz-.5)*d
            h = edited(cx + cs*u - sn*v, cz + sn*u + cs*v, ground)
            if h is not None and h < WET:
                return True
    return False


plan = Path('fixtures/world/plan.bin').read_bytes()
assert plan[:8] == b'SKYPLAN1'
edits, count = struct.unpack_from('<2I', plan, 8)
plots = {}
for r in struct.iter_unpack('<5f2I', plan[16+8*edits:]):
    x, z, w, d, yaw, floors, kind = r
    if kind == 0 and abs(x-1331.29) < .01 and abs(z+2144.27) < .01:
        x, z = 1305., -2155.  # mirrors sky_world::plan::plots
    plots[f'plot@{x:.2f}/{z:.2f}'] = (x, z, w, d, yaw)
assert len(plots) == count

razed = {}  # name -> reason
poly = regions['区域 6']
for s in sites.values():
    if s['name'] in razed or not inside(poly, s['cx'], s['cz']):
        continue
    if s['kind'] == 'plot':
        x, z, w, d, yaw = plots[s['name']]
        flooded = wet(x, z, w, d, yaw, s['y'])
    else:
        assert s['kind'].startswith('bay-'), s['name']
        x0, z0, x1, z1 = s['box']
        flooded = wet(s['cx'], s['cz'], x1-x0-2, z1-z0-2, 0., s['y'])
    if flooded:
        razed[s['name']] = 'region 6 in water'

# Clear the entire region from the immutable building catalogue, preserving
# the wheel as one unit including its glass, braces, plinth and warning light.
regions_p1 = json.loads(Path('fixtures/world/Regions06.json').read_text())['regions']
district = regions_p1[7]['polygonXZ']
island = regions_p1[11]['polygonXZ']
wheel = 'anchor-wheel.0'
selected = sorted(n for n, s in sites.items()
                  if n != wheel and inside(district, s['cx'], s['cz']))
razed.update(dict.fromkeys(selected, 'region 8 clearance'))
kit = sorted((sites[n]['cx'], sites[n]['cz']) for n in selected if n.startswith('kit@'))

# Generate static deletions offline. Keep triangles sharing the river surface.
def contained(x, z):
    hit = np.zeros(x.shape, dtype=bool)
    a, b = np.asarray(district).reshape(-1, 2).T
    for j in range(len(a)):
        if b[j] != b[j-1]:
            hit ^= ((b[j] > z) != (b[j-1] > z)) & (x < a[j] +
                (z-b[j])*(a[j-1]-a[j])/(b[j-1]-b[j]))
    return hit

def previous(name):
    text = (here/'infill.rs').read_text().split('const '+name+':')[1].split('= &[')[1].split(']')[0]
    return set(map(int, re.findall(r'\d+', text)))

def accessories(name, width, old):
    data = np.fromfile(assets/name, '<f4').reshape(-1, width)
    x, z = data[:, 0], data[:, 2]
    return set(np.flatnonzero(contained(x,z) & (np.hypot(x-1929.365,z+2687.71)>1)).tolist()) - previous(old)
frames = accessories('civic_towers.bin', 7, 'FRAMES')
lights = accessories('obstruction.bin', 4, 'LIGHTS')
data = zlib.decompress((assets/'district-runtime.bin').read_bytes())
_, _, _, batches, pv, pi = struct.unpack_from('<6I', data)
p = np.frombuffer(data,'<f4',pv*7,24).reshape(-1,7)
tri = np.frombuffer(data,'<u4',pi,24+28*pv).reshape(-1,3)
centre = p[tri].mean(axis=1)
roads = set(np.flatnonzero(contained(centre[:,0],centre[:,2]) &
             (centre[:,6] != 10)).tolist()) - previous('CUT')
# Orphan street furniture, parked cars, retaining slabs and rooftop fittings
# have no site name. Do not cut a surviving edge building into fragments.
owned = {i for row in parts.values() for i in row}
removed = previous('RETIRED')
extras = set()
offset = 24 + 28*pv + 4*pi
for batch in range(batches):
    v, e, c = struct.unpack_from('<3I', data, offset)
    offset += 12+12*v+4*e
    poses = np.frombuffer(data, '<f4', c*13, offset).reshape(-1,13)
    offset += c*52
    if batch >= batches-2:
        continue  # paired tree batches are already clipped at the trunk
    for j in np.flatnonzero(contained(poses[:,9],poses[:,11])).tolist():
        i = (batch << 20) | j
        x, y, z = poses[j,9:12]
        if i not in owned and i not in removed and math.hypot(x-1929.365,z+2687.71)>1:
            extras.add(i)
assert offset == len(data)
print('region 8',len(selected),'sites,',len(roads),'paving triangles,',len(extras),'accessories')
# Two exact 18-bit integers in the spare channels of each 64 m ridge
# cell. The curved park border is resolved separately in city_floor.
paving = []
for j in range(51, 75):
    for i in range(54, 85):
        bits = sum(1<<k for k in range(36) if inside(district,
            (i-32+(k%6+.5)/6)*64,(j-112+(k//6+.5)/6)*64))
        if bits:
            paving.append((i+j*128, bits%262144, bits//262144))
assert all(isee in range(54,85) and jsee in range(51,75)
           for isee,jsee in zip([int(x//64)+32 for x in district[::2]], [int(z//64)+112 for z in district[1::2]]))
drop, blocks = set(), set()
for name in razed:
    if '@' in name:
        continue
    ids = parts[name]
    assert ids and not set(ids) & drop, name
    drop.update(ids)
    if name in facade:
        blocks.add(facade[name])
lots = sorted(plots[n][:2] for n in razed if n.startswith('plot@'))
def f32(v):
    return repr(struct.unpack('<f', struct.pack('<f', v))[0]) + '_f32'
out = ['// Generated by studio06.py from Studio06.json and Regions06.json. Do not edit.',
       '// Positions in district-runtime, facades-runtime and plan.bin.']
for name, a in [('PARTS', drop), ('FACADES', blocks), ('FRAMES', frames), ('LIGHTS', lights), ('STREET_CUT', roads), ('EXTRAS', extras)]:
    out.append(f'pub(in crate::world) const {name}: &[u32] = &{sorted(a)};')
for name, a in [('PLOTS', lots), ('KIT', kit)]:
    out.append(f'pub(in crate::world) const {name}: &[[f32; 2]] = &[' +
               ', '.join(f'[{f32(x)}, {f32(z)}]' for x, z in a) + '];')
out.append(f'pub(in crate::world) const PAVING: &[(usize,u32,u32)] = &{paving};')
for name, polygon in [('DOWNTOWN',district), ('ISLAND',island)]:
    vertices = ','.join(f'[{x}_f32,{z}_f32]' for x,z in zip(polygon[::2],polygon[1::2]))
    out.append(f'pub(in crate::world) const {name}: &[[f32;2]] = &[{vertices}];')
target = here/'studio06.rs'
target.write_text('\n'.join(out) + '\n')
subprocess.run(['rustfmt', '--edition', '2021', str(target)], check=True)

with open(here/'studio06.csv', 'w', newline='') as f:
    w = csv.writer(f)
    w.writerow(['site', 'reason', 'x', 'z', 'footprint_m2', 'top'])
    for name in sorted(razed):
        s = sites[name]
        w.writerow([name, razed[name], f"{s['cx']:.2f}", f"{s['cz']:.2f}", f"{s['area']:.0f}", f"{s['top']:.2f}"])
summary = collections.Counter(razed.values())
print('razed', len(razed), dict(summary))
