"""M05 CPU self-test. python3 -B selftest.py ATLAS.rgba8 GROVE_WGSL

1. Coverage: emulate Metal bilinear/repeat sampling of grove.rgba8 on a
   dense st grid (8 samples per texel) for every tile. Every st where the
   fragment could survive (alpha > 0 from the full tile; or from either
   tile for the blend variant) must lie inside the trapezoid parsed from
   the WGSL table. Reports kept/removed card area.
2. Geometry: emulate the original grove_vs and the M05 grove_vs for random
   instances, cameras and all 24 vertex ids. Each M05 vertex must equal the
   original card's affine map evaluated at its st (position, unit crown,
   st), i.e. same plane, same attributes at every covered pixel.
"""
import re, sys
import numpy as np

atlas = np.fromfile(sys.argv[1], np.uint8).reshape(1024, 1024, 4)[:, :, 3].astype(np.float64)/255
src = open(sys.argv[2]).read()
def table(name, n):
    body = src[src.index(f'const {name}='):]
    body = body[:body.index(');')]
    vals = [float(x) for x in re.findall(r'vec\df\(([^)]*)\)', body) for x in x.split(',')]
    return np.array(vals).reshape(-1, n)[1:] if False else np.array(vals).reshape(-1, n)
X = table('GROVE_TRIM_X', 4); Y = table('GROVE_TRIM_Y', 2)
assert X.shape == (144, 4) and Y.shape == (144, 2)

def bilinear(px, py):
    """Metal linear filter, repeat addressing, texel coords px,py (pixels)."""
    x = px-.5; y = py-.5
    x0 = np.floor(x).astype(int); y0 = np.floor(y).astype(int)
    fx = x-x0; fy = y-y0
    def at(xx, yy): return atlas[yy % 1024, xx % 1024]
    return ((1-fx)*(1-fy)*at(x0, y0)+fx*(1-fy)*at(x0+1, y0)
            + (1-fx)*fy*at(x0, y0+1)+fx*fy*at(x0+1, y0+1))

def inside(row, sx, sy, eps=1e-7):
    l0, r0, l1, r1 = X[row]; y0, y1 = Y[row]
    t = (sy-y0)/(y1-y0)
    L = l0+(l1-l0)*t; R = r0+(r1-r0)*t
    return (sy >= y0-eps) & (sy <= y1+eps) & (sx >= L-eps) & (sx <= R+eps)

def area(row):
    l0, r0, l1, r1 = X[row]; y0, y1 = Y[row]
    return .5*((r0-l0)+(r1-l1))*(y1-y0)

fails = 0
g = np.linspace(0, 1, 128*8+1)
sx, sy = np.meshgrid(g, np.linspace(0, 1, 112*8+1))
kept_full, kept_blend = [], []
for t in range(72):
    fullp = (t % 8*128+sx*127+.5, t//8*112+sy*111+.5)
    smallp = (1+14*t+sx*12, 1009+sy*14)
    af = bilinear(*fullp); asml = bilinear(*smallp)
    live_full = af > 0
    live_blend = live_full | (asml > 0)
    bad_f = live_full & ~inside(t, sx, sy)
    bad_b = live_blend & ~inside(72+t, sx, sy)
    if bad_f.any() or bad_b.any():
        fails += 1
        print('COVERAGE FAIL tile', t, bad_f.sum(), bad_b.sum())
    # Survivors of the .415 cut must be inside as well (subset of live).
    assert not ((af >= .415) & ~inside(t, sx, sy)).any()
    kept_full.append(area(t)); kept_blend.append(area(72+t))
kf = np.array(kept_full); kb = np.array(kept_blend)
print(f'coverage: 72 tiles x 2 variants, {sx.size} st samples each, fails={fails}')
print(f'card area kept, full variant: elevation {kf[:36].mean():.4f}, overhead {kf[36:].mean():.4f};'
      f' blend: elevation {kb[:36].mean():.4f}, overhead {kb[36:].mean():.4f}')
cov = np.array([(atlas[t//8*112:t//8*112+112, t % 8*128:t % 8*128+128] >= .415).mean() for t in range(72)])
print(f'texels >= .415 alpha: elevation {cov[:36].mean():.4f}, overhead {cov[36:].mean():.4f}')

# ---------------------------------------------------------------- geometry
rng = np.random.default_rng(211)
corner = np.array([(-1, 0), (1, 0), (1, 1), (-1, 0), (1, 1), (-1, 1)], float)
def rotate(v, a): return np.array([np.cos(a)*v[0]-np.sin(a)*v[1], np.sin(a)*v[0]+np.cos(a)*v[1]])
def common(vp, eye, h, radius):
    root = vp
    e = eye-root
    right = np.array([e[2], -e[0]])/np.sqrt(max(1e-4, e[0]**2+e[2]**2))
    angle = 6.2831853*((vp[0]*.12371+vp[2]*.39453) % 1)
    return right, angle
def original(i, uvc, vp, eye, h, radius, wind, wave):
    """Original grove_vs offset and st for corner uv (uvc), vertex id i."""
    right, angle = common(vp, eye, h, radius)
    overhead = 6 <= i < 12; close = i >= 12
    uv = uvc.copy()
    off = np.array([right[0]*uv[0]*radius, h*uv[1], right[1]*uv[0]*radius]); tip = uv[1]
    if close:
        side = 1. if i >= 18 else -1.
        turn = right*.5+side*.866*np.array([-right[1], right[0]])
        uv[1] = .21+.79*uv[1]; tip = uv[1]
        b = turn*uv[0]*radius*.89; l = right*side*uv[1]*radius*.14
        off = np.array([b[0]+l[0], uv[1]*h*.92, b[1]+l[1]])
    if overhead:
        c = rotate(np.array([uv[0], uv[1]*2-1])*radius, angle)
        tip = .49 if h < 4 else .625
        off = np.array([c[0], h*tip, c[1]])
    flex = wind*min(.28, h*.023)*tip*tip
    off = off+np.array([flex, 0, flex*(.23+.11*wave)])
    return off, np.array([uv[0]*.5+.5, uv[1]])
def m05(i, row, vp, eye, h, radius, wind, wave):
    right, angle = common(vp, eye, h, radius)
    overhead = 6 <= i < 12; close = i >= 12
    c = corner[i % 6]
    l0, r0, l1, r1 = X[row]; y0s, y1s = Y[row]
    y0 = max(y0s, .21 if close else 0.)
    y = max(y1s, y0) if c[1] > .5 else y0
    t = (y-y0s)/max(y1s-y0s, 1e-4)
    x = (r0+(r1-r0)*t) if c[0] > 0 else (l0+(l1-l0)*t)
    st = np.array([x, y]); a = 2*x-1
    off = np.array([right[0]*a*radius, h*y, right[1]*a*radius]); bend = y
    if close:
        side = 1. if i >= 18 else -1.
        turn = right*.5+side*.866*np.array([-right[1], right[0]])
        b = turn*a*radius*.89; l = right*side*y*radius*.14
        off = np.array([b[0]+l[0], y*h*.92, b[1]+l[1]]); bend = .0441+(y-.21)*(.9559/.79)
    if overhead:
        cc = rotate(np.array([a, y*2-1])*radius, angle)
        tip = .49 if h < 4 else .625
        off = np.array([cc[0], h*tip, cc[1]]); bend = tip*tip
    flex = wind*min(.28, h*.023)*bend
    return off+np.array([flex, 0, flex*(.23+.11*wave)]), st

worst = 0.
for trial in range(4000):
    vp = rng.uniform(-2e4, 2e4, 3); eye = vp+rng.normal(0, 300, 3)
    h = rng.uniform(2, 30); radius = rng.uniform(1, 9)
    wind = rng.uniform(-2.5, 2.5); wave = rng.uniform(-1, 1)
    species = rng.integers(0, 36); blend = rng.random() < .5
    for i in range(24):
        overhead = 6 <= i < 12
        row = species+(36 if overhead else 0)+(72 if blend else 0)
        # Original card corners -> affine map st -> offset.
        base = 12 if i >= 12 else (6 if overhead else 0)
        if i >= 18: base = 18
        P = {}
        for uvc in [(-1, 0), (1, 0), (-1, 1)]:
            o, s = original(base, np.array(uvc, float), vp, eye, h, radius, wind, wave)
            P[uvc] = (o, s)
        (o00, s00), (o10, s10), (o01, s01) = P[(-1, 0)], P[(1, 0)], P[(-1, 1)]
        new_off, new_st = m05(i, row, vp, eye, h, radius, wind, wave)
        # Solve st = s00 + a*(s10-s00) + b*(s01-s00)
        M = np.stack([s10-s00, s01-s00], 1)
        ab = np.linalg.solve(M, new_st-s00)
        want = o00+ab[0]*(o10-o00)+ab[1]*(o01-o00)
        err = np.abs(want-new_off).max()/max(1., np.abs(want).max())
        worst = max(worst, err)
        # st must stay inside the original card band
        assert -1e-6 <= new_st[0] <= 1+1e-6 and (.21 if i >= 12 else 0)-1e-6 <= new_st[1] <= 1+1e-6
print(f'geometry: 4000 instances x 24 vertices, worst relative offset error {worst:.2e}')
ok = fails == 0 and worst < 1e-9
print('SELFTEST', 'PASS' if ok else 'FAIL')
sys.exit(0 if ok else 1)
