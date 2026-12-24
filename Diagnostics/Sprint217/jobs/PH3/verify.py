"""Text-only verification, no rendering or shader compilation. Run python3 -B verify.py."""
from hashlib import sha256
import json
from pathlib import Path
import re

from patch import KEYS, apply

ROOT = Path(__file__).resolve().parents[2]
DEFS = re.compile(r"^\S[^\n]* (\w+)\(\n.*?^\}", re.M | re.S)
GUARD = r"g\.origin\.w == 0\.0f"
FALLBACK = re.compile(r"\(" + GUARD + r"(?: && !no_direct_sun\(g\))?\) \? [^;\n]*? : ")
RETURN = re.compile(r"^    if \(" + GUARD + r"(?: && part_1 == 0\.0f)?\) return [^;\n]*;\n", re.M)
FIXED = re.compile(r"^.*(?:discard_fragment|metal::(?:dfdx|dfdy|fwidth)\(|\[\[(?:vertex_id|buffer|texture|stage_in|position|depth|sampler)).*$", re.M)


def require(cond, message):
    if not cond:
        raise ValueError(message)


def definitions(s):
    result = {}
    for m in DEFS.finditer(s):
        require(m[1] not in result, f"duplicate definition {m[1]}")
        result[m[1]] = m[0]
    return result


def reduce_mirror(s, key):
    # origin.w = 1 in Uniforms::mirror. Reduce only the three recognized
    # inserted guard shapes, then require exact recovery of the input.
    suffix = f"\n// PH3 DIAGNOSTIC ONLY {key}\n"
    require(s.endswith(suffix), "wrong key/tag")
    s = s[:-len(suffix)]
    s = RETURN.sub("", s)
    s = s.replace("} else if (!(g.origin.w == 0.0f)) {", "} else {")
    s = FALLBACK.sub("", s)
    s = re.sub(r"(float direct_\d+ = _e\d+ \* )\((s_\d+\.occlusion\.y)\);", r"\1\2;", s)
    return s


def expected(hills):
    clouds = {"air_fs": 1, "skin_fs": 1, "tree_fs": 1, "landscape": 1, "sea_fs": 1, hills: 1}
    terrain = {"ground_radiance": 1, hills: 1}
    return {
        "sun_rt": {"city_query": 2, "building_eclipse": 1, "detail_sun": 1},
        "terrain_light": terrain, "terrain_unlit": terrain,
        "city_rt": {"city_query": 2}, "city_retry": {"city_query": 1},
        "detail_rt": {"detail_sun": 1}, "relief_rt": {"building_eclipse": 1},
        "tree_shadow": {"canopy_visibility": 1}, "cloud_shadow": clouds,
        "city_shadow": {"district_shadow": 1, "town_sun": 1},
        "air_shadow": {"flight_sun": 1, "fuselage_sun": 1},
        "ridge_shadow": {"building_eclipse": 1},
        "ground_fill": {"ground_radiance": 1},
        "all_shadow": {
            "canopy_visibility": 1, "town_sun": 1, "district_shadow": 1,
            "building_eclipse": 1, "flight_sun": 1, "fuselage_sun": 1,
            "detail_sun": 1, "tree_fs": 2, "sea_fs": 2, "landscape": 6,
            "air_fs": 2, "skin_fs": 2, hills: 3,
        }
    }


def digest(s):
    return sha256(s.encode("utf-8")).hexdigest()


def rejects(s, k):
    try:
        apply(s, k)
    except ValueError:
        return
    raise ValueError(f"unexpected success for {k}")


def verify(path):
    src = path.read_text(encoding="utf-8")
    base = definitions(src)
    for fn in ("mirror_land_fs", "mirror_ridge_fs", "facade_clip_fs", "land_fs", "facade_fs",
               "ridge_fs", "terrain_fs", "solar_depth", "leaf_fs", "land_vs", "sea_vs",
               "reflectedHit", "city_ray", "reefHit", "scene_ray", "terrainReturn", "city_reflection"):
        require(fn in base, f"missing {fn}")
    spec = expected("terra_hills" if "terra_hills" in base else "hills")
    require(set(KEYS) == set(spec), "unexpected variant list")
    fixed = FIXED.findall(src)
    results = {}
    rejects(src, "invalid-key")
    rejects(src.replace("if (shadow) {", "if (shadow == true) {"), "sun_rt")
    for key in KEYS:
        out = apply(src, key)
        rejects(out, key)
        require(out == apply(src, key), "non-deterministic replay")
        require(reduce_mirror(out, key) == src, f"{key}: changed mirror fallback")
        require(FIXED.findall(out) == fixed, f"{key}: changed discard, interface or derivative")
        now = definitions(out)
        require(now.keys() == base.keys(), "function set changed")
        delta = {f: now[f].count("g.origin.w == 0.0f") for f in base if now[f] != base[f]}
        require(delta == spec[key], f"{key} unexpected changed functions or guard counts {delta}")
        require(now["city_query"].split("reflectedHit(", 1)[1] ==
                base["city_query"].split("reflectedHit(", 1)[1], "changed reflected hit")
        for line in out.splitlines():
            if "g.origin.w == 0.0f" in line:
                require(line.count("(") == line.count(")") and line.count("?") == line.count(" : "),
                        f"{key}: unbalanced guard {line}")
        no_tag = out.split("// PH3 DIAGNOSTIC ONLY ")[0]
        results[key] = {"sha256": digest(out), "changed_guard_counts": delta,
                        "body_sha256": digest(no_tag)}
    require(len({v["body_sha256"] for v in results.values()}) == len(KEYS), "duplicate diagnostic body")
    return {"sha256": digest(src), "definitions": len(base),
            "protected_lines": len(fixed), "variants": results}


if __name__ == "__main__":
    frame = (ROOT / "frozen/graphics/src/apple/frame.rs").read_text()
    require("origin: s.p.extend(0.).to_array()" in frame and "rev.origin[3] = 1.;" in frame,
            "unknown origin.w convention")
    require(all(y - 2 < 0 for y in (-1.0, 0.0, 1.0)), "invalid sentinel")
    data = {}
    for family in ("baseline", "proof/M03stable"):
        for lib in ("clear_dusk", "daylight", "hardware"):
            name = f"{family}/{lib}.metal"
            data[name] = verify(ROOT / name)
    print(json.dumps({"scope": "text only", "source_root": str(ROOT), "runs": len(data)*len(KEYS),
                      "status": "passed", "libraries": data}, ensure_ascii=False, indent=2))
