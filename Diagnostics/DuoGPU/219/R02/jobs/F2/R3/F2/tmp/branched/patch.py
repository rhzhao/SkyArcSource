"""Build 218 A1 -> F2 R3. No generated MSL is loaded at import time."""
import tempfile
from hashlib import sha256
from pathlib import Path

_LIBS = ("hardware", "daylight", "clear_dusk", "nocturnal", "night")
_SHA = (
    "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
    "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
    "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
    "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
)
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


def _schedule(src, mode, variant):
    # Literal per caller. 59 and terminal never request early work.
    old = _function(src, "facade_glass")
    glass = _replace(old, "facade_glass(\n", "facade_glass(\n    bool f2Early,\n")
    if variant == "probe":
        city = _function(src, "city_reflection")
        head, query = city.split(") {\n", 1)
        declaration = head.replace("metal::float3 city_reflection", "inline F2Hit f2_probe")
        declaration = _replace(declaration, "    metal::float3 background,\n", "")
        args = ", ".join(line.split()[-1].rstrip(",") for line in declaration.splitlines()[1:])
        query = _replace(query, "return background;", "return F2Hit{};")
        query = _replace(query, "return metal::mix(background, _e41.rgb,", "return F2Hit{_e41.rgb,")
        query = _replace(query, "dist_15)));\n}", "dist_15)), true};\n}")
        helper = """struct F2Hit {
    metal::float3 rgb;
    float weight;
    bool active;
};

""" + declaration + ") {\n" + query + """

inline metal::float3 f2_composite(metal::float3 background, F2Hit hit) {
    if (!hit.active) {
        return background;
    }
    return metal::mix(background, hit.rgb, hit.weight);
}

""" + head + ") {\n    return f2_composite(background, f2_probe(" + args + "));\n}"
        src = _replace(src, city, helper)
        call = _part(glass, "    metal::float3 _e166 = city_reflection(", "\n")
        probe = call.split("city_reflection", 1)[1].replace(", _e165,", ",")
        work = "        f2Hit = f2_probe" + probe
        glass = _replace(glass, "    bool _e18 = no_direct_sun(g);",
                         "    F2Hit f2Hit = {};\n    if (f2Early) {\n" + work
                         + "\n    }\n    bool _e18 = no_direct_sun(g);")
        glass = _replace(glass, call, "    if (!f2Early) {\n" + work +
                         "\n    }\n    metal::float3 _e166 = f2_composite(_e165, f2Hit);")
    else:
        glass = _terms(glass)
    src = _replace(src, old, glass)
    for prefix, target in (("p_42, n_12,", True), ("p_72, _e2359,", True),
                           ("p_45, n_15,", False), ("p_72, _e2847,", False)):
        literal = "true" if target and mode == "on" else "false"
        src = _replace(src, "facade_glass(" + prefix, "facade_glass(" + literal + ", " + prefix)
    return src


def _terms(glass):
    # Preserve expression trees. No zero shortcut, mad, affine folding or pruning.
    before, tail = glass.split("    float _e169 =", 1)
    prep, tail = ("    float _e169 =" + tail).split("    metal::float3 glass_2 = metal::mix(")
    expr, tail = tail.split(";\n    if (framed) {\n")
    back, expr = expr.split(", _e166 * ")
    scale, expr = expr.split(", metal::mix(faceWeight")
    weight, spec = ("metal::mix(faceWeight" + expr).split(") + ", 1)
    warm, tail = tail.split("        return glass_2 + ")
    add, tail = tail.split(";\n    }\n")
    lines, mix = tail.split("    return metal::mix(glass_2, ")
    color, joint = mix.split(", (0.67 * mullion)")
    joint = "(0.67 * mullion)" + joint.removesuffix(");\n}")
    helper = """struct F2Terms {
    metal::float3 back;
    float scale;
    float weight;
    metal::float3 spec;
    float detail;
    float edge;
};

inline F2Terms f2_terms(metal::float3 p_41, metal::float3 n_11, metal::float3 tint_3,
    float light, float fp_5, bool framed, constant Globals& g, metal::float3 eyeRay,
    metal::float3 ray_9, bool _e18, float exposure_2, float blend_1) {
""" + prep + "    F2Terms t = {" + ", ".join((back, scale, weight, spec)) + """, 0.0, 0.0};
    if (framed) {
""" + warm + """        t.detail = occupied;
        t.edge = 1.0 - fresnel;
        return t;
    }
""" + lines + "    t.detail = " + joint + ";\n    return t;\n}\n\n"
    call = "        t = f2_terms(p_41, n_11, tint_3, light, fp_5, framed, g, eyeRay, ray_9, _e18, exposure_2, blend_1);\n"
    head, city = before.split("    metal::float3 _e166 = ")
    add = add.replace("occupied", "t.detail").replace("(1.0 - fresnel)", "t.edge")
    return (helper + head + "    F2Terms t = {};\n    if (f2Early) {\n" + call +
            "    }\n    metal::float3 _e166 = " + city + "    if (!f2Early) {\n" + call +
            "    }\n    metal::float3 glass_2 = metal::mix(t.back, _e166 * t.scale, t.weight) + t.spec;\n"
            "    if (framed) {\n        return glass_2 + " + add +
            ";\n    }\n    return metal::mix(glass_2, " + color + ", t.detail);\n}")


def _power(src, mode):
    sky = _function(src, "sky_from")
    win = _function(src, "window_sky")
    core = _replace(sky, "metal::float3 sky_from(\n",
                    "inline metal::float3 f2_sky_core(\n    metal::float3 discPowers,\n    bool usePowers,\n")
    new = win
    values = []
    for component, exponent in zip("xyz", (23, 162, 920)):
        power = f"metal::pow(_e20, {exponent}.0)"
        if core.count(power) != 2:
            raise ValueError("missing sunset/day pair")
        core = core.replace(power, f"(usePowers ? discPowers.{component} : {power})")
        values.append(power.replace("_e20", "_e8"))
        new = _replace(new, values[-1], "discPowers." + component)
    new = _replace(new, "    float disc_2", "    metal::float3 discPowers = metal::float3(" +
                   ", ".join(values) + ");\n    float disc_2")
    use = "true" if mode == "on" else "false"
    new = _replace(new, "sky_from(p_40,", "f2_sky_core(discPowers, " + use + ", p_40,")
    wrapper = sky.split(") {\n")[0] + """) {
    return f2_sky_core(metal::float3(0.0), false, world, rd_6, g, noise_tex, repeat_samp, twilight_map);
}"""
    return _replace(_replace(src, sky, core + "\n\n" + wrapper), win, new)


def _build(src, mode, variant):
    if mode == "off":
        return src
    if mode not in ("split", "on") or variant not in ("probe", "strict", "power"):
        raise ValueError("unknown F2 build")
    if sha256(src.encode()).hexdigest() not in _SHA:
        raise ValueError("F2 requires unmodified A1 input")
    return _power(src, mode) if variant == "power" else _schedule(src, mode, variant)


def transform(src, mode="on"):
    return _build(src, mode, "probe")


_WGSL = {
    "graphics/shaders/district.wgsl": "60cd3366c65ef02021a84c095485d145943e42f0175b4487a4ee4c4e15253b0f",
    "graphics/shaders/scene.wgsl": "d2dbe24f5cb619be96ebd0b6208405f20aa6c7073dae9d78dda37cf3d8e82d07",
    "graphics/shaders/city_rays.wgsl": "329f24e1ddcdd907c341b2de9c08be49c0e4ceeacaeeed6d30a51421b02e78de",
    "graphics/src/apple/lighting.wgsl": "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0",
    "graphics/shaders/common.wgsl": "a391b9cc0ece34daf1cdd63d831981fe96d2d816bf30a8158b864f5d95d21efb",
}


def real(path, strict=True):
    p = Path(path).expanduser().absolute()
    try:
        if ".." in p.parts or p.is_symlink() or p.resolve(strict=strict) != p:
            raise ValueError("F2 redirected path: " + str(p))
    except (OSError, RuntimeError) as exc:
        raise ValueError("F2 inaccessible path: " + str(p)) from exc
    return p


def baseline(override=None):
    if override is not None:
        base = real(override)
    else:
        base = next((p / "baseline" for p in real(__file__).parents
                     if (p / "baseline/A1.sha256").is_file()), None)
    if base is None or not (base / "A1.sha256").is_file():
        raise ValueError("F2 baseline not found, specify --baseline <baseline>")
    for name, expected in (
        ("218", "82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6"),
        ("A1", "03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513"),
    ):
        if sha256(real(base / (name + ".sha256")).read_bytes()).hexdigest() != expected:
            raise ValueError("F2 baseline manifest drift: " + name)
    return base


def _sources(root):
    for path, expected in _WGSL.items():
        file = real(root / path)
        if file.resolve(strict=True) != file or sha256(file.read_bytes()).hexdigest() != expected:
            raise ValueError("F2 source mismatch: " + path)


def render(base, mode, build=transform):
    if mode not in ("split", "on"):
        raise ValueError("F2 needs split or on for a candidate")
    outputs = {}
    for lib, expected in zip(_LIBS, _SHA):
        name = lib + ".metal"
        raw = real(base / "A1" / name).read_bytes()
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
    real(dest, strict=False)
    if dest.exists():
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


def _install(root, mode, slot, build, override):
    if slot != "F2" or mode not in ("on", "split"):
        raise ValueError("one independent split or on group in F2 only")
    base = baseline(override)
    work = real(base.parent / "work")
    root = real(root)
    if work not in root.parents:
        raise ValueError("F2 requires a real clone under work")
    apple = real(root / "graphics/src/apple")
    _sources(root)
    return _publish(apple / "bench219" / slot, render(base, mode, build))


def apply(root: Path, mode="on", slot="F2", *, baseline_dir=None):
    return _install(root, mode, slot, transform, baseline_dir)
