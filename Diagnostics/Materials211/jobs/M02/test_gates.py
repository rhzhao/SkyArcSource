"""CPU check: every term M02 skips is exactly the value it replaces (FP32 per op).
Random inputs (noise in [0,1], fbm in [0,1.03]) inside each skipped window."""
import math, random, struct
F = lambda x: struct.unpack('f', struct.pack('f', x))[0]
def ss(a, b, x): t = min(max(F(F(x-a)/F(b-a)), 0.), 1.); return F(F(t*t)*F(3.-F(2.*t)))
sat = lambda x: min(max(x, 0.), 1.)
mix = lambda x, y, a: F(x + F(F(y-x)*a))
fract = lambda x: F(x - math.floor(x))
R = random.Random(211); N = 200000; bad = {}
def check(name, ok):
    bad.setdefault(name, 0)
    if not ok: bad[name] += 1
for _ in range(N):
    n = lambda: F(R.random()); fb = F(R.random()*1.03)
    broad, kelp, sand, lace, foamN, lz = fb, n(), n(), n(), F(R.random()*1.03), F(R.uniform(-3, 3))
    t = F(R.uniform(0, 3e4))
    # Sea, ordinary breakers: depth>=17 and dist>=206 -> foam==0.
    depth = F(R.uniform(17., 400.)); dist = F(R.uniform(206., 3e4))
    shallows = F(1.-ss(2., 17., depth))
    front = fract(F(F(F(depth*.57)+F(t*.315))+F(kelp*.44))+F(.74*broad))
    foamline = F(1.-ss(.045, .165, abs(F(F(front-.58)+F(.134*F(lace-.5))))))
    sheet = F(ss(.12, .49, front)*F(1.-ss(.52, .76, front)))
    surf = F(F(1.-ss(.88, 4.33, depth))*F(F(.065+F(foamline*.89))+F(F(sheet*.54)*lace)))
    swash = F(F(F(shallows*ss(.54, .92, sand))*ss(.21, .62, foamN))*.22)
    breaking = F(F(ss(.88, 1.55, F(lz+F(.136*broad)))*ss(.54, .85, foamN))*.62)
    foam = sat(F(swash+F(F(F(surf+F(breaking*F(1.-ss(56., 206., dist))))*ss(.26, .66, foamN))*1.23)))
    check("sea ordinary foam outside depth<17|dist<206", foam == 0.)
    # Sea, coast spray: dist>=620 and not(depth<7.6 & dist<1960) -> foam==0.
    dist2 = F(R.uniform(620., 3e4)); depth2 = F(R.uniform(7.6, 60.)) if dist2 < 1960. else F(R.uniform(-2., 60.))
    cf = F(F(F(ss(1.28, 2.25, F(lz+F(.17*broad)))*ss(.38, .79, foamN))*.55)*F(1.-ss(150., 620., dist2)))
    check("sea coast foam outside window", cf == 0. and not (depth2 < 7.6 and dist2 < 1960.))
    # Sea, far tilt: dist<=150 -> added term 0 and delta unchanged.
    gx = F(R.uniform(-1, 1)); A = F(R.uniform(-1, 1))
    check("sea far tilt dist<=150", F(A + F(F(gx*ss(150., 1200., F(R.uniform(0, 150.))))*.055)) == A)
    # Sea, mirror smudge: glint==0 -> mix(mirror,blur,0)==mirror.
    m, b = n(), n()
    d3 = F(R.choice([R.uniform(0, 160.), R.uniform(8400., 3e4)]))
    glint = F(ss(160., 563., d3)*F(1.-ss(2100., 8400., d3)))
    check("sea smudge glint==0", glint == 0. and mix(m, b, F(.61*glint)) == m)
    # Lake: flow==0 -> braid==its own noise; current==0 so ripples ignore stream.
    st, nb = n(), n(); z = F(R.uniform(0, 6.3))
    check("lake braid flow==0", mix(nb, st, 0.) == nb and mix(nb, 0., 0.) == nb)
    cur = F(F(math.cos(z))*F(2.4+F(5.8*0.)))*0.
    check("lake current flow==0", F(cur*F(st-.5)) == 0. and F(cur*F(0.-.5)) == 0.)
    # Lake: dist>=675 -> ripples==0.
    check("lake ripples dist>=675", F(gx*F(1.-ss(95., 675., F(R.uniform(675., 3e4))))) == 0.)
    # Lake: rapid==0 -> max(foam, 0*...)==foam (foam>=0: .34+.23 sin>0).
    fo = F(F(F(1.-ss(.16, .91, depth))*ss(.46, .81, nb))*F(.34+F(.23*math.sin(R.uniform(-50, 50)))))
    check("lake riffles rapid==0", max(fo, F(F(F(0.*mix(n(), n(), n()))*ss(.38, .74, nb))*n())) == fo)
for k, v in bad.items(): print(f"{k:48s} {N-v}/{N} exact")
assert not any(bad.values())
