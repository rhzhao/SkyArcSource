"""Bake Studio 06 over the accepted Build 127 survey. Run via studio06.sh.

argv[1]: base posts (3073² f32, compiled with --cfg accepted04)
argv[2]: water stage at the same posts (independent of terrain)

* The 23131 Studio06 brush posts are absolute heights on that base. Wet river
  and lake posts keep their bed, dry posts above a hidden stage stay dry.
* Region 9 becomes ridged mountains continuing the eastern ranges.
* Region 10 becomes a massif below 1000 m, under the main runway's southern
  approach and transitional surfaces.
* Region 11 becomes open sea between the north coast and the central bay.
* The estuary pass grades only painted posts against retained structures.
  Regenerate the district/studio06.csv site list before changing this plan.
1214p1 softens region 4. Survey 139 also rounds eastern mountain ridges.
140 naturalises the former south airfield and carries the western land to the edge.
"""
from pathlib import Path
from estuary06 import grade
import hashlib
import json
import sys
import zlib
import numpy as np
from scipy.ndimage import gaussian_filter as blur, distance_transform_edt as edt, label, map_coordinates, spline_filter, binary_opening

root = Path('fixtures/world')
plan = json.loads((root/'Studio06.json').read_text())
N = 3073
src = np.fromfile(sys.argv[1], '<f4').reshape(N, N)
stage = np.fromfile(sys.argv[2], '<f4').reshape(N, N)
coords = np.arange(-24576, 24577, 16, dtype=np.float32)
X, Z = np.meshgrid(coords, coords)


def smooth(a, b, t):
    t = np.clip((t-a)/(b-a), 0., 1.)
    return t*t*(3.-2.*t)


def mix(a, b, t):
    return a+(b-a)*t


def polygon(r):
    u, v = np.asarray(r['polygonXZ']).reshape(-1, 2).T
    p, q = np.roll(u, 1), np.roll(v, 1)
    mask = np.zeros((N, N), bool)
    for j, y in enumerate(coords):
        k = (v > y) != (q > y)
        if not k.any():
            continue
        cuts = np.sort(u[k]+(y-v[k])*(p[k]-u[k])/(q[k]-v[k]))
        for a, b in np.searchsorted(coords, cuts).reshape(-1, 2):
            mask[j, a:b] = True
    return mask


_lattices = {}


def noise(x, z, scale, seed):
    """Smooth noise in (-1, 1): cubic B-spline through a seeded 256² lattice.
    Unlike value noise, ridges built from it show no lattice-aligned creases."""
    if seed not in _lattices:
        g = np.random.default_rng(seed).standard_normal((256, 256))
        _lattices[seed] = spline_filter(g, 3, mode='grid-wrap')
    q = np.stack([np.asarray(z, 'f8')/scale, np.asarray(x, 'f8')/scale])
    v = map_coordinates(_lattices[seed], q.reshape(2, -1), order=3, mode='grid-wrap', prefilter=False)
    return np.tanh(.75*v).reshape(np.shape(x))


def fbm(x, z, scale, seed, octaves=4):
    out, amp, total = 0., 1., 0.
    for o in range(octaves):
        c, s = np.cos(1.1*o), np.sin(1.1*o)
        out = out+amp*noise(c*x-s*z, s*x+c*z, scale/2**o, seed+o*7919)
        total += amp
        amp *= .5
    return out/total


def ridged(x, z, scale, seed, octaves=4):
    out, amp, total, weight = 0., 1., 0., 1.
    for o in range(octaves):
        c, s = np.cos(.7*o), np.sin(.7*o)
        # Rounded crest: a hard |n| kink renders as a one-post ruled line.
        n = 1-np.sqrt(noise(c*x-s*z, s*x+c*z, scale/2.1**o, seed+o*104729)**2+.004)
        n = n*n*weight
        weight = np.clip(n*1.6, 0, 1)
        out = out+amp*n
        total += amp
        amp *= .5
    return out/total


def surround(h, keep, sigma):
    """Normalized convolution: extend heights of `keep` posts over the rest."""
    # A 4 sigma kernel leaves a seam where its support ends inside the polygon.
    w = keep.astype('f8')
    num = blur(np.where(keep, h, 0.).astype('f8'), sigma, truncate=14.)
    return num/np.maximum(blur(w, sigma, truncate=14.), 1e-300)


def window(mask, pad):
    j, i = np.nonzero(mask)
    return slice(max(j.min()-pad, 0), min(j.max()+pad+1, N)), slice(max(i.min()-pad, 0), min(i.max()+pad+1, N))


def detail(x, z, h, seed):
    """Rock ribs and scree comparable to relief::sculpt on steep ground."""
    gz, gx = np.gradient(h, 16.)
    grade = np.hypot(gx, gz)
    rugged = smooth(.05, .6, grade)
    ribs = 1-np.abs(fbm(x*.82+z*.57, z*.82-x*.57, 140, seed, 3))
    scree = fbm(x, z, 40, seed+5, 2)
    return (2.+12.*rugged)*(ribs-.55)+(1.+4.*rugged)*scree


revision = json.loads((root/'Regions06.json').read_text())
assert all(a['polygonXZ'] == b['polygonXZ'] for a,b in zip(plan['regions'], revision['regions']))
regions = [polygon(r) for r in revision['regions']]
accepted = np.logical_or.reduce(regions[:8])
h = src.astype('f8').copy()
report = {}

# ---- Studio brush posts -------------------------------------------------
L = np.array(plan['layer'][6:6+2*int(plan['layer'][3])], 'f8').reshape(-1, 2)
assert plan['layer'][0] == 49002 and len(L) == 23131 and plan['layer'][4:6] == [0, 0]
key, target = L[:, 0].astype(np.int64), L[:, 1]
base, level = src.flat[key].astype('f8'), stage.flat[key].astype('f8')
wet = (level > 0) & (base < level)
dry_stage = (level > 0) & ~wet
value = np.where(wet, base, target)
value = np.where(dry_stage, np.maximum(value, np.minimum(base, level+1.)), value)
h.flat[key] = value
report['studio posts'] = len(key)
report['kept wet bed'] = int(wet.sum())
report['raised above hidden stage'] = int((dry_stage & (target < value)).sum())
report['max |applied-requested|'] = float(np.abs(value-target)[~wet].max())

# Posts the region edits must not touch. Existing water stage, the city
# survey and road neighbourhood, Studio posts and accepted regions 1-8.
city = zlib.decompress(Path('graphics/assets/district-runtime.bin').read_bytes())
count = np.frombuffer(city, '<u4', 6)[4]
roads = np.frombuffer(city, '<f4', count*7, 24).reshape(-1, 7)
paved = np.zeros((N, N), bool)
i, j = np.rint(roads[:, [0, 2]]/16+1536).astype(int).T
paved[j, i] = True
parcel = np.unpackbits(np.fromfile('graphics/assets/district.mask', 'u1'), bitorder='little').reshape(1536, 512)
paved[1196:1964, 1536:1792] |= parcel.reshape(768, 2, 256, 2).any(axis=(1, 3))
fixed = accepted | paved | (stage > 0)
fixed.flat[key] = True
road_fade = smooth(38, 138, edt(~paved)*16)


def inside(mask, band, sea_fixed):
    """Weight that is 0 on every fixed post and rises over `band` metres."""
    free = mask & ~fixed
    if sea_fixed:
        free &= src >= 0
    sl = window(mask, int(band/16)+4)
    d = edt(free[sl])*16.
    w = np.zeros((N, N))
    w[sl] = smooth(0, band, d)
    return w*road_fade, d, sl


def approach_cap(x, z):
    """Main field south approach (2 %, 15 % splay) and the fjord field's north
    approach, 30 m below the surface. A 14.3 % transitional slope for 600 m
    to either side, then a 50 % mountain flank."""
    cap = np.full(x.shape, 1e9)
    for cx, end, elev, sign in [(1010., 7880., 24., 1.), (4096., 19600., 12., -1.)]:
        s = sign*(z-end)
        half = 300.+.15*np.maximum(s, 0)
        e = np.maximum(np.abs(x-cx)-half, 0)
        c = elev-30.+.02*np.maximum(s, 0)+.143*np.minimum(e, 600)+.5*np.maximum(e-600, 0)
        cap = np.minimum(cap, np.where(s > -60, c, 1e9))
    return cap


# Shaping uses a blurred distance. The raw distance transform has straight
# creases along the medial axis of each polygon.
# ---- Region 11 : open sea ---------------------------------------------
m = regions[10]
sl = window(m, 80)
x, z, b = X[sl], Z[sl], src[sl].astype('f8')
mm = m[sl]
d = edt(mm & ~fixed[sl])*16.
# Land around the polygon. Slivers under ~100 m wide on the drawn edge
# (sand spits at the bay) do not anchor a coastline of their own.
shore = binary_opening(~mm & (b >= 0), iterations=3) & ~mm
reach_d = blur(edt(~shore)*16., 10)
local = surround(b, shore, 30)                    # boundary land height
reach = np.clip(np.maximum(local, 0)/.34, 220, 1100)
coast = reach*(1+.45*fbm(x, z, 2100, 1101, 3))+170*fbm(x, z, 520, 1109, 2)
s = reach_d-np.maximum(coast, 120)                # < 0 land, > 0 sea
k = .14+.4*np.clip(fbm(x, z, 900, 1117, 2)+.25, 0, 1)
k = np.maximum(k, (np.maximum(local, 0)+20)/np.maximum(coast, 120))
land = 1.+np.maximum(-s, 0)*k
shelf = 1.-.03*s-.075*np.logaddexp(0, (s-160)/60)*60
floor = -(150+28*fbm(x, z, 2600, 1123, 3))
sea = floor+25*np.logaddexp(0, (shelf-floor)/25)  # soft sea floor
# Where the polygon meets existing sea, run the bed into the outside depth.
wet_out = ~mm & (b < 0)
near_sea = edt(~wet_out)*16.
sea = mix(surround(b, wet_out, 12), sea, smooth(0, 500, near_sea))
profile = np.where(s < 0, land, sea)
profile += np.where(s > 0, 6*fbm(x, z, 260, 1129, 3)*smooth(0, 300, s)*smooth(0, 300, near_sea), 0)
# Feather only against land outside: an edge against open water may flood.
edge = edt(~(~mm & (b >= 0)))*16.   # posts against land outside keep it
cut = mix(b, np.minimum(b, profile), smooth(0, 48, edge)*road_fade[sl])
# Any pocket below sea level that does not reach open water is lifted to 1.5 m.
lab, _ = label(cut < 0)
open_sea = np.unique(lab[(cut < 0) & ~mm & (b < 0)])
pocket = (cut < 0) & ~np.isin(lab, open_sea[open_sea > 0])
cut[pocket] = 1.5
h[sl] = np.where(mm & ~fixed[sl], cut, h[sl])
report['region 11 pockets lifted'] = int((pocket & mm).sum())

# ---- Region 9 : ridges continuing the eastern ranges --------------------
m = regions[8]
w, d, sl = inside(m, 640, True)
x, z, b = X[sl], Z[sl], src[sl].astype('f8')
mm = m[sl]
ds = blur(d, 12)
env = np.maximum(mix(surround(b, ~mm, 22), surround(b, ~mm, 70), smooth(300, 2200, ds)), 0)
floor9 = np.maximum(blur(b, 6), env*.55)
theta = np.radians(-13.)
warp = 420*fbm(x, z, 2600, 901, 3)
u = np.cos(theta)*x+np.sin(theta)*z+warp
v = -np.sin(theta)*x+np.cos(theta)*z+.6*warp+180*fbm(x, z, 900, 903, 2)
crest = ridged(u/2.3, v, 1150, 907, 4)          # long ranges along u
spur = ridged(x+.6*warp, z-.4*warp, 620, 911, 3)
pattern = np.clip(.78*crest+.32*spur-.1+.1*fbm(x, z, 900, 917, 2), 0, None)**1.2
pattern /= np.percentile(pattern[mm], 99.5)
# Crests of about 1.1 km in the east, 0.6 km towards the city and coast.
amp = (620+.3*env)*smooth(0, 1400, ds)*(.5+.5*smooth(3600, 7500, x))
target = floor9+amp*pattern
target = target+detail(x, z, target, 929)*smooth(0, 300, ds)
# Never cut down the existing ranges the ridges continue.
target = np.where(b < 0, b, np.maximum(target, np.maximum(b, 6.)))
h[sl] = np.where(mm & ~fixed[sl], mix(b, target, w[sl]), h[sl])

# ---- Region 10 : massif below 1000 m ------------------------------------
m = regions[9]
w, d, sl = inside(m, 520, True)
x, z, b = X[sl], Z[sl], src[sl].astype('f8')
mm = m[sl]
ds = blur(d, 14)
env = np.maximum(mix(surround(b, ~mm, 20), surround(b, ~mm, 60), smooth(300, 1800, ds)), 0)
top = ds[mm].max()
dome = smooth(0, .8*top, ds+.25*top*fbm(x, z, 2600, 1003, 2))
crest = ridged(x+220*fbm(x, z, 1700, 1011, 2), z, 1500, 1013, 4)
spur = ridged(x*.8-z*.6, x*.6+z*.8, 650, 1019, 3)
pattern = np.clip(.62*crest+.38*spur+.12*fbm(x, z, 1100, 1021, 2), 0, None)
rise = dome**.8*pattern**1.15
scale = (930-np.percentile(env[mm], 50))/np.percentile(rise[mm], 99.7)
mass = np.maximum(env, blur(b, 4))+rise*scale
mass = mass+detail(x, z, mass, 1031)*smooth(0, 260, ds)
mass = np.where(mass > 900, 900+70*np.tanh((mass-900)/70), mass)
mass = np.minimum(mass, np.maximum(approach_cap(x, z), b))
mass = np.where(b < 0, b, np.maximum(mass, np.maximum(np.minimum(b, 900), 6.)))
h[sl] = np.where(mm & ~fixed[sl], mix(b, mass, w[sl]), h[sl])

report["graded shore posts"] = grade(h, src, key)

# ---- 1214p1: keep the summit cluster and two distant landmark peaks.
# Rank independent summits (512 m neighbourhood) rather than individual
# survey posts on the same ridge. Distances are horizontal, descending.
from scipy.ndimage import maximum_filter
sl = window(regions[3], 80)
m = regions[3][sl]
b = h[sl].copy()
peaks = np.argwhere(m & (b >= 400.) & (b == maximum_filter(b, 65)))
top = peaks[np.argmax(b[tuple(peaks.T)])]
order = np.argsort(-np.sum((peaks-top)**2, axis=1), kind='stable')
assert len(peaks) >= 18
keep = peaks[order[[-1,-2,-3,3,14]]]
free = m & (stage[sl] == 0) & (b > 160.) & ~paved[sl]
painted = np.zeros_like(paved)
painted.flat[key] = True
free &= ~painted[sl]
free[tuple(keep.T)] = False
blend = smooth(0., 360., edt(free)*16.)*road_fade[sl]*smooth(160., 500., b)
summit = np.zeros_like(m)
summit[tuple(keep.T)] = True
blend *= smooth(230., 680., edt(~summit)*16.)
# Stable regional variation between a long gentle ridge and a reduced
# vertical range. Never raise a crest or lower a lake bed.
x,z = X[sl],Z[sl]
style = smooth(-.42,.42,noise(x,z,1270,121401))
ridge = blur(b, (19, 9))
reduced = .65*b+.35*blur(b, 28)-.14*np.maximum(b-370., 0)
target = mix(ridge, reduced, style)
h[sl] = mix(b, np.minimum(b, target), .87*blend)
assert np.array_equal(h[sl][summit],b[summit])
report['region 4 peaks / retained X Z H'] = len(peaks), [(int(x[j,i]), int(z[j,i]),round(b[j,i],1)) for j,i in keep]
report['region 4 softened posts'] = int((b-h[sl]>.0625).sum())

# ---- Resort beaches: extend the north-bay profile around sheltered coves.
# Only measure distances to the connected island. A blurred signed distance
# allows the shoreline to cross 16 m grid lines without squared corners.
sl = np.s_[1536-170:1536-48,1536-68:1536+61]
x, z, b = X[sl], Z[sl], h[sl].copy()
masses, _ = label(b > 0)
isle = masses == masses[170-119,68]
assert isle.sum() > 3500
signed = blur((edt(isle)-edt(~isle)-np.where(isle,.5,-.5))*16.,1.05)
def cove(cx, cz, rx, rz):
    return 1.-smooth(.62,1.,np.hypot((x-cx)/rx,(z-cz)/rz))

# Long west strand, inner crescent, and two north-facing beaches.
west = np.maximum(cove(-590,-1580,212,310),cove(-425,-1380,232,208))
lagoon = np.maximum(cove(-50,-1510,163,250),cove(45,-1710,224,125))
north = np.maximum(cove(-296,-2090,173,262),cove(192,-2070,240,126))
zone = np.maximum.reduce([west,lagoon,north])
# Preserve the accepted beach contours. The former building pads and road
# alignment are grading references only, independent of the removed resort.
zone *= smooth(0.,54.,np.maximum(np.abs(x+110)-181,np.abs(z+2276)-161))
for cx,cz in [(-383,-1914),(-383,-1505)]:
    zone *= smooth(0.,43.,np.maximum(np.abs(x-cx)-58,np.abs(z-cz)-36))
points = np.asarray([
    [305., -1890.],
    [244., -1950.],
    [123., -1981.],
    [50., -2055.],
    [-70., -2090.],
    [-176., -2048.],
    [-279., -1942.],
    [-366., -1848.],
    [-486., -1766.],
    [-502., -1663.],
    [-405., -1554.],
    [-287., -1456.],
    [-184., -1476.],
    [-181., -1638.],
    [-128., -1774.],
    [-33., -1840.],
    [116., -1860.],
    [226., -1836.],
    [305., -1890.],
],float)
road = np.full_like(b, np.inf)
for a, c in zip(points,points[1:]):
    dx,dz = c-a
    t = np.clip(((x-a[0])*dx+(z-a[1])*dz)/(dx*dx+dz*dz),0.,1.)
    road = np.minimum(road,np.hypot(x-a[0]-t*dx,z-a[1]-t*dz))
zone *= smooth(36.,87.,road)
# The open sea falls into a deep fjord. Carry a 3% shallow shelf well
# beyond the waterline before easing into the existing bathymetry.
d = signed + 34.*west + 16.*north + 6.*noise(x,z,111.,136)
profile = .03*d + .015*np.maximum(d,0.) + .0011*np.maximum(d-71.,0.)**2
blend = zone*smooth(-194.,-68.,d)*(1.-smooth(74.,144.,d))
h[sl] = mix(b,profile,blend)
assert ((h[sl] > 0) | ~isle | (b <= 1.)).all()
report['resort 0-4m posts before / after'] = [int(((e>0)&(e<4.)&(zone>.5)).sum()) for e in (b,h[sl])]
assert report['resort 0-4m posts before / after'][1] > 2*report['resort 0-4m posts before / after'][0]

# ---- Eastern relief. Retain the high group and the two distant landmarks
# by the same horizontal ranking as region 4. Keep the previously approved
# spur in region 9. Protect all water stages, painted heights and paved land.
east = (X > 0) & (h >= 400.)
sl_e = window(east, 90)
b = h[sl_e].copy()
x,z = X[sl_e],Z[sl_e]
peaks = np.argwhere(east[sl_e] & (b == maximum_filter(b,65)))
top = peaks[np.argmax(b[tuple(peaks.T)])]
order = np.argsort(-np.sum((peaks-top)**2,axis=1),kind='stable')
keep = peaks[order[[-1,-2,-3,3,14]]]
summit = (x==7360.) & (z==2048.)
summit[tuple(keep.T)] = True
free = (x>0.) & (b>200.) & (stage[sl_e]==0.) & ~painted[sl_e] & ~paved[sl_e]
weight = smooth(32.,256.,edt(free)*16.)*smooth(200.,620.,b)*road_fade[sl_e]
weight *= smooth(150.,530.,edt(~summit)*16.)
# Vary the crest width continuously instead of choosing a new profile per
# vertex. Broader smoothing across steep divides, lighter near foothills.
style = smooth(-.42,.42,noise(x,z,1270,139))
broad = mix(blur(b,(13,6)),blur(b,(6,13)),style)
target = .70*broad + .30*blur(b,3.5)
drop = np.clip(b-target,0.,.19*np.maximum(b-200.,0.))
h[sl_e] = b-weight*drop
assert np.all(h[sl_e][summit]==b[summit])
report['east peaks / retained X Z H'] = len(peaks), [(int(x[j,i]),int(z[j,i]),round(b[j,i],1)) for j,i in keep]
report['east softened posts'] = int(np.count_nonzero(b-h[sl_e]>.0625))
east[sl_e] = h[sl_e] != b

# Former south airfield and village. Break up the flat runway and engineered
# quay, retaining the offshore skerries, reefs and both ends of the headland.
south = (X > 2760) & (X < 4592) & (Z > 19040) & (Z < 21920)
sl_s = window(south, 1)
x,z = X[sl_s],Z[sl_s]
b = h[sl_s].copy()
ramp = smooth(2760.,3020.,x)*(1.-smooth(4290.,4592.,x))
ramp *= smooth(19040.,19600.,z)*(1.-smooth(21340.,21920.,z))
ramp *= 1.-smooth(21300.,21400.,z)*(1.-smooth(3870.,3990.,x))
# Follow the old peninsula while varying the shoreline and erosion inland.
offset = 99.*np.sin((z-20500.)*.008) + 61.*fbm(x,z,180,140)
edge = x-3072.+offset
beach = np.minimum(.095*edge, 6.+.012*edge)
land = 10.+7.*fbm(x,z,230,142)+2.4*fbm(x,z,63,144)
land += 23.*np.exp(-((x-3940.-offset*.42)/298.)**2)*(.62+.38*np.cos((z-20010.)*.008))
natural = mix(beach,land,smooth(45.,375.,edge))
natural = mix(natural,b,smooth(4210.,4580.,x)*(1.-smooth(-6.,8.,b)))
h[sl_s] = mix(b,natural,ramp)

# ---- Pack ---------------------------------------------------------------
changed = np.abs(h-src) > .03125
changed.flat[key] |= np.abs(h.flat[key]-src.flat[key]) > 1e-4
assert not changed[-1, :].any() and not changed[:, -1].any()
q = np.rint((h+512)*8)
assert (q[changed] >= 0).all() and (q[changed] < 65535).all()
packed = np.where(changed, q, 65535).astype('<u2')
tiles = packed[:-1, :-1].reshape(96, 32, 96, 32).transpose(0, 2, 1, 3).reshape(-1, 1024)
live = (tiles != 65535).any(axis=1)
out = np.where(live, live.cumsum(), 0).astype('<u2').tobytes()+tiles[live].tobytes()
(root/'studio06.bin').write_bytes(out)
final = np.where(changed, q/8-512, src)
r10 = regions[9] & changed
assert final[r10].max() < 1000., final[r10].max()
print('studio06.bin', len(out), 'bytes, sha256', hashlib.sha256(out).hexdigest()[:16], 'posts', int(changed.sum()), 'tiles', int(live.sum()))
for k, v in report.items():
    print(' ', k, v)
for n in (9, 10, 11):
    r = regions[n-1]
    c = r & changed
    print(f'region {n}: posts {r.sum()} edited {c.sum()} fixed {(r & fixed).sum()} '
          f'old max {src[r].max():.0f} new max {final[r].max():.0f} '
          f'sea before {(src[r] < 0).mean():.3f} after {(final[r] < 0).mean():.3f}')
studio = np.zeros((N, N), bool)
studio.flat[key] = True
stray = changed & ~np.logical_or.reduce(regions[8:11]) & ~studio & ~regions[3] & ~east & ~south
stray[sl] &= blend == 0
assert not stray.any(), int(stray.sum())
print('studio posts max |final-applied|', np.abs(final.flat[key]-value).max().round(4))

# Reproduce Neon's modern survey, including the boundary row outside the
# 96x96 sparse index. Keep full precision so the shoreline agrees at 16 m.
survey = final.astype('<f4')
i = np.arange(440)
j = np.arange(N)[:,None]
t = smooth(0.,190.,440-i)
col = 440+np.rint((440-i)*.42).astype(int)
row = np.clip(np.rint(j+t*(33*np.sin(i*.014)+12*np.sin(.034*i)+8*np.cos(.05*j))).astype(int),0,N-1)
west = survey[row,col]
west[450:2740] = np.maximum(west[450:2740],10)
west = (survey[:,:440]*(1-t)+west*t).astype("<f4")
assert np.isfinite(west).all() and (west[450:2740,:300]>0).all()
west.tofile(root/'west140.f32')
