"""Independent F3 candidate for the five frozen Build 218 RT libraries."""
from hashlib import sha256
from pathlib import Path
from textwrap import indent

_BASE = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
_RT = {
    "hardware": "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
    "daylight": "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
    "clear_dusk": "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
    "nocturnal": "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    "night": "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
}
_SKIP = {
    "37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd",
    "799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9",
}
MODES = ("off", "split", "on", "late_control", "late_rgb",
         "simd_coalesce", "outline_bl", "halfspace_sky")
_HELPERS = {
    "building_light.metal": "443764260b109b1b03225921c64800cb7e0aa7334f9d8040587bfd167a2acea0",
    "late_rgb.metal": "c5aa00c69bdee13d8b738494b6478fb019bd43d38b13e6aae437582a9b7629b1",
}
_DEPENDENCIES = (
    "graphics/shaders/city_rays.wgsl", "graphics/src/apple/lighting.wgsl",
    "graphics/src/apple/reflected_hit.metal", "graphics/shaders/common.wgsl",
    "graphics/shaders/district.wgsl", "graphics/shaders/radiance.wgsl",
    "graphics/shaders/scene.wgsl", "graphics/native_shaders.rs", "graphics/src/apple/trace.rs",
)


def checked(path, expected):
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ValueError(f"F3: missing input {path}") from exc
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f"F3: fingerprint mismatch {path}")
    return raw.decode("utf-8")


def one(src, anchor, new):
    if src.count(anchor) != 1:
        raise ValueError("F3: ambiguous or missing anchor " + anchor[:60])
    return src.replace(anchor, new, 1)


def block(src, signature):
    if src.count(signature) != 1:
        raise ValueError("F3: expected one " + signature)
    i = src.index(signature)
    return src[i:src.index("\n}\n", i)+3]


def _decode(src):
    """Move only the immutable packed-word expression out of surface_hit."""
    body = block(src, "CityHit surface_hit(\n")
    raw = body[body.index("    metal::float3 n_5"):body.index("    metal::float3 _e51")]
    raw = one(raw, "tint_2.w", "word")
    tag = "static_cast<float>(packed >> 16u) - 2.0"
    if tag not in body:
        raise ValueError("unknown surface tag")
    return """float f3_tag(float word) {
    uint packed = static_cast<uint>(word);
    return """ + tag + """;
}

metal::float4 f3_decode_oct(float word) {
""" + raw + """    return metal::float4(n_5, f3_tag(word));
}

metal::float3 f3_face(metal::float3 n_5, metal::float3 ray_2) {
    metal::float3 _e51 = n_5;
    metal::float3 _e52 = n_5;
    metal::float3 _e54 = n_5;
    return (metal::dot(_e54, ray_2) > 0.0) ? -(_e52) : _e51;
}
"""


def _city_source(src, scene, mode, probe):
    # Our glass call always passed shadow=false. Keep the optical, invalid
    # primitive and material gates, reflectedHit and the caller's strict bound.
    simd = mode == "simd_coalesce"
    early = mode == "late_control"
    query = block(src, "CityHit city_query(\n")
    query = one(query, "CityHit city_query(", "CityHit f3_city_query(")
    query = one(query, "    bool shadow,\n", "")
    query = query[:query.index("    if (shadow)")] + query[query.index("    metal::float2 _e39 = reflectedHit("):]
    query = query[:query.index("    metal::float4 _e44 = material(")]
    query += "    const uint cityID = static_cast<uint>(_e39.y);\n"
    if probe:
        query += """    if (gp.candidate > 0x00ffffffu || cityID != gp.candidate) {
        gp.code = 0x07000000u;
        return miss;
    }
"""
    scene = one(scene, " = city_ray(", " = f3_city_query(")
    query = one(query, ",\n    constant _mslBufferSizes& _buffer_sizes", "")
    scene = one(scene, "limit_6, g, nativeScene, surfaceColors, _buffer_sizes);",
                "limit_6, g, nativeScene, surfaceColors);")
    prefix = _decode(src)
    if simd:
        # Same fragment binding and same index. Never share the ray-facing sign.
        query += """    const uint firstID = metal::simd_broadcast_first(cityID);
    const bool uniformID = metal::simd_all(cityID == firstID);
    if (uniformID && cityID == firstID) {
        metal::float4 leader = {};
        metal::float4 decoded = {};
        if (metal::simd_is_first()) {
            leader = surfaceColors[firstID];
            if (!(leader.w < 0.5)) {
                decoded = f3_decode_oct(leader.w);
            }
        }
        const metal::float4 tint = metal::simd_broadcast_first(leader);
        const metal::float4 objectData = metal::simd_broadcast_first(decoded);
"""
        if probe:
            query += """        if (firstID != gp.candidate ||
            metal::any(as_type<metal::uint4>(tint) != as_type<metal::uint4>(surfaceColors[cityID]))) {
            gp.code = 0x07000000u;
        }
"""
        query += """        if (tint.w < 0.5) {
            return miss;
        }
        const metal::float3 face = f3_face(objectData.xyz, ray_3);
        const metal::float4 color = metal::float4(tint.xyz, objectData.w);
"""
        if probe:
            query += """        const CityHit localHit = surface_hit(_e39.x, ray_3, tint);
        if (metal::any(as_type<metal::uint3>(face) != as_type<metal::uint3>(localHit.face)) ||
            metal::any(as_type<metal::uint4>(color) != as_type<metal::uint4>(localHit.color))) {
            gp.code = 0x07000000u;
        }
"""
        query += """        return CityHit {_e39.x, {}, face, color};
    }
    const metal::float4 tint = surfaceColors[cityID];
    if (tint.w < 0.5) {
        return miss;
    }
    return surface_hit(_e39.x, ray_3, tint);
}
"""
    else:
        # Private logical payload, never bound as a GPU buffer. The late variant
        # carries no RGB or padding fields and never constructs a dummy CityHit.
        prefix += "\nstruct F3City {\n    metal::float3 face;\n    float d;\n    float tag;\n"
        need_id = not early or probe
        if need_id:
            prefix += "    uint id;\n"
        prefix += ("    metal::float4 early;\n" if early else "") + "};\n"
        query = one(query, "CityHit f3_city_query(", "F3City f3_city_query(")
        query = one(query, "    CityHit miss = CityHit {limit_2, {}, metal::float3(0.0), metal::float4(0.0)};",
                    "    F3City miss = {};\n    miss.d = limit_2;")
        query += ("    const metal::float4 early = surfaceColors[cityID];\n    const float word = early.w;\n"
                  if early else "    const float word = surfaceColors[cityID].w;\n")
        query += """    if (word < 0.5) {
        return miss;
    }
    const metal::float4 data = f3_decode_oct(word);
    return F3City {f3_face(data.xyz, ray_3), _e39.x, data.w"""
        query += (", cityID" if need_id else "") + (", early" if early else "") + "};\n}\n"
        scene = one(scene, "CityHit _e43 =", "F3City _e43 =")
        if probe:
            keep = "            m5_keep(gp, 5u, _e43.d);"
            scene = one(scene, keep, "            if (_e43.id != gp.candidate) { gp.code = 0x07000000u; }\n" + keep)
    return prefix + "\n" + query, scene


def _late(helper, scene, control, probe):
    # Same flow for both. A side wall consumes the tag before sky, then derives
    # the finish from the same immutable raw word when loading the RGB.
    args = "" if control else ", surfaceColors"
    if control:
        helper = one(helper, ",\n    device type_15 const& surfaceColors", "")
        helper = helper.replace("surfaceColors[cityID]", "hit_2.early")
        helper = one(helper, "    const uint cityID = hit_2.id;\n", "")
    if probe:
        args += ", gp"
        helper = one(helper, "\n) {\n", """,
    thread GP219& gp
) {
    if (((gp.code >> 24u) & 7u) != 5u || hit_2.id != gp.city ||
        as_type<uint>(hit_2.d) != as_type<uint>(gp.cityD) || gp.consumed != 0u) {
        gp.code = 0x07000000u;
    }
    gp.consumed = 1u;
""")
        if not control:
            helper = helper.replace("surfaceColors[cityID]", "f3_read_tint(gp, surfaceColors, cityID)")
            helper = """metal::float4 f3_read_tint(thread GP219& gp, device type_15 const& surfaceColors, uint index) {
    if (index != gp.city || gp.consumed != 1u) {
        gp.code = 0x07000000u;
        return metal::float4(0.0);
    }
    gp.consumed = 2u;
    return surfaceColors[index];
}

""" + helper
        scene = one(scene, "            hit_3 = Bounce {_e43.d,",
                    "            if (gp.consumed != " + ("1u" if control else "2u") +
                    ") { gp.code = 0x07000000u; }\n            hit_3 = Bounce {_e43.d,")
        scene = one(scene, "    float _e95 =", """    const uint finalKind = (gp.code >> 24u) & 7u;
    if ((finalKind == 5u || finalKind == 6u) && as_type<uint>(hit_3.d) != as_type<uint>(gp.d)) {
        gp.code = 0x07000000u;
    }
    float _e95 =""")
    end = "noise_tex, repeat_samp, twilight_map"
    scene = one(scene, end + ");", end + args + ");")
    return helper, scene


def _outline(helper, scene):
    helper = one(helper, "metal::float3 f3_building_light(",
                 "__attribute__((noinline))\nmetal::float3 f3_building_light(")
    helper = one(helper, "    CityHit hit_2,", "    float hit_d,\n    metal::float3 hit_face,\n    metal::float4 hit_color,")
    for member in ("d", "face", "color"):
        helper = helper.replace("hit_2." + member, "hit_" + member)
    return helper, one(scene, "r_3, _e43, fp_1,", "r_3, _e43.d, _e43.face, _e43.color, fp_1,")


def _halfspace(src, helper, scene, probe):
    """Isolated secondary sky. Copy A's specialized expressions and FP order."""
    base = block(src, "metal::float3 sky_from(\n")
    def line(prefix):
        result, = (s for s in base.splitlines() if s.startswith("    " + prefix))
        return result + "\n"

    header = base[:base.index("    metal::float3 c_13")]
    fallback = "return sky_from(world, rd_6, g, noise_tex, repeat_samp, twilight_map);"
    blend = "1.0 - metal::exp(-(y_3) * metal::mix(6.2, 3.6, _e43))"
    mix = one(line("c_13 = metal::mix("), blend, "skyBlend")
    sky = one(header, " sky_from(", " f3_sky_from(")
    sky += line("bool _e2 =") + line("bool _e56 =") + line("bool _e68 =")
    sky += "    if (!_e2 && !_e56 && !_e68) {\n"
    gates = line("metal::float4 _e17 =")
    gates += """    const float dotSun = metal::dot(rd_6, _e17.xyz);
    const float _e20 = sat(dotSun);
"""
    gates += line("float y_3 =") + line("float _e35 =") + line("float _e40 =") + line("float _e43 =")
    gates += line("float _e49 =") + line("float _e53 =")
    # Guard actual fast-math coefficients, including exp at zero. Do not
    # replace a small positive result with zero or move any receiver gates.
    gates += """    const float skyBlend = """ + blend + """;
    const bool finiteSky = (as_type<uint>(dotSun) & 0x7fffffffu) < 0x7f800000u &&
        (as_type<uint>(rd_6.y) & 0x7fffffffu) < 0x7f800000u &&
        (as_type<uint>(_e35) & 0x7fffffffu) < 0x7f800000u &&
        (as_type<uint>(_e40) & 0x7fffffffu) < 0x7f800000u &&
        (as_type<uint>(_e49 + _e53) & 0x7fffffffu) < 0x7f800000u;
    const bool back = finiteSky && dotSun <= 0.0 && (as_type<uint>(_e20) & 0x7fffffffu) == 0u;
    const bool down = finiteSky && rd_6.y <= 0.0 && (as_type<uint>(skyBlend) & 0x7fffffffu) == 0u;
    const bool noSun = metal::simd_all(back) && back;
    const bool below = metal::simd_all(down) && down;
"""
    fast = line("metal::float3 _e153 =")
    fast += """    metal::float3 c_13 = _e153;
    if (!below) {
"""
    for expr in (line("metal::float3 clear_1 ="), line("float above ="), line("metal::float3 zenith_1 ="), mix):
        fast += "    " + expr
    fast += """    }
    if (noSun) {
        return c_13;
    }
"""
    fast += base[base.index("    metal::float3 _e164 = sunColor(g);"):base.rindex("}\n")]
    sky += indent(gates, "    ") + "        if (noSun || below) {\n"
    sky += indent(fast, "        ") + "        }\n    }\n    " + fallback + "\n}\n"
    call = "sky_from(point, metal::reflect(ray_5, hit_2.face), g, noise_tex, repeat_samp, twilight_map)"
    helper = one(helper, call, "f3_" + call)
    if probe:
        helper = one(helper, "\n) {\n", ",\n    thread GP219& gp\n) {\n")
        scene = one(scene, "repeat_samp, twilight_map);", "repeat_samp, twilight_map, gp);")
        helper = one(helper, "        const metal::float3 glass =", """        const metal::float3 originalSky = """ + call + """;
        if (metal::any(as_type<metal::uint3>(sky) != as_type<metal::uint3>(originalSky))) {
            gp.code = 0x07000000u;
        }
        const metal::float3 glass =""")
    return sky + "\n" + helper, scene


def _assemble(src, mode, *, probe=False):
    """Private builder for a checked 218 source or independently checked M5-ID."""
    if mode == "off":
        return src
    original = block(src, "metal::float3 building_light(\n")
    original_scene = block(src, "Bounce scene_ray(\n")
    scene = one(original_scene, "Bounce scene_ray(", "Bounce f3_scene_ray(")
    scene = one(scene, "    bool water_1,\n", "")
    scene = one(scene, "    Bounce hit_3 =", "    const bool water_1 = false;\n    Bounce hit_3 =")
    late = mode in ("late_control", "late_rgb")
    if mode == "split":
        helper = one(original, "building_light(", "f3_building_light(")
    else:
        name = "late_rgb.metal" if late else "building_light.metal"
        helper = checked(Path(__file__).with_name(name), _HELPERS[name])
        if "float _e154 = 0.0f;" in original:
            helper = one(helper, "g.climate.x", "0.0f")
        elif "float _e154 = g.climate.x;" not in original:
            raise ValueError("F3: unknown climate specialization")
    scene = one(scene, " = building_light(", " = f3_building_light(")
    if late or mode == "simd_coalesce":
        query, scene = _city_source(src, scene, mode, probe)
        if late:
            helper, scene = _late(helper, scene, mode == "late_control", probe)
        helper = query + "\n" + helper
    elif mode == "outline_bl":
        helper, scene = _outline(helper, scene)
    elif mode == "halfspace_sky":
        helper, scene = _halfspace(src, helper, scene, probe)
    gp = "gp, " if probe else ""
    old = f" = scene_ray({gp}o_3, ray_6, fp_2, dist_15, false, g,"
    new = f" = f3_scene_ray({gp}o_3, ray_6, fp_2, dist_15, g,"
    src = one(src, old, new)
    return one(src, original_scene, original_scene + "\n" + helper + "\n" + scene)


def transform(src: str, mode="on") -> str:
    if mode not in MODES:
        raise ValueError("F3: unknown mode")
    digest = sha256(src.encode()).hexdigest()
    if digest in _SKIP:
        return src
    if digest not in _RT.values() or "f3_building_light" in src:
        raise ValueError("F3 requires unmodified 218 A1 RT input, including off")
    return _assemble(src, mode)


def check_clone(root: Path):
    try:
        root = root.resolve(strict=True)
        work = (_BASE / "work").resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ValueError("F3: missing D/work or clone") from exc
    if work not in root.parents or not root.is_dir():
        raise ValueError("F3: expected clone below D/work/")
    manifest = checked(_BASE / "baseline/218.sha256",
                       "82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6")
    digests = {p: h for h, p in (line.split("  ", 1) for line in manifest.splitlines())}
    for relative in _DEPENDENCIES:
        checked(root / relative, digests[relative])
    return root


def apply(root: Path):
    """In-memory groups only. No product selection or host writes."""
    check_clone(root)
    return assemble()


def assemble():
    """Generate text from frozen A1 alone. No installation or clone access."""
    result = {mode: {} for mode in MODES if mode != "off"}
    for name, expected in _RT.items():
        filename = name + ".metal"
        src = checked(_BASE / "baseline/A1" / filename, expected)
        for mode, group in result.items():
            group[filename] = transform(src, mode)
    return result
