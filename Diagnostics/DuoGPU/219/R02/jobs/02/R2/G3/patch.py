"""Build 219 R02 G3. Pure MSL transform, plus an optional assembly entry."""
from hashlib import sha256
from pathlib import Path
from textwrap import dedent, indent


_RT = {
    "hardware.metal": "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
    "daylight.metal": "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
    "clear_dusk.metal": "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
    "nocturnal.metal": "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    "night.metal": "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
}
_PASS = (
    "37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd",
    "799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9",
)
_MARK = "// duo219 R02 G3 glass only"
_CALL = "Bounce _e41 = scene_ray(o_3, ray_6, fp_2, dist_15, false, "


def _cut(text: str, anchor: str):
    if text.count(anchor) != 1:
        raise ValueError(f"G3 expected one {anchor!r}")
    return text.split(anchor)


def _function(src: str, signature: str) -> str:
    _, body = _cut(src, "\n" + signature + "(\n")
    end = body.index("\n}")
    return signature + "(\n" + body[:end] + "\n}"


def _air(src: str) -> str:
    # Reuse the frozen expressions for both the original ray and the winner's
    # local frame. No airHit replay, no material or local float3 across queries.
    flying = _function(src, "Bounce flying")
    air = _function(src, "Bounce air_intersection")
    basis = flying[flying.index("    metal::float4 _e32"):flying.index("    bool loop_init_3")]
    pose = flying[flying.index("            a_6 = inv_2"):flying.index("            uint _e104")]
    pose = indent(dedent(pose), "    ")
    # No local sun or tail-light rotation on the intersection path.
    light = pose[pose.index("    metal::float4 _e57 = g.sun;"):pose.index("    uint _e61")]
    turn = pose[pose.index("        float _e99 = l.x;"):pose.index("    }\n")]
    pose = pose.replace(light, "    if (lighting) {\n" + indent(light, "    ") + "    }\n")
    pose = pose.replace(turn, "        if (lighting) {\n" + indent(turn, "    ") + "        }\n")
    clip = flying[flying.index("    float _e13 = best_2.d"):flying.index("    metal::float4 _e32")]
    clip = clip.replace("Bounce _e28", "G3Pick _e28")
    test = air[air.index("    float _e9 = g.flap.w"):air.index("    if (depthOnly)")]
    paint = air[air.index("    metal::float4 _e98 = vehiclePaint"):]
    paint = paint.replace("vehiclePaint(_e87.y,", "vehiclePaint(primId,")
    return """// kind 0..2 is the actual aircraft part. Primitive is the original
// float ID returned by the hardware wrapper, never a material ID.
struct G3Pick {
    float d;
    float primId;
    uint kind;
};

struct G3Frame {
    metal::float3 origin;
    metal::float3 direction;
    metal::float3 light;
};

G3Frame g3_frame(metal::float3 diff, metal::float3 r_1, uint id_2, bool lighting, constant Globals& g) {
    metal::float3 a_6, b_1;
    metal::float3 l = metal::float3(0.0);
""" + basis + pose + """    return G3Frame {a_6, b_1, l};
}

G3Pick g3_air_test(
    uint id_1, metal::float3 o, metal::float3 r, G3Pick best_1,
    constant Globals& g, device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    constant _mslBufferSizes& _buffer_sizes
) {
""" + test + """    // A valid hardware answer always replaces the previous part, even on ties.
    return G3Pick {d_9, _e87.y, id_1};
}

G3Pick g3_flying(
    metal::float3 diff, metal::float3 r_1, G3Pick best_2,
    constant Globals& g, device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    constant _mslBufferSizes& _buffer_sizes
) {
""" + clip + """    for (uint id_2 = 0u; id_2 < 3u; ++id_2) {
        G3Frame part = g3_frame(diff, r_1, id_2, false, g);
        best_2 = g3_air_test(id_2, part.origin, part.direction, best_2,
                             g, vehicleColors, nativeVehicle, _buffer_sizes);
        LOOP_IS_BOUNDED
    }
    return best_2;
}

Bounce g3_air_shade(
    uint id_1, metal::float3 o, metal::float3 r, metal::float3 sun_1,
    float d_9, float primId, constant Globals& g,
    device type_15 const& vehicleColors, constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 color_3 = {};
""" + paint + "\n\n"


# Only the scheduling and payload change. The city validity lane determines
# the terrain bound. It must be read before reliefHit, even for a losing city.
_PICK = """    const uint cityKind = 3u, terrainKind = 4u, missKind = 5u;
    G3Pick best = G3Pick {hit_3.d, -1.0f, missKind};
    if (g.canopy_origin.z < 0.5) {
        best = g3_flying(p_20 - g.origin.xyz, r_3, best, g, vehicleColors,
                         nativeVehicle, _buffer_sizes);
    }
    float reach_5 = metal::mix(500.0, 1100.0, 1.0 - metal::smoothstep(650.0, 2450.0, dist_3));
    if (!(water_1) || (metal::abs(p_20.z) < 7750.0)) {
        float limit_6 = metal::min(reach_5, best.d);
        metal::float2 city = reflectedHit(p_20, r_3, limit_6, 0.11, nativeScene);
        if (!(city.y < 0.0)) {
            float tag = surfaceColors[static_cast<uint>(city.y)].w;
            if (!(tag < 0.5) && (city.x < limit_6)) {
                best = G3Pick {city.x, city.y, cityKind};
            }
        }
    }
    if (((r_3.y <= 0.78) && (!(water_1) || (r_3.y > 0.0))) && (best.d > 6.0)) {
        metal::float2 _e72 = reliefHit(p_20, r_3, best.d, 6.0, nativeRelief);
        if ((_e72.y >= 0.0) && (!(water_1) || ((p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26)))) {
            // reliefHit can expand a very short interval to 6.001 m.
            // Match A even when the returned distance exceeds the old bound.
            best = G3Pick {_e72.x, _e72.y, terrainKind};
        }
    }

    if (best.kind == terrainKind) {
        hit_3 = terrainReturn(p_20, r_3, best.d, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);
    } else if (best.kind == cityKind) {
        metal::float4 tint = material(best.primId, surfaceColors, _buffer_sizes);
        CityHit _e43 = surface_hit(best.d, r_3, tint);
        metal::float3 _e47 = building_light(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
        hit_3 = Bounce {_e43.d, {}, _e47, 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, _e43.d)};
    } else if (best.kind < cityKind) {
        G3Frame part = g3_frame(p_20 - g.origin.xyz, r_3, best.kind, true, g);
        hit_3 = g3_air_shade(best.kind, part.origin, part.direction, part.light,
                             best.d, best.primId, g, vehicleColors, _buffer_sizes);
    }
"""


def r1_transform(src: str, mode="on") -> str:
    """off → A, split → GS (exact scene_ray clone), on → G. No I/O."""
    if mode not in ("off", "split", "on"):
        raise ValueError("G3 mode must be off, split or on")
    if _MARK in src or "g3_glass_ray(" in src:
        raise ValueError("G3 already applied")
    digest = sha256(src.encode("utf-8")).hexdigest()
    if digest in _PASS:
        return src
    if digest not in _RT.values():
        raise ValueError("G3 requires an unmodified frozen 218 A1 source")
    if mode == "off":
        return src
    scene = _function(src, "Bounce scene_ray")
    entry = _function(src, "metal::float3 city_reflection")
    _cut(entry, _CALL)
    left, right = _cut(src, entry)
    glass = scene.replace("Bounce scene_ray(", "Bounce g3_glass_ray(")
    if mode == "on":
        before, _ = _cut(glass, "    float _e21 = g.canopy_origin.z;")
        tail = glass[glass.index("    float _e95 = "):]
        glass = _air(src) + before + _PICK + tail
    new_entry = entry.replace(_CALL, _CALL.replace("scene_ray(", "g3_glass_ray("))
    return left + _MARK + " " + mode + "\n" + glass + "\n\n" + new_entry + right


def apply(root: Path):
    """Optional assembler for the parent. Refuse drift, symlinks and overwrites."""
    base = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
    root = Path(root).resolve(strict=True)
    if base / "work" not in root.parents:
        raise ValueError("G3 writes only under R02/work/<clone>")
    apple = root / "graphics/src/apple"
    out = apple / "bench219"
    if out.resolve() != out:
        raise ValueError("G3 refuses redirected output")
    for name, wanted in (
        ("lighting.wgsl", "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"),
        ("reflected_hit.metal", "71b98d49294046c5940f297ac47f169ee97053f8fda6f4d1ba06477cd819f16b"),
    ):
        if sha256((apple / name).read_bytes()).hexdigest() != wanted:
            raise ValueError(f"G3 clone drift: {name}")
    files = {}
    for arm, mode in (("GS", "split"), ("G", "on")):
        dest = out / arm
        if dest.is_symlink() or dest.exists():
            raise FileExistsError(dest)
        for name, wanted in _RT.items():
            data = (base / "baseline/A1" / name).read_bytes()
            if sha256(data).hexdigest() != wanted:
                raise ValueError(f"G3 baseline drift: {name}")
            files[dest / name] = transform(data.decode("utf-8"), mode).encode("utf-8")
    for arm in ("GS", "G"):
        (out / arm).mkdir(parents=True, exist_ok=False)
    for path, data in files.items():
        with path.open("xb") as stream:
            stream.write(data)


def _one(text, old, new):
    a, b = _cut(text, old)
    return a + new + b


def transform(src: str, mode="on") -> str:
    """R2 production candidate. No diagnostics, terrain experiment or host hooks."""
    s = r1_transform(src, mode)
    if mode != "on" or s == src:
        return s
    # N02-13: compute only once for the three tests. Rebuild the one selected
    # frame after traversal so no local basis is carried across city/relief.
    s = _one(s, "G3Frame g3_frame(metal::float3 diff, metal::float3 r_1, uint id_2,",
             "G3Frame g3_basis(metal::float3 diff, metal::float3 r_1,")
    a, b = _cut(_function(s, "G3Pick g3_flying"), "    for (uint id_2 = 0u;")
    assert "g3_frame" not in a and "g3_frame" in b
    original = "    uint _e61 = id_2;"
    left, block = _cut(s, _MARK)
    block = _one(block, original, """    return G3Frame {a_6, b_1, l};
}

G3Frame g3_part(G3Frame base, uint id_2, bool lighting, constant Globals& g) {
    metal::float3 a_6 = base.origin;
    metal::float3 b_1 = base.direction;
    metal::float3 l = base.light;
""" + original)
    block = _one(block, "    for (uint id_2 = 0u;", """    G3Frame base = g3_basis(diff, r_1, false, g);
    for (uint id_2 = 0u;""")
    block = _one(block, "g3_frame(diff, r_1, id_2, false, g)", "g3_part(base, id_2, false, g)")
    block = _one(block, "g3_frame(p_20 - g.origin.xyz, r_3, best.kind, true, g)",
                 "g3_part(g3_basis(p_20 - g.origin.xyz, r_3, true, g), best.kind, true, g)")
    # N02-14: pass both reads through the same frozen material accessor.
    block = _one(block, "surfaceColors[static_cast<uint>(city.y)].w",
                 "material(city.y, surfaceColors, _buffer_sizes).w")
    return left + _MARK + block


def retain_tint(src: str, mode="off") -> str:
    """Independent experiment GT vs R2 G. Not an arm of apply()."""
    if mode not in ("on", "off"):
        raise ValueError("GT requires on/off")
    s = transform(src)
    if mode == "off" or s == src:
        return s
    s = _one(s, "    G3Pick best = ", "    metal::float4 g3Tint = {};\n    G3Pick best = ")
    s = _one(s, "float tag = material(city.y, surfaceColors, _buffer_sizes).w;",
             "g3Tint = material(city.y, surfaceColors, _buffer_sizes);\n            float tag = g3Tint.w;")
    return _one(s, "metal::float4 tint = material(best.primId, surfaceColors, _buffer_sizes);",
                "metal::float4 tint = g3Tint;")


# GP replay only. The original wrappers return an integer ID in a float. Every
# uint up to 0xffffff is represented exactly. Any larger value rounds to at
# least 0x1000000, which is deliberately invalid in BOTH planes.
_GP = """struct G3Observation {
    uint kind;
    uint prim;
    float distance;
    float tag;
};

inline void g3_observe(thread G3Observation& obs, uint kind, float id, float d, float tag) {
    if (obs.kind == 7u || !(id >= 0.0f && id < 16777216.0f) ||
        !(d > 0.0f) || !(tag >= 0.0f && tag < 16777216.0f)) {
        obs.kind = 7u;
        return;
    }
    obs.kind = kind;
    obs.prim = static_cast<uint>(id);
    obs.distance = d;
    obs.tag = tag;
}

inline metal::float4 g3_encode(thread const G3Observation& obs, float mode, metal::float4 color) {
    if (mode != 219.0f) return color;
    uint word = G3_MAGIC | (obs.kind << 24u) | obs.prim;
    return metal::float4(as_type<float>(word), G3_VALUE, 0.0f, 1.0f);
}

"""
_FRAGS = ("air", "skin", "deck", "facade", "terrain", "land", "ridge", "sea",
          "tree", "sky", "traffic")


def _observed_copy(src, signature, param="thread G3Observation& obs"):
    text = _function(src, signature)
    name = signature.split()[-1]
    return _one(text, name + "(\n", "g3obs_" + name + "(\n    " + param + ",\n")


def _observed_terrain(src):
    # Capture the branch that actually set shade. No second height lookup.
    terrain = _observed_copy(src, "Bounce terrainReturn", "thread float& g3Land")
    for old, new in (
        ("    float sun_2 = {};", "    g3Land = 2.0f;\n    float sun_2 = {};"),
        ("    if (_e7 < 0.2) {", "    if (_e7 < 0.2) {\n        g3Land = 1.0f;"),
        ("        float _e174 = noise(", "        g3Land = 3.0f;\n        float _e174 = noise("),
    ):
        terrain = _one(terrain, old, new)
    return terrain


def _observed_ray(src, arm):
    # Duplicate only the relevant consumer chain. Keep the actual hardware
    # functions unmodified, including their signatures and coplanar tie loop.
    helpers = [_observed_terrain(src)]
    if arm == "A":
        air = _observed_copy(src, "Bounce air_intersection")
        air = _one(air, "    CityHit _e99 = surface_hit(",
                   "    g3_observe(obs, 2u + id_1, _e87.y, d_9, _e98.w);\n    CityHit _e99 = surface_hit(")
        fly = _observed_copy(src, "Bounce flying")
        fly = _one(fly, "= air_intersection(", "= g3obs_air_intersection(obs, ")
        query = _observed_copy(src, "CityHit city_query", "thread metal::float2& cityInfo")
        query = _one(query, "    CityHit _e49 = surface_hit(",
                     "    cityInfo = metal::float2(_e39.y, _e44.w);\n    CityHit _e49 = surface_hit(")
        city = _observed_copy(src, "CityHit city_ray", "thread metal::float2& cityInfo")
        city = _one(city, "= city_query(", "= g3obs_city_query(cityInfo, ")
        helpers.extend((air, fly, query, city))
        ray = _observed_copy(src, "Bounce scene_ray")
        ray = _one(ray, "= flying(", "= g3obs_flying(obs, ")
        ray = _one(ray, "        CityHit _e43 = city_ray(",
                   "        metal::float2 cityInfo = {};\n        CityHit _e43 = g3obs_city_ray(cityInfo, ")
        ray = _one(ray, "        if (_e43.d < limit_6) {", """        if (_e43.d < limit_6) {
            g3_observe(obs, 5u, cityInfo.x, _e43.d, cityInfo.y);""")
        ray = _one(ray, "            hit_3 = _e89;", """            hit_3 = _e89;
            g3_observe(obs, 6u, _e72.y, _e72.x, g3Land);""")
        start = "    float _e21 = g.canopy_origin.z;"
    else:
        air = _observed_copy(src, "Bounce g3_air_shade")
        air = _one(air, "    CityHit _e99 = surface_hit(",
                   "    g3_observe(obs, 2u + id_1, primId, d_9, _e98.w);\n    CityHit _e99 = surface_hit(")
        helpers.append(air)
        ray = _observed_copy(src, "Bounce g3_glass_ray")
        ray = _one(ray, "= g3_air_shade(", "= g3obs_g3_air_shade(obs, ")
        ray = _one(ray, "        CityHit _e43 = surface_hit(",
                   "        g3_observe(obs, 5u, best.primId, best.d, tint.w);\n        CityHit _e43 = surface_hit(")
        ray = _one(ray, "    } else if (best.kind == cityKind) {",
                   "        g3_observe(obs, 6u, best.primId, best.d, g3Land);\n    } else if (best.kind == cityKind) {")
        start = "    const uint cityKind = 3u, terrainKind = 4u, missKind = 5u;"
    ray = _one(ray, start, """    obs.kind = (obs.kind == 0u) ? 1u : 7u;
    float g3Land = 0.0f;
""" + start)
    ray = _one(ray, "= terrainReturn(", "= g3obs_terrainReturn(g3Land, ")
    ray = _one(ray, "    return _e114;", """    if ((obs.kind >= 2u && obs.distance != _e114.d) ||
        (obs.kind == 1u && _e114.d != 12600.0f)) obs.kind = 7u;
    return _e114;""")
    return "\n\n".join(helpers + [ray]) + "\n\n"


def diagnostic(src: str, target_arm: str, payload="M5-ID", *, revision="R2") -> str:
    """Independent GP/E or GP/C source for G1. No host edits, no runtime dispatch."""
    if target_arm not in ("A", "G") or payload not in ("M5-ID", "G3-MAT") or revision not in ("R1", "R2"):
        raise ValueError("expected A or G, M5-ID or G3-MAT, and R1 or R2")
    variant = transform if revision == "R2" else r1_transform
    s = variant(src, "off" if target_arm == "A" else "on")
    if sha256(src.encode()).hexdigest() in _PASS:
        return src
    header = _GP.replace("G3_MAGIC", "0xe0000000u" if payload == "M5-ID" else "0xc0000000u")
    header = header.replace("G3_VALUE", "obs.distance" if payload == "M5-ID" else "obs.tag")
    if target_arm == "A":
        header = "// duo219 GP219 G3 A glass only\n" + header
    entry = _function(s, "metal::float3 city_reflection")
    callee = "scene_ray" if target_arm == "A" else "g3_glass_ray"
    new = _one(entry, "= " + callee + "(", "= g3obs_" + callee + "(obs, ")
    s = _one(s, entry, header + _observed_ray(s, target_arm) + new)
    for name, count in (("city_reflection", 2), ("facade_glass", 4), ("district_paving", 1),
                        ("kovik_surface", 1), ("landscape", 5)):
        s = _one(s, f" {name}(\n", f" {name}(\n    thread G3Observation& obs,\n")
        key = "= " + name + "("
        if s.count(key) != count:
            raise ValueError("G3 diagnostic call drift: " + name)
        s = s.replace(key, key + "obs, ")
    # Opaque replay uses exactly the same slots, depth order and return paths.
    # Mirror consumers need a local argument but never encode the observation.
    for name in _FRAGS + ("mirror_land", "facade_clip"):
        fn = name + "_fs"
        body = _function(s, f"fragment {fn}Output {fn}")
        out = _one(body, "\n) {\n", "\n) {\n    G3Observation obs = {};\n")
        if name in _FRAGS:
            ret = f"return {fn}Output {{ "
            lines = [line for line in out.splitlines() if ret in line]
            if not lines or "Globals& g" not in out:
                raise ValueError("G3 missing replay return or uniform " + name)
            for line in lines:
                if not line.endswith(" };"):
                    raise ValueError("G3 unexpected replay return " + name)
                value = line.split(ret)[1][:-3]
                out = _one(out, line, line.replace(ret + value, ret + "g3_encode(obs, g.direction.w, " + value + ")"))
        s = _one(s, body, out)
    return s
