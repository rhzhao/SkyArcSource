"""Build 218 A1 -> independent F4 or G3 height reuse trials. No global edits."""
from hashlib import sha256
from pathlib import Path
from textwrap import dedent, indent
import re

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
HERE = Path(__file__).resolve().parent
HASHES = {
    "hardware": "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
    "daylight": "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
    "clear_dusk": "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
    "nocturnal": "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    "night": "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
}
UNTOUCHED = (
    "37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd",
    "799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9",
)


def _active(src, mode):
    if mode == "off":
        return False
    if mode not in ("split", "on"):
        raise ValueError("F4 mode must be off, split or on")
    digest = sha256(src.encode()).hexdigest()
    if digest in UNTOUCHED:
        return False
    if digest not in HASHES.values():
        raise ValueError("F4 requires unmodified Build 218 A1 (drift or double patch)")
    return True


def _edit(src, old, new, count=1):
    if not old or src.count(old) != count:
        raise ValueError(f"F4 anchor drift: {old[:70]!r}")
    return src.replace(old, new)


def _func(src, name):
    head = re.findall(r"^(?:inline |fragment )?[\w:]+ " + re.escape(name) + r"\(\n", src, re.M)
    if len(head) != 1:
        raise ValueError("F4 function drift: " + name)
    start = src.index(head[0])
    return src[start:src.index("\n}", start) + 2]


def _part(src, begin, end):
    if src.count(begin) != 1:
        raise ValueError("F4 block drift: " + begin)
    i = src.index(begin)
    return src[i:src.index(end, i)]


def _msl(name):
    return (HERE / (name + ".metal")).read_text(encoding="utf-8").rstrip()


def _reflection(src, mode):
    original = _func(src, "terrainReturn")
    if mode == "split":
        material = "inline " + _edit(original, "Bounce terrainReturn(", "Bounce f4TerrainMaterial(")
    else:
        climate = re.findall(r"float _e206 = (g\.climate\.x|0\.0f);", original)
        if len(climate) != 1:
            raise ValueError("unknown climate specialization")
        material = _edit(_msl("reflection"), "g.climate.x", climate[0])
    wrapper = original.split(") {\n")[0] + """) {
    return f4TerrainMaterial(p_19, r_2, hi, water, g, noise_tex, repeat_samp, height_tex, ridge_mask);
}"""
    return _edit(src, original, material + "\n\n" + wrapper)


def _ridges(src, mode):
    old = _func(src, "hills")
    if mode == "on":
        group = _part(src, "metal::float3 crags(\n", "metal::float3 moon_water(\n")
        src = _edit(src, group, _msl("ridges") + "\n\n")
        night = re.findall(r"bool _e31 = (at_night\(g?\));", old)
        if len(night) != 1:
            raise ValueError("unknown night specialization")
        hills = _edit(_msl("hills"), "at_night(g)", night[0])
    else:
        # Keep both derivative sites in their baseline control flow for split.
        core = _edit(old, "metal::float4 hills(", "inline metal::float4 f4HillsOriginal(")
        hills = core + "\n\n" + old.split(") {\n")[0] + """) {
    return f4HillsOriginal(s_21, g, noise_tex, repeat_samp, twilight_map, sky_volume,
                           nativeScene, surfaceColors, blocks, _buffer_sizes);
}"""
    return _edit(src, old, hills)


# All material decisions and mirror clip tests consume the same primitive's
# local coordinates. Compute the footprint before clip and divergent paths.
def _footprints(src):
    for entry, surface, callee, arg in (
        ("ridge_fs", "s_5", "hills", "s_5"),
        ("mirror_ridge_fs", "s_6", "hills", "s_6"),
        ("mirror_land_fs", "s_7", "landscape", "s_7"),
        ("land_fs", "s_8", "landscape", "s_8"),
        ("facade_fs", "s_16", "landscape", "_e4"),
        ("facade_clip_fs", "s_17", "landscape", "_e13"),
        ("terrain_fs", "s_18", "landscape", "_e4"),
    ):
        original = _func(src, entry)
        line = next(x for x in original.splitlines() if x.startswith("    const Surface " + surface + " = "))
        updated = _edit(original, line, line + f"""
    metal::float3 f4Width = metal::fwidth({surface}.local);
    float f4Footprint = metal::max(0.01, metal::length(f4Width));""")
        updated = _edit(updated, f"{callee}({arg}, g,", f"{callee}({arg}, f4Footprint, g,")
        src = _edit(src, original, updated)
    return src


_SPLIT = """inline void f4Slopes(
    Surface s_22, metal::float3 p_72, thread metal::float3& n_27, thread metal::float3& c_23,
    float footprint_1, float dist_16, thread float& vis_3, constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex, metal::sampler repeat_samp,
    device type_15 const& blocks, constant _mslBufferSizes& _buffer_sizes
) {
    float exposed = 1.0;
"""


def _land(src, mode):
    old = _func(src, "landscape")
    land = _edit(old, "    float exposed = 1.0;\n", "")
    branch = _part(land, "            float _e1088 = fbm(", "\n            if ((dist_16 > 2170.0)")
    call = ("            f4Slopes(s_22, p_72, n_27, c_23, footprint_1, dist_16, vis_3, g, "
            "noise_tex, repeat_samp, blocks, _buffer_sizes);")
    if mode == "split":
        slopes = _SPLIT + indent(dedent(branch), "    ") + "\n}"
    else:
        # In the handwritten path each entry evaluates the footprint before
        # divergence. The original runway, blend, and common tail stay in place.
        land = _edit(land, "    Surface s_22,\n", "    Surface s_22,\n    float footprint_1,\n")
        land = _edit(land, """    metal::float3 _e54 = metal::fwidth(s_22.local);
    float footprint_1 = metal::max(0.01, metal::length(_e54));
""", "")
        land = _edit(land, "hills(s_22, g,", "hills(s_22, footprint_1, g,", 2)
        slopes = _msl("slopes")
    land = _edit(land, branch, call)
    return _edit(src, old, slopes + "\n\n" + land)


def transform(src: str, mode="on") -> str:
    if not _active(src, mode):
        return src
    src = _reflection(src, mode)
    src = _land(_ridges(src, mode), mode)
    if mode == "on":
        src = _footprints(src)
    return src + f"\n// duo219 F4 {mode}\n"


def transform_serial(src: str) -> str:
    """Extra control, all handwritten code except the dual-chain fBm loop."""
    if not _active(src, "on"):
        return src
    src = transform(src)
    pair = _func(src, "f4Octaves")
    serial = pair.split(") {\n")[0] + """) {
    float a = fbm(u, tex, smp);
    float b = fbm(v, tex, smp);
    return metal::float2(a, b);
}"""
    return _edit(_edit(src, pair, serial), "// duo219 F4 on", "// duo219 F4 serial")


def transform_glass(src: str, mode="on") -> str:
    """G3 single-variable control on A. Never stack with G, GS or F4."""
    if not _active(src, mode):
        return src
    ray = _func(src, "scene_ray")
    glass_ray = _edit(ray, "Bounce scene_ray(", "Bounce f4GlassRay(")
    glass_ray = _edit(glass_ray, " = terrainReturn(", " = f4GlassReturn(")
    material = _edit(_func(src, "terrainReturn"), "Bounce terrainReturn(", "Bounce f4GlassReturn(")
    if mode == "on":
        bed = _part(material, "    float _e7 = bed(h_4.xz,", "    metal::float3 n_30 = ")
        material = _edit(material, bed, """    F4BedCross heights = f4GlassBed(h_4.xz, height_tex);
    float _e7 = heights.h;
    float dx = heights.dx;
    float dz = heights.dz;
""")
        material = _msl("glass") + "\n\n" + material
    city = _func(src, "city_reflection")
    call = "scene_ray(o_3, ray_6, fp_2, dist_15, false,"
    city_glass = _edit(city, call, call.replace("scene_ray(", "f4GlassRay("))
    return _edit(src, city, material + "\n\n" + glass_ray + "\n\n" + city_glass) + f"\n// duo219 F4-glass {mode}\n"


def apply(root: Path):
    """Optional staging for the integrator. No selector edits, never overwrite."""
    root = Path(root).resolve(strict=True)
    if (D / "work") not in root.parents or not (root / "Cargo.toml").is_file():
        raise ValueError("expected a clone under D/work")
    dest = root / "graphics/src/apple/bench219"
    if not dest.parent.is_dir() or dest.resolve() != dest:
        raise ValueError("invalid clone or redirected bench219")
    products = {}
    for arm, mode in (("F4S", "split"), ("F4", "on")):
        if (dest / arm).exists() or (dest / arm).is_symlink():
            raise FileExistsError(dest / arm)
        for lib, expected in HASHES.items():
            name = lib + ".metal"
            data = (D / "baseline/A1" / name).read_bytes()
            if sha256(data).hexdigest() != expected:
                raise ValueError("A1 drift: " + name)
            products[dest / arm / name] = transform(data.decode(), mode)
    for path, text in products.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as out:
            out.write(text)
