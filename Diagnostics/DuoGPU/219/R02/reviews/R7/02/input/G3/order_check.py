"""G3 R7. Inspect frozen A text and synthetic returned hits only. No renderer or install path."""
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path
import re
import struct
import zipfile

ROOT = Path(__file__).resolve().parent
ARCHIVE = "a991f4a17eec0732ef2b0f99884a3e0fb9ffe9ca57fbcc65b83f843e1b453240"
A1 = "03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513"
SCENE = ("hardware", "daylight", "clear_dusk", "nocturnal", "night")
RESOLVER = "ef822e7100e81d48a28b641d2129e67b34ca10c60a7939f6116cc8a08808369c"
TIE = "distance < closest || (distance == closest && candidate < index)"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def ordered(src, name, tokens):
    # Deliberately limited to these exact, digest-pinned Naga sources.
    matches = list(re.finditer(r"^\S[^\n]*? " + name + r"\(\n.*?^\}", src, re.M | re.S))
    require(len(matches) == 1, name)
    m = matches[0]
    block = re.sub(r"//[^\n]*|/\*.*?\*/", "", m[0], flags=re.S)
    pos = 0
    for token in tokens:
        offset = block.find(token, pos)
        require(offset >= 0, name + " missing/out-of-order " + token)
        pos = offset + len(token)
    if name == "reflectedHit":
        require(block.count("return ") == 2 and "commit" not in block and
                block.count("query.next()") == 1, "early exit or query commit")
        require(digest(m[0].encode()) == RESOLVER, "unexpected frozen resolver text")
    return src.count("\n", 0, m.start()) + 1, m[0]


def inspect(src):
    checks = {
        "airHit": ("r.min_distance = rayBias;", "metal::max(rayBound, rayBias + 0.001f)", "tracer.intersect(r, nativeVehicle)"),
        "air_intersection": ("float start_1 = metal::max(0.0, center_4 - 15.0);",
                             "best_1.d) - start_1", "span_2 <= 0.035", "airHit(",
                             "r, span_2, 0.035, nativeVehicle)",
                             "start_1 + _e87.x", "vehiclePaint(", "return Bounce {d_9, {}, _e228, 1.0}"),
        "flying": ("uint id_2 = 0u", "_e112 + 1u", "_e48 < 3u", "air_intersection(", "best_2 = _e110"),
        "reflectedHit": ("opaque.intersect(r, nativeScene)", "return metal::float2(rayBound_3, -1.0f)",
                         "metal::max(rayBias_3, hit.distance - 0.002f)",
                         "metal::min(r.max_distance, hit.distance + 0.002f)",
                         "forced_opacity::non_opaque", "query.reset(r, nativeScene, params)",
                         "closest = hit.distance", "index = hit.primitive_id", "while (query.next())",
                         "get_candidate_triangle_distance()", "get_candidate_primitive_id()", TIE,
                         "closest = distance", "index = candidate", "return metal::float2(closest, float(index))"),
        "city_query": ("if (shadow)", "nativeAny(", "nativeHit(", "reflectedHit(", "limit_2, 0.11",
                       "_e39.y < 0.0", "material(", "_e44.w < 0.5", "return miss;", "surface_hit("),
        "city_ray": ("city_query(", "limit_3, false"),
        "reliefHit": ("metal::max(rayBound_4, rayBias_4 + 0.001f)", "tracer.intersect(r, nativeRelief)"),
        "scene_ray": ("12600.0", "g.optics.x", "flying(", "metal::mix(500.0, 1100.0",
                      "metal::abs(p_20.z) < 7750.0", "metal::min(reach_5, _e41)", "city_ray(",
                      "if (_e43.d < limit_6)", "building_light(", "hit_3 = Bounce {_e43.d",
                      "r_3.y <= 0.78", "r_3.y > 0.0", "_e65 > 6.0", "float _e70 = hit_3.d;",
                      "reliefHit(p_20, r_3, _e70, 6.0", "_e72.y >= 0.0",
                      "(p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26)",
                      "terrainReturn(", "hit_3 = _e89;", "float _e95 ="),
        "city_reflection": ("scene_ray(o_3, ray_6, fp_2, dist_15, false,",),
        "water_radiance": ("scene_ray(", "dist_4, true,"),
        "sea_fs": ("scene_ray(", "dist_17, true,"),
    }
    require(src.count("= scene_ray(") == 3, "three original call sites")
    found = {name: ordered(src, name, tokens) for name, tokens in checks.items()}
    return {name: v[0] for name, v in found.items()}, found["reflectedHit"][1], found["scene_ray"][1].split("float _e95 =")[0]


def static():
    seal = json.loads((ROOT/"seal.json").read_text())
    require(seal["state"] == "sealed" and seal["fallback"] == "A" and
            all(seal[k] is False for k in ("release", "install", "retest", "timing")) and
            seal["eligible_experiments"] == [], "unsealed")
    archive = ROOT/"sealed-r3.zip"
    require(digest(archive.read_bytes()) == ARCHIVE == seal["r3_source_archive_sha256"], "bad archive")
    with zipfile.ZipFile(archive) as z:
        sources = {lib: z.read("evidence/A/"+lib+".metal.txt") for lib in SCENE + ("apple", "post")}
    manifest = "".join(digest(sources[k]) + "  " + k + ".metal\n" for k in sorted(sources))
    require(digest(manifest.encode()) == A1, "bad A1 text")
    lines, kernels, errors = {}, set(), []
    for lib in SCENE:
        src = sources[lib].decode()
        loc, resolver, order = inspect(src)
        lines[lib] = loc
        kernels.add((digest(resolver.encode()), digest(order.encode())))
        for name, needle, bad in (
            ("negative_start", "metal::max(0.0, center_4 - 15.0)", "center_4 - 15.0"),
            ("air_bias", "span_2, 0.035, nativeVehicle)", "span_2, 0.034, nativeVehicle)"),
            ("air_min", "r.min_distance = rayBias;", "r.min_distance = 0.0f;"),
            ("comment", TIE, "/* "+TIE+" */ distance < closest"),
            ("early", "while (query.next())", "return metal::float2(closest); while (query.next())"),
            ("commit", "index = candidate;", "index = candidate; query.commit_triangle_intersection();"),
            ("diagnostic_increment", "return metal::float2(closest, float(index));",
             "gp.bits |= ++index; return metal::float2(closest, float(index));"),
            ("diagnostic_next", "while (query.next()) {", "while (query.next()) { gp.bits |= query.next();"),
            ("reverse_ID", "candidate < index", "candidate > index"),
            ("city_tie", "_e43.d < limit_6", "_e43.d <= limit_6"),
            ("shore_tie", "> (p_20.y + 0.26)", ">= (p_20.y + 0.26)"),
            ("water_only", "fp_2, dist_15, false,", "fp_2, dist_15, true,"),
        ):
            altered = src.replace(needle, bad, 1)
            require(altered != src, "unbuilt negative " + name)
            try:
                inspect(altered)
            except ValueError:
                errors.append(lib + "/" + name)
            else:
                raise ValueError("missed " + name)
    require(len(kernels) == 1, "library order drift")
    resolver, order = kernels.pop()
    return dict(lines=lines, resolver_sha256=resolver, scene_before_extinction_sha256=order,
                rejected_source_mutations=errors)


def f(x):
    return struct.unpack(">f", struct.pack(">f", x))[0]


def bits(x):
    return struct.unpack(">I", struct.pack(">f", x))[0]


def neighbor(x, delta):
    # Positive finite test distances only.
    return struct.unpack(">f", struct.pack(">I", bits(x) + delta))[0]


def resolve(first, candidates):
    # A synthetic hit stream, not an intersection test. Include the original ID.
    d, index = first
    for t, prim in candidates:
        if t < d or (t == d and prim < index):
            d, index = t, prim
    return d, index


def air_records(returned):
    # Already intersected non-depth parts. Miss/cull is represented by None.
    best = None
    for part, record in enumerate(returned):
        if record is not None:
            start, local_distance = record
            require(f(start) >= 0 and f(local_distance) >= f(.035), "bad local aircraft hit")
            best = (part, f(f(start) + f(local_distance)))
    return best


def scene(air=None, city=None, terrain=None, water=True, ry=.1, py=0., pz=0., reach=500.):
    # Inputs are post-cull, post-query records. An absent return means miss.
    # No query is suppressed by the proposed water test.
    d, owner = (f(12600), "miss") if air is None else (f(air), "air")
    if air is not None:
        require(f(.035) <= d <= f(12600), "outside aircraft diagnostic envelope")
    trace = ["air"]
    require(500 <= f(reach) <= 1100, "outside city reach envelope")
    if not water or abs(f(pz)) < 7750:
        trace.append("city")
        if city is not None:
            t, i, tag = city
            if i >= 0:
                require(f(t) >= f(.11), "returned city below FP32 bias")
            if i >= 0 and not f(tag) < f(.5) and f(t) < min(f(reach), d):
                d, owner = f(t), "city/" + str(i)
    ry, py = f(ry), f(py)
    before = (owner, d)
    if ry <= f(.78) and (not water or ry > 0) and d > 6:
        trace.append("terrain")
        if terrain is not None:
            t = f(terrain)
            require(6 <= t <= max(d, f(6.001)), "out-of-model return")
            if not water or f(py + f(t*ry)) > f(py + f(.26)):
                owner, d = "terrain", t
    return before, (owner, d), trace


def examples():
    out = []
    def witness(label, actual, expected, wrong):
        require(actual == expected and actual != wrong, label)
        out.append(dict(test=label, reference=actual, rejected=wrong))

    t = f(8)
    near, far = neighbor(t, -1), neighbor(t, 1)
    candidates = ((t, 4), (far, 1), (t, 7), (t, 13))
    for order in permutations(candidates):
        require(resolve((t, 9), order) == (t, 4), "permutation")
    witness("exact_tie_low_id", resolve((t, 9), candidates), (t, 4), (t, 9))
    witness("closer_high_id", resolve((t, 4), [(near, 11)]), (near, 11), (t, 4))
    witness("farther_low_id", resolve((t, 4), [(far, 1)]), (t, 4), (far, 1))
    witness("incumbent_low_id", resolve((t, 1), [(t, 8)]), (t, 1), (t, 8))
    # Synthetic, already returned vehicle part hits; no assumption about HW endpoint inclusion.
    parts = air_records([(0., t), None, (1., 7.)])
    witness("air_return_order", parts, (2, t), (0, t))
    witness("air_miss_retains_earlier", air_records([(0., t), None, None]), (0, t), None)
    city = (t, 4, 131072)
    witness("equal_air", scene(air=t, city=city)[1], ("air", t), ("city/4", t))
    witness("city_one_ulp_closer", scene(air=t, city=(near, 11, 131072))[1], ("city/11", near), ("air", t))
    witness("equal_reach", scene(city=(500, 9, 131072))[1], ("miss", 12600.), ("city/9", 500.))
    tie = resolve((t, 9), [(t, 4)])
    invalid = scene(air=40, city=(*tie, 0))[1]
    witness("invalid_low_id_no_next_face", invalid, ("air", 40.), ("city/9", t))
    # Equal colors need not have equal IDs. The losing face is not a fallback.
    witness("same_tag_tie", scene(city=(*tie, 131072))[1], ("city/4", t), ("city/9", t))
    witness("equal_terrain", scene(city=city, terrain=t)[1], ("terrain", t), ("city/4", t))
    witness("terrain_gate_exact_6", scene(city=(6, 3, 131072))[2], ["air", "city"], ["air","city","terrain"])
    witness("terrain_gate_above_6", scene(city=(neighbor(6., 1), 3, 131072))[2],
            ["air", "city", "terrain"], ["air", "city"])
    witness("slope_limit", scene(city=city, terrain=7., ry=f(.78))[1], ("terrain", 7.), ("city/4", t))
    witness("slope_over_limit", scene(city=city, ry=neighbor(.78, 1))[2],
            ["air", "city"], ["air", "city", "terrain"])
    witness("strict_shore", scene(city=city, terrain=t, ry=f(.26)/8)[1], ("city/4", t), ("terrain", t))
    d, u, slope = f(6.0002), f(6.0008), f(.26/6.0005)
    require(f(d*slope) < f(.26) < f(u*slope), "short bound contrast")
    witness("expanded_bound", scene(city=(d, 4, 131072), terrain=u, ry=slope)[1],
            ("terrain", u), ("city/4", d))
    water = scene(city=(7, 2, 131072), terrain=6.5, ry=1/64)
    glass = scene(city=(7, 2, 131072), terrain=6.5, ry=1/64, water=False)
    witness("water_keep_city", water[1], ("city/2", 7.), ("terrain", 6.5))
    witness("water_still_queries", water[2], ["air","city","terrain"], ["air","city"])
    witness("glass_no_shore_gate", glass[1], ("terrain", 6.5), water[1])
    stale = scene(air=40, city=(7, 4, 0), terrain=20, ry=1/64)
    witness("invalid_city_keeps_air_before_land", stale[0], ("air", 40.), ("city/4", 7.))
    witness("invalid_city_bound", stale[1], ("terrain", 20.), stale[0])
    witness("water_zone_boundary", scene(air=40, city=city, pz=-7750)[1], ("air", 40.), ("city/4", t))
    witness("water_zone_inside", scene(air=40, city=city, pz=neighbor(7750., -1))[1],
            ("city/4", t), ("air", 40.))
    for zero in [0., -0.]:
        witness("water_zero_%08x" % bits(zero), scene(city=city, ry=zero)[2],
                ["air","city"], ["air","city","terrain"])
        witness("glass_zero_%08x" % bits(zero), scene(city=city, terrain=7., ry=zero, water=False)[1],
                ("terrain", 7.), ("city/4", t))
    # Exponent labels describe inputs only, never steer scene().
    levels = []
    for value, r in [(7., 1/64), (8., 1/64), (d, slope), (stale[0][1], 1/64)]:
        e = [(bits(x) >> 23) & 255 for x in (value, r)]
        levels.append(dict(d=value, ry=r, biased=e, total=sum(e)))
    require([row["total"] for row in levels] == [250, 251, 251, 253], "level boundary")
    return dict(permutations=24, contrasts=out, levels=levels,
                short_bound=dict(d_ry=f(d*slope), shore=f(.26), t_ry=f(u*slope)))


if __name__ == "__main__":
    print(json.dumps(dict(offline_only=True, static=static(), cpu=examples()), indent=2))
