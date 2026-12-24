import sys, random
sys.argv = [sys.argv[0], sys.argv[1], sys.argv[2], '0']
exec(open('harness.py').read())
import rt
CNT = {'n': 0}
def wrap(ns):
    def noise(p): CNT['n'] += 1; return rt.noise(p)
    def noise3(p): CNT['n'] += 1; return rt.noise3(p)
    def fbm(p):
        r = np.array([[1.58, -1.29], [1.29, 1.58]], dtype=np.float32); u = V(p); s = F(0); k = F(.53)
        for i in range(5): s = s + k * noise(u); u = V(r @ u + F(1.43)); k = k * F(.5)
        return s
    ns.update(noise=noise, noise3=noise3, fbm=fbm)
wrap(O); wrap(Nn)
rng.seed(7)
bands = {'terrain <2170': [0, 0, 0], 'terrain 2170-3290': [0, 0, 0], 'terrain 3290-5180': [0, 0, 0], 'ridge (hills)': [0, 0, 0]}
STATE['night'] = False; STATE['nosun'] = False
for i in range(4000):
    p, n, dist, fp, airport, light, vis = sample()
    s = Surface(p - g.origin.xyz, n, vec4f(.2, .3, .4, rng.random() * .6), p); rq = p.xz - g.pavement[0].xy
    for band, cond, f in [('terrain <2170', dist < 2170, lambda M: M['terrain_block'](s, p, n, dist, fp, False, rq, light, vis, vec3f(.3, .2, .1))),
                          ('terrain 2170-3290', 2170 < dist <= 3290, lambda M: M['terrain_block'](s, p, n, dist, fp, False, rq, light, vis, vec3f(.3, .2, .1))),
                          ('terrain 3290-5180', 3290 < dist < 5180, lambda M: M['terrain_block'](s, p, n, dist, fp, False, rq, light, vis, vec3f(.3, .2, .1))),
                          ('ridge (hills)', True, lambda M: M['hills'](s))]:
        if not cond: continue
        CNT['n'] = 0; f(O); a = CNT['n']; CNT['n'] = 0; f(Nn); b = CNT['n']
        bands[band][0] += 1; bands[band][1] += a; bands[band][2] += b
for k, (c, a, b) in bands.items():
    print(f'{k:20s} samples {c:5d}  noise fetches/px  old {a/c:6.1f}  new {b/c:6.1f}  ({100*(1-b/a):.0f}% fewer)')
