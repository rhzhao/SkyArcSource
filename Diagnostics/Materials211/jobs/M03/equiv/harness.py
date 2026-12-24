import sys, re, random, numpy as np
sys.path.insert(0, '.')
from rt import *
import rt
from wgsl2py import translate
OLD = open(sys.argv[1]).read(); NEW = open(sys.argv[2]).read()
N = int(sys.argv[3]) if len(sys.argv) > 3 else 20000

def fn_text(src, name):
    m = re.search(r'^fn ' + name + r'\(', src, re.M)
    if not m: return None
    i = src.index('{', m.start()); d = 0
    for j in range(i, len(src)):
        d += src[j] == '{'; d -= src[j] == '}'
        if d == 0: return src[m.start():j + 1]
def consts(src): return '\n'.join(re.findall(r'^const SNOW\w+=[^;]+;', src, re.M))

class Crag:
    def __init__(s, body, bands, grain, tail): s.body, s.bands, s.grain, s.tail = body, bands, grain, tail
class TerraShare:
    def __init__(s, crag, crag_ok, cover, cover_ok, drifts, flake, snow_ok):
        s.crag, s.crag_ok, s.cover, s.cover_ok, s.drifts, s.flake, s.snow_ok = crag, crag_ok, cover, cover_ok, drifts, flake, snow_ok
class G: pass
g = G()
g.eye = vec4f(120., 900., -300., 37.5); g.origin = vec4f(0., 0., 0., 0.)
g.sun = vec4f(.42, .55, -.72, 1.); g.pavement = [vec4f(40., -60., 30., 1600.)]; g.parallel_field = vec4f(300., 1500., 1900., 40.)
class Surface:
    def __init__(s, p, n, paint, local): s.p, s.n, s.paint, s.local, s.part = p, n, paint, local, F(0)
STATE = {'night': False, 'nosun': False}
def stub_ns():
    ns = {k: getattr(rt, k) for k in dir(rt) if not k.startswith('__')}
    ns.update(dict(g=g, Crag=Crag, TerraShare=TerraShare,
        at_night=lambda: STATE['night'], no_direct_sun=lambda: STATE['nosun'],
        sunColor=lambda: vec3f(1.1, .95, .8), late_fill=lambda: vec3f(.9, .95, 1.), twilight=lambda: F(.3),
        moon_strength=lambda: F(.7), MOON=normalize(vec3f(.3, .8, -.5)),
        fwidth=lambda x: V(np.abs(x) * F(1e-3) + F(.02)),
        tonemap=lambda c: vec4f(c / (F(1) + c), F(1)), fog=lambda c, p: V(c * F(.97) + F(.01) * length(p) * F(1e-4)),
        street_contact=lambda p, dist: vec3f(F(.5) + F(.5) * rt._h(7, *p), max(F(0), rt._h(8, *p) - F(.6)), max(F(0), rt._h(9, *p) - F(.5))),
        neighbourhood=lambda c, p, fp, n: V(c * F(.93) + F(.002) * rt._h(10, *p)),
        city_floor=lambda base, p, fp: vec3f(.29, .28, .26) * (F(.7) + fp * F(.01)) if rt._h(11, *p) < .15 else base,
        land_radiance=lambda c, p, n, dist, sunlit, part, transfer: V(c * (F(.4) + sunlit) + n * F(.01) + transfer * F(.1)),
        night_scene=lambda s, p, n, fp: V(p * F(1e-4) + fp),
        rock_face=None))
    def runway(c, q, grit, dist, fp):
        cs = g.parallel_field
        pp = vec2f(min_(abs_(q.x), abs_(q.x + cs.x)), abs_(q.y))
        if pp.x > 550. or pp.y > 2180.: return c
        return V(c * F(.5) + grit * F(.1) + fp * F(.001))
    ns['runway'] = runway
    return ns
NAMES = ['crags', 'crag_core', 'crag_finish', 'snow_coverage', 'snowpack', 'snow_drifts', 'snow_flake', 'snow_tint',
         'resort_sand', 'sand_region', 'sand_blend', 'terra_none', 'terra_ridge', 'ridge_color', 'rock_face',
         'night_rock', 'terra_hills', 'hills']
def load(src, block):
    ns = stub_ns()
    code = translate(consts(src)) + '\n'
    for nm in NAMES:
        t = fn_text(src, nm)
        if t: code += translate(t) + '\n'
    body = translate(block, wrap_returns='("ret",%s)')
    code += 'def terrain_block(s,p,n,dist,footprint,airport,runway_q,light,vis,c):\n'
    code += '\n'.join('    ' + l for l in body.split('\n')) + '\n    return ("fall",c,n,vis)\n'
    exec(code, ns); return ns, code
olines = OLD.split('\n')
old_block = '\n'.join(olines[736:829])
nb = NEW[NEW.index('   // M03 terrain.'):NEW.index(' }else if s.part>=90.{')]
O, ocode = load(OLD, old_block); Nn, ncode = load(NEW, nb)
open('old.py', 'w').write(ocode); open('new.py', 'w').write(ncode)

def same(a, b):
    if isinstance(a, tuple): return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, (str, bool)): return a == b
    return np.array_equal(np.asarray(a, np.float32).view(np.uint32), np.asarray(b, np.float32).view(np.uint32))
rng = random.Random(211)
def sample():
    k = rng.random()
    if k < .15: x, z = rng.uniform(-805, 429), rng.uniform(-2410, -1210)          # resort sand
    elif k < .3: x, z = rng.uniform(-9600, -4000), rng.uniform(1500, 7200)        # west lake
    elif k < .4: x, z = rng.uniform(6300, 11600), rng.uniform(-10600, -5200)      # east lake
    elif k < .55: x, z = rng.uniform(-700, 800), rng.uniform(-2300, 2200)         # runway
    else: x, z = rng.uniform(-12000, 12000), rng.uniform(-12000, 12000)
    y = rng.choice([rng.uniform(-4, 8), rng.uniform(5, 800), rng.uniform(680, 1300), rng.uniform(1300, 2100)])
    ny = rng.choice([rng.uniform(-.2, 1), rng.uniform(.85, 1), rng.uniform(.3, .9), 1.0])
    a = rng.uniform(0, 6.283); h = max(0., 1 - ny * ny) ** .5
    n = normalize(vec3f(h * np.cos(a), ny, h * np.sin(a)))
    dist = rng.choice([rng.uniform(0, 800), rng.uniform(2000, 3400), rng.uniform(3200, 5300), rng.uniform(0, 6000)])
    fp = rng.choice([rng.uniform(.01, .5), rng.uniform(.5, 20)])
    return vec3f(x, y, z), n, F(dist), F(fp), rng.random() < .1, F(rng.random()), F(rng.uniform(0, 1))
stats = {}
bad = 0
for i in range(N):
    p, n, dist, fp, airport, light, vis = sample()
    STATE['night'] = (i % 17 == 0); STATE['nosun'] = (i % 13 == 0)
    s = Surface(p - g.origin.xyz, n, vec4f(.2, .3, .4, rng.random() * .6), p)
    rq = p.xz - g.pavement[0].xy
    c0 = vec3f(.3, .2, .1)
    checks = [('ridge_color', lambda M: M['ridge_color'](p, n)),
              ('night_rock', lambda M: M['night_rock'](p, n, normalize(vec3f(.2, .5, .8)))),
              ('hills', lambda M: M['hills'](s))]
    if not STATE['night']:
        checks.append(('terrain', lambda M: M['terrain_block'](s, p, n, dist, fp, airport, rq, light, vis, c0)))
    for nm, f in checks:
        a, b = f(O), f(Nn)
        stats[nm] = stats.get(nm, 0) + 1
        if not same(a, b):
            bad += 1
            if bad < 6: print('MISMATCH', nm, p, n, dist, fp, airport, a, b)
# coverage of the skip branches in the new block
print('checked', stats, 'mismatches', bad)
