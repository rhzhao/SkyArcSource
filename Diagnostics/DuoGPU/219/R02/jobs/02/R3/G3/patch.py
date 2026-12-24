"""R02 / R3 GC3 + GCS3. Pure MSL transform, plus an optional assembly entry."""
from hashlib import sha256
from pathlib import Path
from textwrap import indent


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
_MARK = "// duo219 R02 GC3 glass local"
_CALL = "Bounce _e41 = scene_ray(o_3, ray_6, fp_2, dist_15, false, "


def _cut(text: str, anchor: str):
    if text.count(anchor) != 1:
        raise ValueError(f"G3 expected one {anchor!r}")
    return text.split(anchor)


def _function(src: str, signature: str) -> str:
    _, body = _cut(src, "\n" + signature + "(\n")
    end = body.index("\n}")
    return signature + "(\n" + body[:end] + "\n}"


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


def _glass(src: str, defer: bool) -> str:
    """Inline the false-water invocation after its existing optics gate.

    Keep all query bodies, their order and their original float expressions.
    Only the two lines that consume CityHit for color can be suppressed.
    """
    scene = _function(src, "Bounce scene_ray")
    _, body = _cut(scene, "\n) {\n")
    # The glass caller already returned on g.optics.x < 0.5.
    first, rest = _cut(body, "    float _e14 = g.optics.x;")
    _, rest = _cut(rest, "    float _e21 = g.canopy_origin.z;")
    core, _ = _cut(first + "    float _e21 = g.canopy_origin.z;" + rest, "    return _e114;")
    if defer:
        # A terrain hit overwrites the current choice unconditionally. In the
        # (6,6.001] clamp interval its distance need not be strictly smaller.
        shade, _ = _cut(core, "\n        }\n    }\n    float _e65")
        _, shade = _cut(shade, "        if (_e43.d < limit_6) {\n")
        if shade.count("\n") != 1 or "building_light(" not in shade or "hit_3 = Bounce" not in shade:
            raise ValueError("unexpected city shading block")
        core = _one(core, "    if (!(water_1)", """    CityHit _e43 = {};
    bool g3City = false;
    if (!(water_1)""")
        core = _one(core, "CityHit _e43 = city_ray(", "_e43 = city_ray(")
        core = _one(core, shade, """            hit_3.d = _e43.d;
            g3City = true;""")
        core = _one(core, "            hit_3 = _e89;", """            hit_3 = _e89;
            g3City = false;""")
        core = _one(core, "    float _e95 =", "    if (g3City) {\n" +
                    "\n".join(line[4:] for line in shade.splitlines()) +
                    "\n    }\n    float _e95 =")
    # Avoid hiding the caller's optic state or result with local Naga names.
    core = core.replace("_e41", "g3Limit").replace("_e25", "g3Aircraft")
    return """    Bounce _e41;
    {
        """ + _MARK + """
        const metal::float3 p_20 = o_3;
        const metal::float3 r_3 = ray_6;
        const float fp_1 = fp_2;
        const float dist_3 = dist_15;
        const bool water_1 = false;
""" + indent(core, "    ") + """        _e41 = _e114;
    }"""


def transform(src: str, mode="on") -> str:
    if mode not in ("off", "split", "on"):
        raise ValueError("GC3 expects off, split or on")
    digest = sha256(src.encode("utf-8")).hexdigest()
    if digest in _PASS:
        return src
    if digest not in _RT.values():
        raise ValueError("GC3 requires pristine A1, never another variant")
    if mode == "off":
        return src
    entry = _function(src, "metal::float3 city_reflection")
    gate = "if (((_e19 < 0.5) || (_e25 > 0.5)) || (dist_15 >= 3200.0))"
    if entry.index(gate) >= entry.index(_CALL):
        raise ValueError("GC3 glass gate drift")
    statement = "    " + _CALL + entry.split(_CALL)[1].split("\n")[0]
    return _one(src, entry, _one(entry, statement, _glass(src, mode == "on")))
