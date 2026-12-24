"""Compile the Studio 06 building edits into district/studio06.rs.

Run from the SkyArcEngine root after infill.py and day_sites.py:
    .local/py128/bin/python graphics/src/world/district/studio06.py

Inputs: fixtures/world/Studio06.json (changes + region polygons + terrain
layer), the daylight catalog (day-owners.csv, day-sites.csv), facades.json,
obstruction.bin, civic_towers.bin, plan.bin and studio06-pads.json (survey pad records from eras.py).
Never touches infill.rs: CUT and the other road tables stay as they are.

Scope
  * changes: every finish=5 site is razed; tower-11.9 is replaced by the
    Studio model 4 block (9 floors, 46.69 x 41.02 m, yaw 0).
  * region 8: kit houses, strand blocks and small-footprint towers (bounding
    box < SMALL m^2) are razed. Anchors (landmarks) and parks are kept.
  * region 6: plots and bay houses that stand in water once the Studio 06
    terrain layer is applied (same test as the build_plot water guard).
"""
from pathlib import Path
import collections, csv, json, math, re, struct, subprocess, zlib

SMALL = 2000.  # m^2, axis-aligned footprint of a region 8 tower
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


# Catalogue of every emitted building, from the daylight bake made before
# Studio 06. A rebake drops the razed sites from day-owners.csv, so the first
# run freezes the needed columns in studio06-sites.csv and later runs use it.
frozen = here/'studio06-sites.csv'
if not frozen.exists():
    with open(frozen, 'w', newline='') as f:
        w = csv.writer(f)
        for r in csv.reader(open(assets/'day-owners.csv')):
            w.writerow(r[:8])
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
for name, e in studio['changes'].items():
    assert name in sites, name
    if e.get('finish') == 5:
        razed[name] = 'studio finish 5'
replace = {n: e for n, e in studio['changes'].items() if e.get('model') is not None and e.get('finish') != 5}
assert list(replace) == ['tower-11.9'], replace
for name in replace:
    razed[name] = 'studio model 4'

poly = regions['区域 8']
for s in sites.values():
    if s['name'] in razed or not inside(poly, s['cx'], s['cz']):
        continue
    if s['kind'] == 'kit' or s['kind'].startswith('strand-'):
        razed[s['name']] = 'region 8 low-rise'
    elif s['kind'].startswith('tower-') and s['area'] < SMALL:
        razed[s['name']] = 'region 8 small tower'
    else:
        assert s['kind'].startswith(('tower-', 'anchor-')), s['name']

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

# District instances. Pavement (mode 7) is not in day-sites: a razed tower
# keeps its level foundation as a pocket square, except under the new block.
pads = json.loads((here/'studio06-pads.json').read_text())
data = zlib.decompress((assets/'district-runtime.bin').read_bytes())
_, _, _, n, pv, pi = struct.unpack_from('<6I', data)
off = 24 + 28*pv + 4*pi
lookup = collections.defaultdict(list)
def normalized(record):
    return struct.pack('<12f4B', *(x or 0 for x in struct.unpack('<12f4B', record)))
for b in range(n):
    v, i, c = struct.unpack_from('<3I', data, off)
    off += 12 + 12*v + 4*i
    for j in range(c):
        lookup[b, normalized(data[off:off+52])].append((b << 20) | j)
        off += 52
assert off == len(data)

infill = (here/'infill.rs').read_text()
def table(name):
    body = re.search(r'const ' + name + r': &\[u32\] = &\[(.*?)\];', infill, re.S).group(1)
    return {int(x) for x in re.findall(r'\d+', body)}
old = {k: table(k) for k in ('RETIRED', 'FOUNDATIONS', 'PARKS', 'SHOP_FRONTS', 'FRAMES', 'LIGHTS', 'CUT')}

drop, courts, blocks = set(), set(), set()
for name in razed:
    if '@' in name:
        continue
    ids = parts[name]
    assert ids and not set(ids) & drop, name
    drop.update(ids)
    if name in facade:
        blocks.add(facade[name])
    if name.startswith('tower-'):
        b, record = pads[name]
        pos, = lookup[b, bytes.fromhex(record)]
        (drop if name in replace else courts).add(pos)
assert not drop & (old['RETIRED'] | old['FOUNDATIONS']) and not courts & old['FOUNDATIONS']
assert not blocks & (old['PARKS'] | old['SHOP_FRONTS'])

# Roof beacons and office frames, linked to the nearest razed tower roof
# as in Studio 06 catalog.py.
towers = [(s['box'], s['top'], s['name']) for s in sites.values() if s['kind'].startswith('tower-')]
def owner(x, y, z):
    best = min(((abs(y-t) + .1*math.hypot(x-(b[0]+b[2])/2, z-(b[1]+b[3])/2), name)
                for b, t, name in towers
                if b[0]-1 < x < b[2]+1 and b[1]-1 < z < b[3]+1 and abs(y-t) < 15), default=(0, None))
    return best[1]
lights = [i for i, row in enumerate(struct.iter_unpack('<4f', (assets/'obstruction.bin').read_bytes()))
          if i not in old['LIGHTS'] and owner(*row[:3]) in razed]
frames = [i for i, row in enumerate(struct.iter_unpack('<7f', (assets/'civic_towers.bin').read_bytes()))
          if i not in old['FRAMES'] and owner(*row[:3]) in razed]

kit = sorted((sites[n]['cx'], sites[n]['cz']) for n in razed if n.startswith('kit@'))
lots = sorted(plots[n][:2] for n in razed if n.startswith('plot@'))
e = replace['tower-11.9']
s = sites['tower-11.9']
assert e['model'] == 4 and e['dx'] == e['dz'] == 0 and e['scale'] == 1
block = (s['cx'] + e['dx'], s['cz'] + e['dz'], e['width'], e['depth'], e['angle'], e['floors'], e['model'])

def f32(v):
    return repr(struct.unpack('<f', struct.pack('<f', v))[0]) + '_f32'
out = ['// Generated by studio06.py from fixtures/world/Studio06.json. Do not edit.',
       '// Positions in district-runtime, facades-runtime, obstruction.bin and civic_towers.bin.']
for name, a in [('PARTS', drop), ('COURTS', courts), ('FACADES', blocks), ('FRAMES', frames), ('LIGHTS', lights)]:
    out.append(f'pub(in crate::world) const {name}: &[u32] = &{sorted(a)};')
for name, a in [('KIT', kit), ('PLOTS', lots)]:
    out.append(f'pub(in crate::world) const {name}: &[[f32; 2]] = &[' +
               ', '.join(f'[{f32(x)}, {f32(z)}]' for x, z in a) + '];')
x, z, w, d, yaw, floors, model = block
out.append('pub(in crate::world) const REPLACEMENT: sky_world::plan::Plot = sky_world::plan::Plot {'
           f' x: {f32(x)}, z: {f32(z)}, width: {f32(w)}, depth: {f32(d)}, yaw: {f32(yaw)},'
           f' floors: {floors}, kind: {model} }};')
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
print('district parts', len(drop), 'pocket squares', len(courts), 'facades', len(blocks),
      'frames', len(frames), 'beacons', len(lights), 'kit', len(kit), 'plots', len(lots))
print('replacement', block)
