"""Standalone glass control. No use of the terrain patch or G3."""
import importlib.util
from pathlib import Path


def _core():
    spec = importlib.util.spec_from_file_location("f4_r5_core", Path(__file__).with_name("core.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _block(src, mode, barrier) -> str:
    """Material only. G3 installs this in its glass terrain winner, never in water."""
    c = _core()
    if not c._active(src, mode):
        return ""
    material = c._edit(c._func(src, "terrainReturn"), "Bounce terrainReturn(", "Bounce f4GlassReturn(")
    if mode == "on":
        bed = c._part(material, "    float _e7 = bed(h_4.xz,", "    metal::float3 n_30 = ")
        material = c._edit(material, bed, """    F4BedCross heights = f4GlassBed(h_4.xz, height_tex);
    float _e7 = heights.h;
    float dx = heights.dx;
    float dz = heights.dz;
""")
        marker = "    float sun_2 = {};"
        material = c._edit(material, marker, """    if (water) {
        return terrainReturn(p_19, r_2, hi, water, g, noise_tex, repeat_samp, height_tex, ridge_mask);
    }
""" + marker)
        dead = c._part(material, "    bool _e76 = period_has(PERIOD_SUNSET_RIDGES, g);",
                       "    metal::float3 _e120 = sunColor(g);")
        if dead.count("ridge_mask.sample(") != 1 or "if ((water && _e76)" not in dead:
            raise ValueError("glass water branch drift")
        material = c._edit(material, dead, "")
        material = c._edit(material, "Bounce f4GlassReturn(", "inline Bounce f4GlassReturn(")
        cross = c._msl("glass")
        if barrier:
            cross = c._edit(cross, "float rounded =", "volatile float rounded =", 4)
        material = cross + "\n\n" + material
    return material


def glass_block(src: str, mode="on") -> str:
    return _block(src, mode, False)


def guard_order(src, material, caller):
    c = _core()
    original = c._func(src, "terrainReturn")
    if src.count(material) != 1 or src.count(caller) != 1 or not (
        src.index(original) + len(original) <= src.index(material)
        and src.index(material) + len(material) <= src.index(caller)
    ):
        raise ValueError("need terrainReturn definition, glass block, then caller")


def _transform(src, mode, barrier):
    """Only the frozen glass caller. No edits to water, G3 or the F4 materials."""
    c = _core()
    if not c._active(src, mode):
        return src
    ray = c._func(src, "scene_ray")
    glass_ray = c._edit(ray, "Bounce scene_ray(", "Bounce f4GlassRay(")
    glass_ray = c._edit(glass_ray, " = terrainReturn(", " = f4GlassReturn(")
    glass_ray = c._edit(glass_ray, "f4GlassReturn(p_20, r_3, _e72.x, water_1,", "f4GlassReturn(p_20, r_3, _e72.x, false,")
    material = _block(src, mode, barrier)
    city = c._func(src, "city_reflection")
    call = "scene_ray(o_3, ray_6, fp_2, dist_15, false,"
    city_glass = c._edit(city, call, call.replace("scene_ray(", "f4GlassRay("))
    result = c._edit(src, city, material + "\n\n" + glass_ray + "\n\n" + city_glass) + f"\n// duo219 F4-R5 glass {mode}\n"
    guard_order(result, material, glass_ray)
    return result


def transform(src: str, mode="on") -> str:
    return _transform(src, mode, False)


def transform_volatile(src: str, mode="on") -> str:
    return _transform(src, mode, True)


def apply(root: Path):
    # Host fast-math address counterexample. Source transforms are for audit only.
    raise ValueError("R5 Glass and GlassVolatile quarantined: use A")
