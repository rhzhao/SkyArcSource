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
_CALL = "building_light(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map)"
_ORIGINAL = "            metal::float3 _e47 = " + _CALL + ";"
_ROUTED = ("            metal::float3 _e47 = water_1\n"
           "                ? " + _CALL + "\n"
           "                : f3_" + _CALL + ";")


def transform(src: str, mode="on") -> str:
    if mode == "off":
        return src
    if mode not in ("split", "on"):
        raise ValueError("F3: unknown mode")
    digest = sha256(src.encode()).hexdigest()
    if digest in _SKIP:
        return src
    if digest not in _RT.values() or "f3_building_light" in src:
        raise ValueError("F3 requires unmodified 218 A1 RT input")
    start = src.index("metal::float3 building_light(")
    end = src.index("\n}\n", start) + 3
    original = src[start:end]
    scene = src.index("Bounce scene_ray(", end)
    scene_end = src.index("\n}\n", scene)
    if src.count(_ORIGINAL) != 1 or _ORIGINAL not in src[scene:scene_end]:
        raise ValueError("F3: missing unique scene_ray city shading site")
    if mode == "split":
        helper = original.replace("building_light(", "f3_building_light(", 1)
    else:
        helper = Path(__file__).with_name("building_light.metal").read_text(encoding="utf-8")
        signature = original.split(") {", 1)[0].replace("building_light(", "f3_building_light(", 1)
        if helper.count(signature + ") {") != 1 or helper.count("const float climate = g.climate.x;") != 1:
            raise ValueError("F3: handwritten interface or climate anchor drifted")
        # Preserve the generator's per-library constant specialization.
        if "float _e154 = 0.0f;" in original:
            helper = helper.replace("const float climate = g.climate.x;", "const float climate = 0.0f;")
        elif "float _e154 = g.climate.x;" not in original:
            raise ValueError("F3: unknown climate specialization")
    return src[:end] + "\n" + helper + src[end:].replace(_ORIGINAL, _ROUTED, 1)


def apply(root: Path):
    """Return candidate strings for integration. F3 owns no package selector."""
    root = root.resolve(strict=True)
    if (_BASE / "work").resolve(strict=True) not in root.parents:
        raise ValueError("F3: expected clone below D/work/")
    for relative in ("graphics/shaders/city_rays.wgsl", "graphics/src/apple/lighting.wgsl",
                     "graphics/src/apple/reflected_hit.metal"):
        if (root / relative).read_bytes() != (_BASE / "baseline/src218" / relative).read_bytes():
            raise ValueError("F3: clone drifted at " + relative)
    result = {"split": {}, "on": {}}
    for name, expected in _RT.items():
        filename = name + ".metal"
        data = (_BASE / "baseline/A1" / filename).read_bytes()
        if sha256(data).hexdigest() != expected:
            raise ValueError("F3: wrong A1 library " + filename)
        for mode, group in result.items():
            group[filename] = transform(data.decode(), mode)
    return result
