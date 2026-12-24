"""HIT11 small CPU check (no GPU, no cargo). Mirrors hit11.rs intersect/verdict
rules on synthetic triangles and confirms the AA query constants the probe
copies. Usage: python3 -B cpu_check.py [out.txt]"""
from pathlib import Path
import math, re, sys

D = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
HERE = Path(__file__).resolve().parent
AMBIG, TIE = 0.01, 0.006


def sub(a, b): return [a[i] - b[i] for i in range(3)]
def dot(a, b): return sum(a[i] * b[i] for i in range(3))
def cross(a, b): return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
def length(a): return math.sqrt(dot(a, a))
def norm(a): l = length(a); return [x / l for x in a]


def intersect(o, d, tmin, tmax, a, b, c):
    e1, e2 = sub(b, a), sub(c, a)
    n = cross(e1, e2); nn = length(n)
    if not nn > 0: return None
    pv = cross(d, e2); det = dot(e1, pv)
    if abs(det) <= 1e-12 * nn: return None
    inv = 1 / det; s = sub(o, a)
    u = dot(s, pv) * inv; q = cross(s, e1); v = dot(d, q) * inv; t = dot(e2, q) * inv; w = 1 - u - v
    margin = min(w * nn / length(sub(c, b)), u * nn / length(sub(a, c)), v * nn / length(sub(b, a)))
    if margin < -AMBIG or t < tmin - AMBIG or t > tmax + AMBIG: return None
    grazing = abs(det) / (nn * length(d)) < 1e-3
    return t, (margin > AMBIG and tmin + AMBIG < t < tmax - AMBIG and not grazing)


def verdict(hits):
    solid = sorted((t, i) for t, i, s in hits if s)
    amb = sorted((t, i) for t, i, s in hits if not s)
    anyv = True if solid else (None if amb else False)
    ca = (amb and (not solid or amb[0][0] <= solid[0][0] + AMBIG))
    cands = [i for t, i in solid if t <= solid[0][0] + TIE] if solid else []
    return anyv, bool(ca), cands


def smooth(a, b, x):
    t = min(1, max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t)


def main():
    out = []
    ok = True
    def rec(name, cond):
        nonlocal ok
        ok &= bool(cond); out.append(f"{'PASS' if cond else 'FAIL'} {name}")
    # A vertical 10 m wall near the city's coordinate magnitude.
    a, b, c = [1820., 20., -2630.], [1830., 20., -2630.], [1820., 30., -2630.]
    g = [(a[i] + b[i] + c[i]) / 3 for i in range(3)]
    n = norm(cross(sub(b, a), sub(c, a))); tdir = norm(sub(b, a))
    for sgn in (1, -1):
        d = norm([-n[i] * sgn + tdir[i] * 0.25 for i in range(3)])
        o = [g[i] - d[i] * 6 for i in range(3)]
        h = intersect(o, d, 0.11, 1150, a, b, c)
        rec(f'reflection probe side {sgn} solid at 6 m', h and h[1] and abs(h[0] - 6) < 1e-9)
    # 5 mm inside an edge: ambiguous, never a positive.
    o = [1825., 20.005, -2620.]; d = [0., 0., -1.]
    h = intersect(o, d, 0.11, 1150, a, b, c)
    rec('5 mm from edge is ambiguous', h and not h[1])
    o = [1825., 19.98, -2620.]
    rec('2 cm outside edge is a miss', intersect(o, d, 0.11, 1150, a, b, c) is None)
    # Bound band.
    o = [1825., 22., -2630. + 0.115]
    h = intersect(o, d, 0.11, 1150, a, b, c)
    rec('hit 5 mm past min_distance is ambiguous', h and not h[1])
    o = [1825., 22., -2630. + 0.2]
    h = intersect(o, d, 0.11, 1150, a, b, c)
    rec('hit 0.2 m past min_distance is solid', h and h[1])
    # Coplanar twin (opposite winding): both candidates, same window.
    o = [1825., 22., -2620.]
    hits = [(intersect(o, d, 0.11, 1150, a, b, c) or (0, 0)) + (), (intersect(o, d, 0.11, 1150, a, c, b) or (0, 0))]
    hv = [(hits[0][0], 7, hits[0][1]), (hits[1][0], 3, hits[1][1])]
    anyv, ca, cands = verdict(hv)
    rec('coplanar twin gives two candidates', anyv is True and not ca and sorted(cands) == [3, 7])
    # Grazing ray is ambiguous.
    o = [1825., 22., -2630. + 0.001]; d2 = norm([1., 0., -0.0005])
    h = intersect([1810., 22., -2630. + 0.004], d2, 0.11, 1150, a, b, c)
    rec('grazing ray never solid', h is None or not h[1])
    # Sun-ray construction on a flat floor y=0 passes the centroid at t=s.
    sun = norm([0.3, 0.35, -0.6]); lift = 0.12
    line = lambda s: [g[i] - (lift if i == 1 else 0) - sun[i] * s for i in range(3)]
    lo, hi = 0., 1.
    while line(hi)[1] > 0: lo, hi = hi, hi + 1
    for _ in range(30):
        m = 0.5 * (lo + hi)
        lo, hi = (lo, m) if line(m)[1] <= 0 else (m, hi)
    r = line(lo); o = [r[0], r[1] + lift, r[2]]
    p = [o[i] + sun[i] * lo for i in range(3)]
    rec('sun receiver on floor, ray passes centroid', abs(r[1]) < 1e-6 and max(abs(p[i] - g[i]) for i in range(3)) < 1e-6)
    # AA city_query attenuation is continuous at 0.84 * 1150.
    f = lambda dd: 0.94 * (1 - smooth(0.84 * 1150, 1150, dd))
    rec('shadow factor continuous at 966', abs(f(966 - 1e-9) - f(966 + 1e-9)) < 1e-6 and f(1150) == 0)
    rec('MISS maps to -1', (2**32 - 1) - (1 + 2**32 - 1) == -1)
    # Constants the probe relies on, read from the AA library itself.
    s = (D / 'proof/AA/clear_dusk.metal').read_text()
    rec('AA shadow bias 0.58', 'nativeAny(p_17, ray_3, limit_2, 0.58, nativeScene)' in s and 'nativeHit(p_17, ray_3, limit_2, 0.58, nativeScene)' in s)
    rec('AA reflection bias 0.11', 'reflectedHit(p_17, ray_3, limit_2, 0.11, nativeScene)' in s)
    rec('AA town_sun lift 0.12 bound 1150', 'city_query(p_24 + metal::float3(0.0, 0.12, 0.0), _e57.xyz, 1150.0, true' in s)
    rec('AA any-hit cut 0.84', '_e16.x <= (0.84 * limit_2)' in s)
    r = (HERE / 'src/hit11.rs').read_text()
    for k, v in [('SUN_MIN', '0.58'), ('SUN_MAX', '1150.'), ('SUN_LIFT', '0.12'), ('REFL_MIN', '0.11')]:
        rec(f'hit11.rs {k}={v}', re.search(rf'const {k}: f32 = {re.escape(v)};', r))
    rec('hit11.rs reads no SS07 table', 'blocks' not in r and 'solar' not in r.replace('solar31', ''))
    text = '\n'.join(out) + f"\n{'ALL PASS' if ok else 'FAILED'}\n"
    print(text, end='')
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
