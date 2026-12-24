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
MODES = ("off", "split", "on", "late_control", "late_rgb")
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


def _late(scene, control, probe):
    # Keep the original hardware query, distance limits, and face decode.
    # Only the private glass clone is specialized. Never use a packed ID.
    start = scene.index("        CityHit _e43 = city_ray(")
    end = scene.index("\n    }\n    float _e65", start)
    gp = "gp, " if probe else ""
    record = "                m5_keep(gp, 5u, _e43.d);\n" if probe else ""
    tint = ("surfaceColors[cityID]" if control else
            "metal::float4(0.0, 0.0, 0.0, surfaceColors[cityID].w)")
    # _e14 checked optics on entry. surface_hit uses only .w for face/tag.
    body = f"""        const metal::float2 rawCity = reflectedHit({gp}p_20, r_3, limit_6, 0.11, nativeScene);
        if (rawCity.y >= 0.0) {{
            cityID = static_cast<uint>(rawCity.y);
            const metal::float4 cityTint = {tint};
            if (!(cityTint.w < 0.5) && (rawCity.x < limit_6)) {{
                _e43 = surface_hit(rawCity.x, r_3, cityTint);
{record}                hit_3.d = _e43.d;
                cityWins = true;
            }}
        }}"""
    scene = scene[:start] + body + scene[end:]
    scene = one(scene, "    float reach_5 =", """    CityHit _e43 = {};
    uint cityID = 0u;
    bool cityWins = false;
    float reach_5 =""")
    scene = one(scene, "            hit_3 = _e89;", "            hit_3 = _e89;\n            cityWins = false;")
    return one(scene, "    float _e95 =", """    if (cityWins) {
        metal::float3 _e47 = f3_building_light(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map, surfaceColors, cityID);
        hit_3 = Bounce {_e43.d, {}, _e47, 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, _e43.d)};
    }
    float _e95 =""")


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
    if late:
        scene = _late(scene, mode == "late_control", probe)
        if mode == "late_control":
            helper = helper.replace("surfaceColors[cityID].xyz", "hit_2.color.xyz")
    else:
        scene = one(scene, " = building_light(", " = f3_building_light(")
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
    result = {mode: {} for mode in MODES if mode != "off"}
    for name, expected in _RT.items():
        filename = name + ".metal"
        src = checked(_BASE / "baseline/A1" / filename, expected)
        for mode, group in result.items():
            group[filename] = transform(src, mode)
    return result
