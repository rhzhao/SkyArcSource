"""Build 218 A1 -> F2 R2. No generated MSL is loaded at import time."""
import tempfile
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


def _driver(glass, compact, name):
    signature = _part(glass, "metal::float3 facade_glass(", "    metal::float3 environment")
    signature = signature.replace("facade_glass(", name + "(")
    rays = _part(glass, "    metal::float4 _e8 =", "    bool _e18 =")
    light = _part(glass, "    bool _e18 =", "    metal::float3 _e28 =")
    view = _part(glass, "    float _e169 =", "    float fresnel =")
    fresnel = "    float fresnel = f2_fresnel(_e169);\n"
    sun = _part(glass, "    metal::float4 _e180 =", "    float gloss_1 =")
    gloss = "    float gloss_1 = f2_gloss(_e18, _e183, fp_5);\n"
    # No eyeRay use after reflect + dot on the compact path. In sunset,
    # gloss is zero and the sun dot is not requested.
    env = """    F2Environment horizon = f2_environment(p_41, ray_9, exposure_2, g,
        noise_tex, repeat_samp, height_tex, twilight_map);
"""
    query = """    metal::float3 _e166 = f2_trace(p_41, n_11, ray_9, fp_5, horizon.sky,
        g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors,
        nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
"""
    finish = """    return f2_finish_glass(p_41, n_11, tint_3, light, fp_5, framed, g,
        exposure_2, horizon.blend, _e166, fresnel, gloss_1);
}"""
    if compact:
        guarded = "    float _e183 = _e18 ? 0.0 : sat(metal::dot(ray_9, g.sun.xyz));\n"
        return signature + rays + view + light + env + guarded + query + fresnel + gloss + finish
    return signature + rays + light + env + query + view + fresnel + sun + gloss + finish


def _module(glass, wall, compact):
    resources = _part(glass, "    constant Globals& g,", "\n) {")
    slots = {
        "resources": resources,
        "wall_resources": resources,
        "drivers": _driver(glass, False, "facade_glass") + "\n\n" +
                   _driver(glass, compact, "f2_curtain"),
        "environment": _part(glass, "    metal::float3 _e28 =", "    metal::float3 _e166 =").rstrip(),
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
    out = _replace(src, glass + "\n\n" + paving, module + "\n" + modified)
    return _replace(out, _TOWER, _TOWER.replace("facade_glass(", "f2_curtain("))


_WGSL = {
    "graphics/shaders/district.wgsl": "60cd3366c65ef02021a84c095485d145943e42f0175b4487a4ee4c4e15253b0f",
    "graphics/shaders/scene.wgsl": "d2dbe24f5cb619be96ebd0b6208405f20aa6c7073dae9d78dda37cf3d8e82d07",
    "graphics/shaders/city_rays.wgsl": "329f24e1ddcdd907c341b2de9c08be49c0e4ceeacaeeed6d30a51421b02e78de",
    "graphics/src/apple/lighting.wgsl": "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0",
    "graphics/shaders/common.wgsl": "a391b9cc0ece34daf1cdd63d831981fe96d2d816bf30a8158b864f5d95d21efb",
}
_SLOTS = {"F2": "on", "FS": "split"}


def baseline(override=None):
    if override is not None:
        base = Path(override).expanduser().resolve(strict=True)
    else:
        base = next((p / "baseline" for p in Path(__file__).resolve().parents
                     if (p / "baseline/A1.sha256").is_file()), None)
    if base is None or not (base / "A1.sha256").is_file():
        raise ValueError("F2 baseline not found, specify --baseline <baseline>")
    for name, expected in (
        ("218", "82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6"),
        ("A1", "03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513"),
    ):
        if sha256((base / (name + ".sha256")).read_bytes()).hexdigest() != expected:
            raise ValueError("F2 baseline manifest drift: " + name)
    return base


def _sources(root):
    for path, expected in _WGSL.items():
        file = root / path
        if file.resolve(strict=True) != file or sha256(file.read_bytes()).hexdigest() != expected:
            raise ValueError("F2 source mismatch: " + path)


def render(base, mode, build=transform):
    if mode not in _SLOTS.values():
        raise ValueError("F2 needs split or on for a candidate")
    outputs = {}
    for lib, expected in zip(_LIBS, _SHA):
        name = lib + ".metal"
        raw = (base / "A1" / name).read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise ValueError("F2 library mismatch: " + name)
        outputs[name] = build(raw.decode(), mode).encode()
    return outputs


def fingerprints(outputs):
    if set(outputs) != {name + ".metal" for name in _LIBS}:
        raise ValueError("F2 requires exactly five libraries")
    return {name: sha256(data).hexdigest() for name, data in outputs.items()}


def _publish(dest, outputs):
    """Private staging. Failed staging stays quarantined per SSD retention rules."""
    expected = fingerprints(outputs)
    if dest.resolve() != dest or dest.exists() or dest.is_symlink():
        raise ValueError("F2 refuses redirection or duplicate assembly")
    dest.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(dir=dest.parent, prefix="." + dest.name + "-pending-"))
    try:
        for name, data in outputs.items():
            with (stage / name).open("xb") as stream:
                stream.write(data)
        actual = fingerprints({p.name: p.read_bytes() for p in stage.iterdir()})
        if actual != expected:
            raise ValueError("F2 staged digest mismatch")
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(dest)
        stage.rename(dest)
    except Exception as exc:
        raise RuntimeError(f"F2_GROUP_FAILED {dest.name} retained={stage}") from exc
    return expected


def apply(root: Path, mode="on", slot="F2"):
    """Main thread only. FS is optional and must be explicitly reserved for F2."""
    if slot not in _SLOTS or _SLOTS[slot] != mode:
        raise ValueError("F2 expects (on,F2) or (split,FS)")
    base = baseline()
    work = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
    root = Path(root).resolve(strict=True)
    apple = root / "graphics/src/apple"
    if (base.parent != work.parent or work.resolve(strict=True) != work or
            work not in root.parents or apple.resolve(strict=True) != apple):
        raise ValueError("F2 requires a real clone under D/work")
    _sources(root)
    return _publish(apple / "bench219" / slot, render(base, mode))
