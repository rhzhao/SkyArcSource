"""Independent F3 candidate for the five frozen Build 218 RT libraries."""
from hashlib import sha256
from pathlib import Path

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
         "simd_coalesce", "outline_bl", "far_fp")
_HELPERS = {
    "building_light.metal": "443764260b109b1b03225921c64800cb7e0aa7334f9d8040587bfd167a2acea0",
    "late_rgb.metal": "aa55884f28e4e449c8b1827474cf18c009f1338f67014a4f109872543656c934",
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


def _city_source(src, scene, mode, probe):
    """Specialize just the material load in the original glass query.
    Keep both branches, including the unused shadow path and exact bounds.
    """
    query = block(src, "CityHit city_query(\n")
    query = one(query, "CityHit city_query(\n", "CityHit f3_city_query(\n    thread uint& cityID,\n")
    args = "gp, " if probe else ""
    scene = one(scene, f"        CityHit _e43 = city_ray({args}p_20, r_3, limit_6, g,",
                f"        uint cityID = 0u;\n        CityHit _e43 = f3_city_query(cityID, {args}p_20, r_3, limit_6, false, g,")
    lookup = "    cityID = static_cast<uint>(_e39.y);\n"
    if probe:
        lookup += """    if (gp.candidate > 0x00ffffffu || cityID != gp.candidate) {
        gp.code = 0x07000000u;
        return miss;
    }
"""
    if mode == "simd_coalesce":
        # No lane shares geometry, decoded face, tint from another ID, or lighting.
        lookup += """    const uint firstID = metal::simd_broadcast_first(cityID);
    const bool uniformID = metal::simd_all(cityID == firstID);
    metal::float4 _e44 = {};
    if (uniformID && cityID == firstID) {
        metal::float4 leader = {};
        if (metal::simd_is_first()) {
            leader = surfaceColors[firstID];
        }
        _e44 = metal::simd_broadcast_first(leader);
    } else {
        _e44 = surfaceColors[cityID];
    }"""
        if probe:
            lookup += """
    if ((uniformID && firstID != gp.candidate) ||
        metal::any(as_type<metal::uint4>(_e44) != as_type<metal::uint4>(surfaceColors[cityID]))) {
        gp.code = 0x07000000u;
    }"""
    elif mode == "late_rgb":
        lookup += "    metal::float4 _e44 = metal::float4(0.0, 0.0, 0.0, surfaceColors[cityID].w);"
    else:
        lookup += "    metal::float4 _e44 = surfaceColors[cityID];"
    query = one(query, "    metal::float4 _e44 = material(_e39.y, surfaceColors, _buffer_sizes);", lookup)
    if probe:
        keep = "            m5_keep(gp, 5u, _e43.d);"
        scene = one(scene, keep, "            if (cityID != gp.candidate) { gp.code = 0x07000000u; }\n" + keep)
    return query, scene


def _late(helper, scene, control, probe):
    # The city call and Bounce update stay before reliefHit, even if terrain wins.
    end = "noise_tex, repeat_samp, twilight_map"
    scene = one(scene, end + ");", end + ", surfaceColors, cityID" + (", gp" if probe else "") + ");")
    if control:
        helper = helper.replace("surfaceColors[cityID].xyz", "hit_2.color.xyz")
    if probe:
        # Sticky code 7 survives m5_keep(terrain). A skipped or repeated call,
        # stale ID, stale distance or post-terrain call must invalidate the pixel.
        helper = one(helper, "    uint cityID\n) {", """    uint cityID,
    thread GP219& gp
) {
    if (((gp.code >> 24u) & 7u) != 5u || cityID != gp.city ||
        as_type<uint>(hit_2.d) != as_type<uint>(gp.cityD) || gp.consumed != 0u) {
        gp.code = 0x07000000u;
    }
    gp.consumed = 1u;""")
        if not control:
            helper = helper.replace("surfaceColors[cityID].xyz", "f3_read_rgb(gp, surfaceColors, cityID)")
            helper = """metal::float3 f3_read_rgb(thread GP219& gp, device type_15 const& surfaceColors, uint index) {
    if (index != gp.city || gp.consumed != 1u) {
        gp.code = 0x07000000u;
        return metal::float3(0.0);
    }
    gp.consumed = 2u;
    return surfaceColors[index].xyz;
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
    return helper, scene


def _outline(helper, scene):
    helper = one(helper, "metal::float3 f3_building_light(",
                 "__attribute__((noinline))\nmetal::float3 f3_building_light(")
    helper = one(helper, "    CityHit hit_2,", "    float hit_d,\n    metal::float3 hit_face,\n    metal::float4 hit_color,")
    for member in ("d", "face", "color"):
        helper = helper.replace("hit_2." + member, "hit_" + member)
    return helper, one(scene, "r_3, _e43, fp_1,", "r_3, _e43.d, _e43.face, _e43.color, fp_1,")


_COVERAGE = "        const float coverage = metal::mix(band.x * band.y, 0.35, metal::smoothstep(0.48, 2.7, footprint));"
_FAR = """        const float windowBlend = metal::smoothstep(0.48, 2.7, footprint);
        const float originalCoverage = metal::mix(band.x * band.y, 0.35, windowBlend);
        // A saturated blend alone does not prove bitwise equality under fast math.
        const bool exactFar = footprint >= 2.7f && (1.0f - windowBlend) == 0.0f &&
                              as_type<uint>(originalCoverage) == as_type<uint>(0.35f);
        const float coverage = (metal::simd_all(exactFar) && exactFar) ? 0.35f : originalCoverage;"""


def _assemble(src, mode, *, probe=False, day_probe=False):
    """Private builder for a checked 218 source or independently checked M5-ID."""
    if mode == "off":
        return src
    original = block(src, "metal::float3 building_light(\n")
    original_scene = block(src, "Bounce scene_ray(\n")
    scene = one(original_scene, "Bounce scene_ray(", "Bounce f3_scene_ray(")
    scene = one(scene, "    bool water_1,\n", "")
    scene = one(scene, "    Bounce hit_3 =", "    const bool water_1 = false;\n    Bounce hit_3 =")
    late = mode in ("late_control", "late_rgb")
    if mode in ("split", "simd_coalesce"):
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
    elif mode == "far_fp" and (day_probe or sha256(src.encode()).hexdigest() in
                               (_RT["daylight"], _RT["clear_dusk"])):
        helper = one(helper, _COVERAGE, _FAR)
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
