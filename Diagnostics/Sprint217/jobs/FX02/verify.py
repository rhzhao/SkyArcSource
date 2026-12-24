"""FX02 host/source gates and mathematical counterexamples. No Metal, Rust or image I/O."""
from collections import Counter, defaultdict
from difflib import unified_diff
from fractions import Fraction as F
from hashlib import sha256
from itertools import product
from math import ceil, floor, sqrt, inf, isfinite
from pathlib import Path
from struct import pack, unpack
from tempfile import mkdtemp
import ast
import json
import re

import patch
import route_cases
from functools import lru_cache
from read_faces import A, D, HERE, D04_HASH, INDEX, sampled_roofs

K = D.parents[1] / "Workspace/SkyArcEngine/bench/render030/LBND/patch.py"
G = A / "graphics"
Q = G / "src/apple"
out = Path(mkdtemp(dir=HERE, prefix="checks-"))
def sha(file):
    return sha256(file.read_bytes()).hexdigest()


def source_tests():
    assert sha(K) == "e8365ec81949159c67d997bb90665a8a120e1b7d005bc245d33dc8bb88dd7bec"
    confirmed = set()
    for expr in ast.parse(K.read_text()).body:
        if isinstance(expr, ast.Assign):
            key = expr.targets[0].id
            if key in ("NEW", "OLD", "KEYS", "REL", "MARK"):
                assert ast.literal_eval(expr.value) == getattr(patch, key)
                confirmed.add(key)
    assert confirmed == {"NEW", "OLD", "KEYS", "REL", "MARK"}
    source = A / patch.REL
    raw = source.read_bytes()
    assert sha(source) == patch.SHA_IN
    copy = out / "copy"
    file = copy / patch.REL
    file.parent.mkdir(parents=True)
    keep = copy / "sentinel"
    keep.write_bytes(b"other files must stay untouched")

    def reject(root, reason, *args):
        try:
            patch.apply(root, *args)
        except ValueError as exc:
            assert reason in str(exc)
        else:
            raise AssertionError("failed to reject " + reason)

    file.write_bytes(raw + b"\n")
    reject(copy, "digest")
    file.write_bytes(raw)
    reject(copy, "unknown", "arbitrary-key")
    for how in ("symbolic", "hard"):
        other = out / how / patch.REL
        other.parent.mkdir(parents=True)
        target = out / (how + ".original")
        target.write_bytes(raw)
        if how == "symbolic":
            other.symlink_to(target)
        else:
            import os
            os.link(target, other)
        reject(out / how, "private regular copy")
        assert target.read_bytes() == raw
    result = patch.apply(copy)
    reject(copy, "already applied")
    updated = file.read_text()
    assert updated.count(patch.MARK) == 1
    assert updated.replace(patch.NEW, patch.OLD).encode() == source.read_bytes() == raw
    assert keep.read_bytes() == b"other files must stay untouched"
    assert result == {patch.REL: (patch.SHA_IN, sha(file))}
    assert patch.NEW.count("old[i] =") == 1
    assert 'if enabled {\n                            old[i] = next;' in patch.NEW
    assert "if enabled || audit {" in patch.NEW
    assert all(patch.NEW.count('"' + key + '"') == 1
               for key in ("SKYARC_LBND", "SKYARC_LBND_AUDIT"))
    assert 'Some(std::ffi::OsStr::new("1"))' in patch.NEW
    (out / "patch.diff").write_text("".join(unified_diff(
        raw.decode().splitlines(True), updated.splitlines(True), "a/" + patch.REL,
        "b/" + patch.REL)))
    consumers = {
        G / "native_shaders.rs": ['let packed=select(limits>>12u,limits&4095u,g.sun.w>.5);',
                                  '("g.sun.w", "0.24f", 35)', '("g.climate.x", "0.0f", 40)',
                                  '("g.atmosphere.x", "0.0f", 7)'],
        G / "shaders/sun.wgsl": ['if p.y>=f32(packed)-8.', 'let limit=1150.;',
                                 'city_query(p+vec3f(0.,.12,0.),g.sun.xyz,limit,true)'],
        Q / "lighting.wgsl": ['nativeAny(p,ray,limit,.58)', 'nativeHit(p,ray,limit,.58)',
                              'if first.x<=.84*limit'],
        Q / "intersection.metal": ['r.direction = rayVector;', 'r.min_distance = rayBias;'],
        Q / "frame.rs": ['sun: sun.extend(look.intensity).to_array()'],
        Q / "scene.rs": ['b.sun_bounds(&mut blocks);', '.finish_fleet(d, q, &gate,'],
        Q / "trace.rs": ['pub fn bind_for(', 'pub fn sizes_for(', 'fn vehicle(',
                         'pub fn finish_fleet(', 'let guard = x.min(z).min(N - 1 - x).min(N - 1 - z) < 20;'],
        Q / "route/nora.rs": ['[150, 264, 429, 504]', '[3123., 207., -3300.]'],
        G / "src/world/kovik.rs": ['district!("atlas152", "04")'],
    }
    for f, anchors in consumers.items():
        for anchor in anchors:
            assert anchor in f.read_text(), (f, anchor)
    (out / "inputs.json").write_text(json.dumps(
        {str(f): sha(f) for f in [*consumers, G / "src/world/lighting/period.rs",
                                  Q / "route.rs", K, INDEX, HERE / "patch.py",
                                  HERE / "read_faces.py", HERE / "verify.py", HERE / "route_cases.py"]}, indent=2))
    print("audit directory", out)
    print("port", result, "identical Rust insertion; digest drift, links, bad key, reapply rejected")


def f32(x):
    return unpack("<f", pack("<f", x))[0]


def preset(key):
    text = (G / "src/world/lighting/period.rs").read_text()
    values = re.search(r"const " + key + r".*?= \[(.*?)\];", text).group(1)
    x, y, z = (f32(float(c)) for c in values.split(","))
    inv = f32(1. / f32(sqrt(f32(f32(f32(x*x) + f32(y*y)) + f32(z*z)))))
    return tuple(f32(c * inv) for c in (x, y, z))


def slab(q, d):
    center = (-q if d < 0 else q) * 64
    hi = center + 65
    if hi < 0:
        return 1, 0
    v = int(abs(d) * 4096)
    lo_t = max(0, center - 65) * 4096 // (v + 1)
    hi_t = min(1152, (hi * 4096 + v - 2) // (v - 1)) if v > 1 else 1152
    return lo_t, hi_t


@lru_cache(maxsize=8)
def stencil(d):
    if not all(map(isfinite, d)) or d[1] <= 0 or max(map(abs, d)) > 1:
        return None
    rise = max(0, int(d[1] * 4096) - 1)
    entries = {}
    for x, z in product(range(-20, 21), repeat=2):
        a, b = slab(x, d[0])
        c, e = slab(z, d[2])
        if max(a, c) <= min(b, e):
            entries[x, z] = max(a, c) * rise // 4096
    return entries


def continuous(d):
    # Independent signed rational solution for the complete expanded distance interval.
    def axis(v, q):
        lower, upper = 64*q - 65, 64*q + 65
        if not v:
            return (0, 1152) if lower <= 0 <= upper else (1, 0)
        return sorted((lower / F(v), upper / F(v)))
    tests = range(-22, 23)
    xx = {q: axis(d[0], q) for q in tests}
    zz = {q: axis(d[2], q) for q in tests}
    result = {}
    for (x, (a, b)), (z, (c, e)) in product(xx.items(), zz.items()):
        t = max(0, a, c)
        if t <= min(1152, b, e):
            result[x, z] = t * F(d[1])
    return result


def cell(x):
    return floor(f32(f32(x) + 24576.) / 64.)


def internal(q):
    return min(q) >= 20 and max(q) < 748


def covers(grid, p):
    q = cell(p[0]), cell(p[2])
    return p[1] < (grid.get(q, 0) if internal(q) else 4095) - 8


def raster(triangles):
    tops = {}
    for tri in triangles:
        (xx, yy, zz) = zip(*tri)
        def cells(axis):
            return range(max(0, cell(min(axis) - .125)), min(767, cell(max(axis) + .125)) + 1)
        for q in product(cells(xx), cells(zz)):
            tops[q] = max(tops.get(q, -inf), f32(max(yy) + .125))
    return tops


def projected(tops, d):
    old = defaultdict(int)
    def nearest(x):
        return floor(x + .5) if x >= 0 else ceil(x - .5)
    for (x, z), top in tops.items():
        if top <= -8:
            continue
        for step in range(19):
            h = f32(f32(top + 8.) - f32(d[1] * max(0., (step - .5) * 64.)))
            if h <= 0:
                break
            a = x - nearest(f32(step * d[0]))
            b = z - nearest(f32(step * d[2]))
            for q in product(range(a-1, a+2), range(b-1, b+2)):
                if internal(q):
                    old[q] = max(old[q], min(4095, ceil(h)))
    entries = stencil(d)
    if entries is None or any(v > 32768 or v != v for v in tops.values()):
        return old, old
    raw = defaultdict(int)
    for (x, z), top in tops.items():
        if top <= -8:
            continue
        for (i, j), rise in entries.items():
            q = x - i, z - j
            h = ceil(top) + 9 - rise
            if h > 0 and internal(q):
                raw[q] = max(raw[q], min(h, 4095))
    new = {q: min(h, raw.get(q, 0)) for q, h in old.items()}
    return dict(old), new


# Integer Möller–Trumbore on FP32 vertices, directions, origin and ray limits.
# Binary inputs have exact scaled integers for these fixtures. Both faces count.
UNIT = 1 << 55
def scaled(v):
    w = tuple(x * UNIT for x in v)
    assert all(t == int(t) for t in w)
    return tuple(map(int, w))


def sub(a, b):
    return a[0]-b[0], a[1]-b[1], a[2]-b[2]


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def dot(a, b):
    return a[0]*b[0] + a[1]*b[1] + a[2]*b[2]


def brute_force(triangles, direction):
    d = scaled(direction)
    data = []
    for tri in triangles:
        a, b, c = map(scaled, tri)
        e1, e2 = sub(b, a), sub(c, a)
        pv = cross(d, e2)
        det = dot(e1, pv)
        assert det != 0
        data.append((a, e1, e2, pv, abs(det), 1 if det > 0 else -1))
    ray_min = int(f32(.58) * UNIT)

    def closest(p):
        o = scaled((p[0], f32(p[1] + f32(.12)), p[2]))
        tnear = None
        for a, e1, e2, pv, det, sign in data:
            v0 = sub(o, a)
            u = sign * dot(v0, pv)
            if not 0 <= u <= det:
                continue
            q = cross(v0, e1)
            v = sign * dot(d, q)
            if v < 0 or u + v > det:
                continue
            t = sign * dot(e2, q)
            if ray_min * det <= t * UNIT and t <= 1150 * det:
                exact = F(t, det)
                if tnear is None or exact < tnear:
                    tnear = exact
        return tnear
    return closest


def targeted(tri, d, t):
    h = [sum(axis) / 3. for axis in zip(*tri)]
    return tuple(f32(c - t * r - (f32(.12) if j == 1 else 0.))
                 for j, (c, r) in enumerate(zip(h, d)))


def validate_decreased(tops, d, old, new):
    # Falsify if any point, even at exactly the new cutoff, could still see
    # a hit anywhere in the padded caster cells. No assumption on A's accuracy.
    assert old.keys() == new.keys() and all(new[q] <= b for q, b in old.items())
    changed = {q for q in old if new[q] < old[q]}
    table = continuous(d)
    gaps = []
    for (rx, rz) in changed:
        for (x, z), top in tops.items():
            rise = table.get((x-rx, z-rz))
            if rise is not None:
                gap = new[rx, rz] - 8 - (F(top) - rise)
                assert gap > 0, (rx, rz, x, z, gap)
                gaps.append(gap)
    return changed, len(gaps), float(min(gaps)) if gaps else None


def probe_district(tag, d, swapped, roofs, triangles):
    tops = raster(triangles)
    old, new = projected(tops, d)
    wrong_channel = projected(tops, swapped)[1]
    altered, n, min_gap = validate_decreased(tops, d, old, new)
    assert altered
    oracle = brute_force(triangles, d)
    counts = Counter()
    examples = {}
    def probe(p, source):
        counts["rays"] += 1
        t = oracle(p)
        hit = t is not None
        a, b = covers(old, p), covers(new, p)
        assert not b or a
        assert not hit or b, (tag, p, t, source)
        counts["A_kept"] += a
        counts["FX02_kept"] += b
        counts["new_skips"] += a and not b
        counts["true_hits"] += hit
        counts["new_false_skips"] += hit and a and not b
        if hit:
            counts["outer_hits"] += t > 966
            counts["hits_y_at_least_minus8"] += p[1] >= -8
            for name, wrong in (("wrong_channel", wrong_channel), ("stale_empty", {})):
                if not covers(wrong, p):
                    counts["control_" + name] += 1
                    examples.setdefault(name, {"p": p, "t_near": float(t), "target": source})
    for i, tri in enumerate(triangles):
        for t in (.579, .581, 2., 31.999, 32., 32.001, 63.999, 64., 64.001, 95.999,
                  96., 96.001, 160., 256., 500., 900., 965.95, 966., 966.05,
                  1000., 1100., 1149.95, 1150., 1150.05):
            p = targeted(tri, d, t)
            probe(p, list(roofs)[i//2])
    counts["directed_rays"] = counts["rays"]
    for x, z in sorted(altered):
        heights = (new[x, z]-8., (new[x, z]+old[x, z])/2.-8., old[x, z]-8.-.015625)
        for index, (xfrac, zfrac) in enumerate(((.0078125, .0078125), (32., 32.), (63.9921875, 63.9921875))):
            p = (x*64.-24576.+xfrac, heights[index], z*64.-24576.+zfrac)
            assert covers(old, p) and not covers(new, p)
            probe(p, "lowered")
    assert counts["new_skips"] > 0 and counts["true_hits"] > 0 and counts["control_wrong_channel"] > 0
    print(tag, "D04 independent interval proof", len(tops), "occupied cells,",
          len(altered), "lowered cells,", n, "feasible lowered pairs, min gap m", min_gap)
    print(tag, "D04 exact", dict(counts))
    return {"counts": dict(counts), "examples": examples, "min_gap_m": min_gap,
            "lowered": len(altered), "feasible_lowered_pairs": n}


def negative_controls(d, roofs, triangles):
    single = triangles[list(roofs).index("E074") * 2]
    p = targeted(single, d, 2.)
    actual = brute_force([single], d)(p)
    top = roofs["E074"][-1]
    wrong_tri = tuple((x, f32(top), z) for x, _, z in single)
    wrong = projected(raster([wrong_tri]), d)[1]
    actual_bounds = projected(raster([single]), d)[1]
    assert actual is not None and not covers(wrong, p) and covers(actual_bounds, p)
    print("D04 E074 proxy-only control fails", p, "true hit", float(actual),
          "proxy", top, "peak", max(v[1] for v in single))
    moved = tuple((x + 256., y, z) for x, y, z in single)
    states = [[], [single], [moved], [], [moved], []]
    pm = targeted(moved, d, 2.)
    summary = []
    for tris in states:
        _, bound = projected(raster(tris), d)
        force = brute_force(tris, d)
        hits = [force(o) is not None for o in (p, pm)]
        kept = [covers(bound, o) for o in (p, pm)]
        assert all(not h or k for h, k in zip(hits, kept))
        summary.append((hits, kept))
    assert summary[0] == summary[3] == summary[5] and summary[2] == summary[4]
    assert not covers(actual_bounds, pm) and summary[2][0][1]
    print("insert/move/delete/undo/delete (hits, kept)", summary)
    tall = tuple((x, f32(y + 4000.), z) for x, y, z in single)
    high = targeted(tall, d, 2.)
    a, b = projected(raster([tall]), d)
    assert high[1] > 4087 and brute_force([tall], d)(high) is not None
    assert not covers(a, high) and not covers(b, high)
    print("existing 12-bit saturation limit control: simulated hit outside vertical range", high,
          "both A and FX02 reject; no new skip")


def edges_and_precision(suns):
    stress = [(0., 1., 0.), (1., f32(.00001), 0.), (0., .125, -1.)]
    stress += [(f32(i / 4096.), f32(.125), f32((1-i) / 4096.))
               for i in (1, 2, 3, 120, 2048, 4095, 4096)]
    for name, d in suns.items():
        ref = continuous(d)
        tab = stencil(d)
        print(name, "simulated FP32 sun", d, "exact/kept", len(ref), len(tab))
        # Perturb the host normalization by one binary32 ULP independently per axis.
        def ulp(v, delta):
            bits = unpack("<I", pack("<f", v))[0] + delta
            return unpack("<f", pack("<I", bits))[0]
        stress.extend(tuple(ulp(v, step) for v, step in zip(d, changes))
                      for changes in product((-1, 0, 1), repeat=3))
        for x, z in ((-24575., -23296.), (-23296., 23295.99), (64., 0.),
                     (-64.001, -23296.01), (23296., 23296.), (24575., 24575.)):
            tri = ((f32(x), 205., f32(z)), (f32(x+1.), 205., f32(z)), (f32(x), 205., f32(z+1.)))
            a, b = projected(raster([tri]), d)
            for t in (.581, 31.999, 32., 32.001, 966., 1149.95):
                p = targeted(tri, d, t)
                if max(abs(p[0]), abs(p[2])) < 24576:
                    assert covers(a, p) and covers(b, p)
        bad = {(384, 384): 32769., (427, 389): 17.}
        a, b = projected(bad, d)
        assert a == b
    for d in stress:
        entries = stencil(d)
        for q, rise in continuous(d).items():
            assert q in entries and entries[q] <= rise, (d, q, rise)
    for d in ((0., 0., -1.), (0., -1., 0.), (0., 1.01, 0.), (inf, .25, -1.),
              (float("nan"), .25, 0.)):
        assert stencil(d) is None
    print("closed rational checks", len(stress), "directions x 2025 relative cells, 0 missed/overstated")
    pairs = 0
    for lo, hi in product(range(4096), (0, 1, 7, 8, 9, 2047, 4094, 4095)):
        for a, b in ((lo, hi), (hi, lo)):
            packed = int(f32(a | (b << 12)))
            assert packed & 4095 == a and packed >> 12 == b
            pairs += 1
    last = f32(24576. - 2.**-9)
    assert last < 24576. and cell(last) == 768
    print("pack/extract", pairs, "boundary pairs; pre-existing positive edge", last,
          "-> 768; guard data or record after the grid unchanged")


if __name__ == "__main__":
    source_tests()
    suns = {"dusk": preset("LOW_SUN"), "day": preset("DAY_SUN")}
    edges_and_precision(suns)
    roofs = sampled_roofs()
    tris = []
    for name, (index, detail, material, vertices, proxy) in roofs.items():
        assert detail == 0 and material == 33 and len(vertices) == 4
        tris.extend((vertices[:3], (vertices[0], vertices[2], vertices[3])))
    print("stock D04", D04_HASH, len(roofs), "faces", len(tris), "triangles")
    report = {"sha256": D04_HASH, "faces": {k: v[0] for k, v in roofs.items()}}
    for tag, d in suns.items():
        report[tag] = probe_district(tag, d, suns["day" if tag == "dusk" else "dusk"], roofs, tris)
    negative_controls(suns["dusk"], roofs, tris)
    report["synthetic_chase"] = route_cases.cases(
        Q, tris[list(roofs).index("E074") * 2], suns, f32, brute_force, projected, raster, covers)
    (out / "cases.json").write_text(json.dumps(report, indent=2))
    print("PASS Python model and isolated host port only. No Rust/Metal run, timing, or visual acceptance.")
