"""FGL self-test: static checks on the five RT translations + CPU decision model.

    cd /Volumes/SkyArcStorage/Diagnostics/Sprint217/jobs/FGL
    TMPDIR="$PWD" python3 -B selftest.py

Reads D/stock/proof/M03stable (read only). Writes static.log and variants/
next to this file. No compiler, GPU or device. The decision model is not MSL.
"""
import hashlib
import importlib.util
import itertools
import pathlib
import re
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
B = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/Sprint217/stock/proof/M03stable")
K = pathlib.Path("/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030/FGL/patch.py")
RT = ["hardware", "daylight", "clear_dusk", "nocturnal", "night"]

spec = importlib.util.spec_from_file_location("fgl_patch", K)
patch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patch)

LOG = []
FAIL = []


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def check(name, ok, detail=""):
    LOG.append("%s %s%s" % ("PASS" if ok else "FAIL", name, (" | " + detail) if detail else ""))
    if not ok:
        FAIL.append(name)


def rejects(fn):
    try:
        fn()
    except (ValueError, TypeError):
        return True
    return False


def functions(text):
    """Top-level chunks keyed by the first line of each definition."""
    out = {}
    for chunk in re.split(r"\n(?=\S[^\n]*\(\n)", text):
        head = chunk.split("\n", 1)[0]
        out.setdefault(head, []).append(chunk)
    return out


def changed(a, b):
    fa, fb = functions(a), functions(b)
    return sorted(k for k in set(fa) | set(fb) if fa.get(k) != fb.get(k))


COUNTS = ["tracer.intersect(", "opaque.intersect(", "intersection_query<triangle_data>",
          "accept_any_intersection(true)", "g.sun.w", "g.climate.x", "g.atmosphere.x",
          ".sample(", ".read(", "city_query(", "sky_from(", "flying(",
          "noinline", "query.next()"]


def static():
    before = {p.name: sha(p.read_text()) for p in B.glob("*.metal")}
    src = {n: (B / (n + ".metal")).read_text() for n in RT + ["apple", "post"]}
    out = {}
    (HERE / "variants").mkdir(exist_ok=True)
    for n in RT:
        s = src[n]
        for key in patch.KEYS:
            t = patch.apply(s, key)
            out[n, key] = t
            tag = "%s.%s" % (n, key)
            LOG.append("SHA %s %s -> %s  %s" % (tag, sha(s), sha(t), B / (n + ".metal")))
            (HERE / "variants" / (tag + ".metal")).write_text(t)
            check(tag + " differs from input", t != s)
            check(tag + " second apply rejected", rejects(lambda: patch.apply(t, key))
                  and rejects(lambda: patch.apply(t, "lazy")))
            for c in COUNTS:
                check("%s count %s = %d" % (tag, c, s.count(c)), s.count(c) == t.count(c))
            check(tag + " pipeline.rs literals", "forced_opacity::non_opaque" in t
                  and "distance == closest && candidate < index" in t
                  and "commit_triangle_intersection(" not in t
                  and "flight_hit(" not in t and "relief_hit(" not in t)
            want = ["Bounce scene_ray("]
            if key == "early":
                want += ["__attribute__((noinline)) FGLProbe reflectedHitFGL(",
                         "__attribute__((noinline)) metal::float2 reflectedHit(",
                         "metal::float2 reflectedHit("]
            got = changed(s, t)
            # the struct/prototype preamble rides on the chunk before reflectedHit
            got = [g for g in got if g not in ("metal::float2 nativeHit(", "metal::float2 reliefHit(")]
            pre_ok = True
            if key == "early":
                # struct + prototype sit between nativeHit and reflectedHit;
                # both neighbours keep their original bodies.
                fs, ft = functions(s), functions(t)
                pre_ok = (ft["metal::float2 nativeHit("][0].startswith(fs["metal::float2 nativeHit("][0])
                          and len(ft["metal::float2 reliefHit("]) == 2
                          and ft["metal::float2 reliefHit("][0].rstrip().endswith(");")
                          and ft["metal::float2 reliefHit("][1] == fs["metal::float2 reliefHit("][0])
            check(tag + " only expected functions change", got == sorted(want) and pre_ok, repr(got))
            check(tag + " braces balanced", t.count("{") - s.count("{") == t.count("}") - s.count("}"))
            check(tag + " water arm keeps original text",
                  patch._indent(patch.SCENE_OLD) in t and t.count("if (water_1) {") == 1)
            calls = {"building_light(": 3, "terrainReturn(": 3 if key == "lazy" else 4,
                     "reliefHit(": (3 if key == "lazy" else 5),
                     "city_ray(": s.count("city_ray(") + (1 if key == "lazy" else 0),
                     "surface_hit(": s.count("surface_hit(") + (0 if key == "lazy" else 1),
                     "material(": s.count("material(") + (0 if key == "lazy" else 1)}
            for c, nwant in calls.items():
                check("%s %s occurrences %d" % (tag, c, nwant), t.count(c) == nwant, str(t.count(c)))
            # exact inverse restores B
            if key == "lazy":
                back = t.replace(patch.SCENE_LAZY, patch.SCENE_OLD)
            else:
                back = (t.replace(patch.SCENE_EARLY, patch.SCENE_OLD)
                        .replace(patch.HIT_TAIL_NEW, patch.HIT_TAIL)
                        .replace(patch.HIT_NONE_NEW, patch.HIT_NONE)
                        .replace(patch.HIT_HEAD_NEW, patch.HIT_HEAD))
            check(tag + " inverse restores input bytes", back == s)
        check(n + " drifted input rejected", rejects(lambda: patch.apply(s + "\n")))
        check(n + " unknown key rejected", rejects(lambda: patch.apply(s, "both")))
    for n in ["apple", "post"]:
        check(n + " returned unchanged", all(patch.apply(src[n], k) is src[n] for k in patch.KEYS))
    for key in patch.KEYS:
        rel = out["clear_dusk", key] == (out["daylight", key].replace("g.sun.w", "0.24f")
                                         .replace("g.climate.x", "0.0f").replace("g.atmosphere.x", "0.0f"))
        check("clear == daylight.replace(...) after " + key, rel)
        five = [out[n, key] for n in RT]
        check("five libraries stay pairwise distinct after " + key, len(set(five)) == 5)
    after = {p.name: sha(p.read_text()) for p in B.glob("*.metal")}
    check("D/stock/proof/M03stable untouched", before == after)
    sums = dict(reversed(l.split()) for l in (B / "SHA256SUMS").read_text().splitlines() if l.strip())
    check("inputs match SHA256SUMS", all(sums[k] == v for k, v in before.items() if k in sums))


# ---------------------------------------------------------------------------
# Decision model. Distances are float32. A ray query is an exact closest hit
# over the modelled candidate set inside [tmin, tmax]; that exactness for the
# terrain structure is assumption A1 of the report. `jitter` breaks it.
f32 = np.float32


class World:
    def __init__(self, city, relief, sloppy, jitter=0.0):
        self.city = [(f32(d), i, v) for d, i, v in city]   # distance, index, material valid
        self.relief = [f32(d) for d in relief]
        self.sloppy = sloppy       # first pass may return the far face of a near-coplanar pair
        self.jitter = jitter
        self.rays = []

    def first(self, bound):
        self.rays.append("city1")
        tmax = max(f32(bound), f32(0.11) + f32(0.001))
        c = [(d, i) for d, i, _ in self.city if f32(0.11) <= d <= tmax]
        if not c:
            return None, tmax
        dmin = min(d for d, _ in c)
        near = [(d, i) for d, i in c if d <= dmin + f32(0.002)] if self.sloppy else [(d, i) for d, i in c if d == dmin]
        return max(near, key=lambda x: (x[0], x[1])), tmax

    def second(self, hit, tmax):
        self.rays.append("city2")
        d1, i1 = hit
        lo = max(f32(0.11), d1 - f32(0.002))
        hi = min(tmax, d1 + f32(0.002))
        closest, index = d1, i1
        for d, i, _ in self.city:
            if lo <= d <= hi and (d < closest or (d == closest and i < index)):
                closest, index = d, i
        return closest, index

    def valid(self, index):
        return next(v for _, i, v in self.city if i == index)

    def relief_hit(self, bound):
        self.rays.append("relief")
        tmax = max(f32(bound), f32(6.0) + f32(0.001))
        c = [d for d in self.relief if f32(6.0) <= d <= tmax]
        if not c:
            return f32(bound), -1.0
        d = min(c)
        if self.jitter:
            d = f32(d + f32(self.jitter) * (tmax - d))
        return d, 1.0


def reach_limit(h0, reach):
    return min(f32(reach), f32(h0))


def original(w, h0, reach, ry):
    hit = ("air", f32(h0), None)
    shaded = []
    limit = reach_limit(h0, reach)
    h, tmax = w.first(limit)
    d = limit
    idx = None
    if h is not None:
        d2, idx = w.second(h, tmax)
        if w.valid(idx):
            d = d2
    if d < limit:
        shaded.append(("building_light", d, idx))
        hit = ("city", d, idx)
    if ry <= 0.78 and hit[1] > f32(6.0):
        t, y = w.relief_hit(hit[1])
        if y >= 0.0:
            shaded.append(("terrainReturn", t, None))
            hit = ("land", t, None)
    return hit, shaded


def lazy(w, h0, reach, ry):
    hit = ("air", f32(h0), None)
    shaded = []
    pending = None
    limit = reach_limit(h0, reach)
    h, tmax = w.first(limit)
    d = limit
    idx = None
    if h is not None:
        d2, idx = w.second(h, tmax)
        if w.valid(idx):
            d = d2
    if d < limit:
        pending = (d, idx)
        hit = ("city", d, idx)
    if ry <= 0.78 and hit[1] > f32(6.0):
        t, y = w.relief_hit(hit[1])
        if y >= 0.0:
            shaded.append(("terrainReturn", t, None))
            hit = ("land", t, None)
            pending = None
    if pending:
        shaded.append(("building_light",) + pending)
    return hit, shaded


def early(w, h0, reach, ry, margin=0.004):
    hit = ("air", f32(h0), None)
    shaded = []
    limit = reach_limit(h0, reach)
    h, tmax = w.first(limit)
    state, first, probe = 0, f32(0), (f32(0), -1.0)
    city = (limit, None)
    if h is not None:
        d1 = h[0]
        decided = False
        if ry <= 0.78 and d1 > f32(6.01):
            first = d1
            probe = w.relief_hit(d1)
            state = 1
            if probe[1] >= 0.0 and probe[0] < d1 - f32(margin):
                state = 2
                decided = True
        if not decided:
            city = w.second(h, tmax)
    if state == 2:
        shaded.append(("terrainReturn", probe[0], None))
        return ("land", probe[0], None), shaded
    pending = None
    d = limit
    if city[1] is not None and w.valid(city[1]):
        d = city[0]
    if d < limit:
        pending = (d, city[1])
        hit = ("city", d, city[1])
    if ry <= 0.78 and hit[1] > f32(6.0):
        if pending and state == 1 and hit[1] == first:
            t, y = probe
        else:
            t, y = w.relief_hit(hit[1])
        if y >= 0.0:
            shaded.append(("terrainReturn", t, None))
            hit = ("land", t, None)
            pending = None
    if pending:
        shaded.append(("building_light",) + pending)
    return hit, shaded


def model():
    cities = [[], [(5.9, 4, True)], [(6.0, 4, True)], [(6.005, 4, True)], [(6.01, 4, True)],
              [(6.0125, 4, True)], [(7.0, 4, True)], [(7.0, 4, False)],
              [(7.0, 9, True), (7.0, 4, True)], [(7.0, 9, True), (7.0, 4, False)],
              [(7.0, 9, False), (6.9985, 4, True)], [(7.0, 9, True), (6.9985, 4, False)],
              [(7.0, 9, True), (6.9985, 4, True), (300.0, 2, True)],
              [(300.0, 2, True)], [(300.0, 2, False)], [(400.0, 2, True)], [(499.9999, 2, True)],
              [(500.0, 2, True)], [(500.0, 3, True), (499.9985, 2, True)], [(900.0, 2, True)],
              [(0.1105, 2, True)], [(0.111, 2, True), (0.1125, 1, True)]]
    reliefs = [[], [6.0], [6.004], [6.5], [6.9955], [6.9965], [6.9975], [6.999], [7.0], [7.003],
               [100.0], [299.99], [299.9965], [300.0], [399.0], [450.0], [2000.0], [6.5, 2000.0]]
    n = same_lazy = same_early = 0
    stats = {"orig_shade": 0, "orig_dead": 0, "lazy_shade": 0, "early_city2": 0, "orig_city2": 0,
             "orig_rays": 0, "early_rays": 0, "early_extra_relief": 0, "state2": 0}
    bad = []
    for city, relief, h0, reach, ry, sloppy in itertools.product(
            cities, reliefs, [12600.0, 400.0, 7.0005, 5.0], [500.0, 1100.0], [0.5, 0.78, 0.79, -0.6],
            [False, True]):
        res = []
        for fn in (original, lazy, early):
            w = World(city, relief, sloppy)
            hit, shaded = fn(w, h0, reach, ry)
            res.append((hit, shaded, list(w.rays)))
        n += 1
        o, l, e = res
        live_o = [s for s in o[1] if (s[0] == "terrainReturn") == (o[0][0] == "land")][-1:] if o[1] else []
        ok_l = l[0] == o[0] and l[1] == live_o and l[2] == o[2]
        ok_e = e[0] == o[0] and e[1] == live_o
        same_lazy += ok_l
        same_early += ok_e
        if not (ok_l and ok_e) and len(bad) < 5:
            bad.append((city, relief, h0, reach, ry, sloppy, o, l, e))
        stats["orig_shade"] += sum(s[0] == "building_light" for s in o[1])
        stats["orig_dead"] += len(o[1]) - len(live_o)
        stats["lazy_shade"] += sum(s[0] == "building_light" for s in l[1])
        stats["orig_city2"] += o[2].count("city2")
        stats["early_city2"] += e[2].count("city2")
        stats["orig_rays"] += len(o[2])
        stats["early_rays"] += len(e[2])
        stats["early_extra_relief"] += max(0, e[2].count("relief") - o[2].count("relief"))
        stats["state2"] += ("city2" not in e[2] and "city1" in e[2] and e[0][0] == "land"
                            and o[2].count("city2") == 1)
    check("model lazy == original (winner, distance, index, live shading, ray list) %d/%d" % (same_lazy, n),
          same_lazy == n, repr(bad[:1]))
    check("model early == original (winner, distance, index, live shading) %d/%d" % (same_early, n),
          same_early == n, repr(bad[:1]))
    LOG.append("INFO synthetic grid only, not a scene estimate: " + repr(stats))

    # Counterexample 1: no margin. The first pass returns the far face of a near
    # coplanar pair (7.0), the real surface is 6.9985, terrain lies between.
    args = ([(7.0, 9, True), (6.9985, 4, True)], [6.999], True)
    o = original(World(*args), 12600.0, 500.0, 0.5)
    e0 = early(World(*args), 12600.0, 500.0, 0.5, margin=0.0)
    e4 = early(World(*args), 12600.0, 500.0, 0.5)
    check("counterexample margin=0 picks terrain over the nearer building", o[0][0] == "city" and e0[0][0] == "land",
          "original %r, margin0 %r" % (o[0], e0[0]))
    check("4 mm margin keeps the building there", e4[0] == o[0] and e4[1] == o[1])
    # Counterexample 2: A1 false (terrain distance depends on tmax). Only the
    # early key is exposed, and only when the coplanar pass changes the bound.
    args = ([(300.0, 9, True), (299.9985, 4, True)], [100.0], True)
    o = original(World(*args, jitter=0.5), 12600.0, 500.0, 0.5)
    l = lazy(World(*args, jitter=0.5), 12600.0, 500.0, 0.5)
    e = early(World(*args, jitter=0.5), 12600.0, 500.0, 0.5)
    check("A1 violated: lazy still identical", l[0] == o[0])
    check("A1 violated: early terrain distance differs (documented risk)", e[0] != o[0] and e[0][0] == "land",
          "original %r, early %r" % (o[0], e[0]))
    args = ([(300.0, 9, True)], [100.0], False)
    o = original(World(*args, jitter=0.5), 12600.0, 500.0, 0.5)
    e = early(World(*args, jitter=0.5), 12600.0, 500.0, 0.5)
    check("A1 violated but coplanar pass keeps d1: early identical (same query)", e[0] == o[0])


static()
model()
LOG.append("%d checks, %d failed" % (sum(l.startswith(("PASS", "FAIL")) for l in LOG), len(FAIL)))
(HERE / "static.log").write_text("\n".join(LOG) + "\n")
print(LOG[-1])
for l in LOG:
    if l.startswith(("FAIL", "INFO")):
        print(l[:1500])
sys.exit(1 if FAIL else 0)
