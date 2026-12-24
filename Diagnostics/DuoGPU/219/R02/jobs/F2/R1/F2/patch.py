"""Build 218 A1 -> F2 R1. No generated MSL is loaded at import time."""
from hashlib import sha256
from pathlib import Path
from textwrap import dedent, indent

_LIBS = ("hardware", "daylight", "clear_dusk", "nocturnal", "night")
_SHA = (
    "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
    "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
    "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
    "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
)
_SIDE = "    if (((k_6 >= 1.0) && (k_6 <= 5.0)) && (metal::abs(n_12.y) < 0.58)) {\n"
_TOWER = "metal::float3 _e2365 = facade_glass(p_72, _e2359, _e2360, light_5 * _e2361, footprint_1, material_1 == 37.0,"
_WINDOW = """        return f2_window(a_8, p_42, fp_6, n_12, light_1, k_6, near_2, c_19, w,
            g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors,
            nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
"""


def _replace(s, old, new):
    if s.count(old) != 1:
        raise ValueError("F2 expected one anchor: " + old[:75])
    return s.replace(old, new, 1)


def _function(src, name):
    key = "metal::float3 " + name + "(\n"
    if src.count(key) != 1:
        raise ValueError("F2 expected one definition: " + name)
    start = src.index(key)
    return src[start:src.index("\n}", start) + 2]


def _part(s, first, end):
    i = s.index(first)
    return s[i:s.index(end, i + len(first))]


def _stage(block):
    return indent(dedent(block), "    ").rstrip("\n")


def _module(glass, wall, compact):
    # Splice the current library's own blocks. In particular clear_dusk has
    # literal sunlight and cloud values that must never come from hardware.
    params = _part(glass, "    metal::float3 p_41,", "\n) {")
    resources = params[params.index("    constant Globals& g,"):]
    first_angle = "    float _e169 = sat(metal::abs(metal::dot(eyeRay, n_11)));"
    solar_angle = """    metal::float4 _e180 = g.sun;
    float _e183 = sat(metal::dot(ray_9, _e180.xyz));"""
    if first_angle not in glass or solar_angle not in glass:
        raise ValueError("F2 angular terms drifted")
    slots = {
        "glass_parameters": params,
        "resources": resources,
        "environment": _part(glass, "    metal::float3 _e28 =", "    metal::float3 _e166 =").rstrip(),
        "angle_parameters": ("    float _e169, float _e183" if compact
                             else "    metal::float3 eyeRay, metal::float3 ray_9"),
        "angles_before": first_angle + "\n" + solar_angle if compact else "",
        "view_after": "" if compact else first_angle,
        "sun_after": "" if compact else solar_angle,
        "angle_arguments": "_e169, _e183" if compact else "eyeRay, ray_9",
        "finish_glass": _part(glass, "    float _e198 =", "\n}"),
        "coverage": _stage(_part(wall, "        metal::float2 tangent =", "        metal::float4 _e463 =")),
        "lighting": _stage(_part(wall, "        metal::float4 _e463 =", "        if ((a_8.w - k_6)")),
        "frontage": _stage(wall[wall.index("        float _e654 ="):]),
    }
    module = Path(__file__).with_name("f2.metal.in").read_text(encoding="utf-8")
    for name, code in slots.items():
        module = _replace(module, "@" + name, code)
    if "@" in module:
        raise ValueError("F2 unexpanded template")
    return module


def transform(src: str, mode="on") -> str:
    if mode == "off":
        return src
    if mode not in ("split", "on"):
        raise ValueError("F2 mode must be off, split or on")
    if "f2_curtain(" in src or sha256(src.encode("utf-8")).hexdigest() not in _SHA:
        raise ValueError("F2 needs a pristine Build 218 A1 hardware library")
    glass = _function(src, "facade_glass")
    paving = _function(src, "district_paving")
    wall = _part(paving, _SIDE, "\n    } else {")[len(_SIDE):] + "\n"
    module = _module(glass, wall, mode == "on")
    modified = _replace(paving, _SIDE + wall, _SIDE + _WINDOW)
    modified = _replace(modified, "    metal::float3 glass = {};\n", "")
    out = _replace(src, paving, module + "\n" + modified)
    # Leave the original facade_glass definition and its non-CBD callers alone.
    return _replace(out, _TOWER, _TOWER.replace("facade_glass(", "f2_curtain("))


def apply(root: Path):
    """Optional main-thread assembler. Never invoked by transform or on import."""
    d = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
    work = (d / "work").resolve(strict=True)
    root = Path(root).resolve(strict=True)
    apple = root / "graphics/src/apple"
    if work != d / "work" or work not in root.parents or apple.resolve(strict=True) != apple:
        raise ValueError("F2 requires a real clone under D/work")
    source = root / "graphics/shaders/district.wgsl"
    if sha256(source.read_bytes()).hexdigest() != "60cd3366c65ef02021a84c095485d145943e42f0175b4487a4ee4c4e15253b0f":
        raise ValueError("F2 district shader is not frozen 218")
    dest = apple / "bench219/F2"
    if dest.resolve() != dest or dest.exists() or dest.is_symlink():
        raise ValueError("F2 refuses redirection or duplicate assembly")
    outputs = {}
    for lib, expected in zip(_LIBS, _SHA):
        file = lib + ".metal"
        raw = (d / "baseline/A1" / file).read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise ValueError("F2 input mismatched: " + file)
        src = raw.decode()
        outputs[file] = transform(src).encode()
    dest.mkdir(parents=True)
    for file, data in outputs.items():
        with (dest / file).open("xb") as stream:
            stream.write(data)
