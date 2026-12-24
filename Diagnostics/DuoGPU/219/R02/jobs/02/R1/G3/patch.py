"""Build 219 R02 G3. Pure MSL transform, plus an optional assembly entry."""
from hashlib import sha256
from pathlib import Path
from textwrap import dedent, indent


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
_MARK = "// duo219 R02 G3 glass only"
_CALL = "Bounce _e41 = scene_ray(o_3, ray_6, fp_2, dist_15, false, "


def _cut(text: str, anchor: str):
    if text.count(anchor) != 1:
        raise ValueError(f"G3 expected one {anchor!r}")
    return text.split(anchor)


def _function(src: str, signature: str) -> str:
    _, body = _cut(src, "\n" + signature + "(\n")
    end = body.index("\n}")
    return signature + "(\n" + body[:end] + "\n}"


def _air(src: str) -> str:
    # Reuse the frozen expressions for both the original ray and the winner's
    # local frame. No airHit replay, no material or local float3 across queries.
    flying = _function(src, "Bounce flying")
    air = _function(src, "Bounce air_intersection")
    basis = flying[flying.index("    metal::float4 _e32"):flying.index("    bool loop_init_3")]
    pose = flying[flying.index("            a_6 = inv_2"):flying.index("            uint _e104")]
    pose = indent(dedent(pose), "    ")
    # No local sun or tail-light rotation on the intersection path.
    light = pose[pose.index("    metal::float4 _e57 = g.sun;"):pose.index("    uint _e61")]
    turn = pose[pose.index("        float _e99 = l.x;"):pose.index("    }\n")]
    pose = pose.replace(light, "    if (lighting) {\n" + indent(light, "    ") + "    }\n")
    pose = pose.replace(turn, "        if (lighting) {\n" + indent(turn, "    ") + "        }\n")
    clip = flying[flying.index("    float _e13 = best_2.d"):flying.index("    metal::float4 _e32")]
    clip = clip.replace("Bounce _e28", "G3Pick _e28")
    test = air[air.index("    float _e9 = g.flap.w"):air.index("    if (depthOnly)")]
    paint = air[air.index("    metal::float4 _e98 = vehiclePaint"):]
    paint = paint.replace("vehiclePaint(_e87.y,", "vehiclePaint(primId,")
    return """// kind 0..2 is the actual aircraft part. Primitive is the original
// float ID returned by the hardware wrapper, never a material ID.
struct G3Pick {
    float d;
    float primId;
    uint kind;
};

struct G3Frame {
    metal::float3 origin;
    metal::float3 direction;
    metal::float3 light;
};

G3Frame g3_frame(metal::float3 diff, metal::float3 r_1, uint id_2, bool lighting, constant Globals& g) {
    metal::float3 a_6, b_1;
    metal::float3 l = metal::float3(0.0);
""" + basis + pose + """    return G3Frame {a_6, b_1, l};
}

G3Pick g3_air_test(
    uint id_1, metal::float3 o, metal::float3 r, G3Pick best_1,
    constant Globals& g, device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    constant _mslBufferSizes& _buffer_sizes
) {
""" + test + """    // A valid hardware answer always replaces the previous part, even on ties.
    return G3Pick {d_9, _e87.y, id_1};
}

G3Pick g3_flying(
    metal::float3 diff, metal::float3 r_1, G3Pick best_2,
    constant Globals& g, device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    constant _mslBufferSizes& _buffer_sizes
) {
""" + clip + """    for (uint id_2 = 0u; id_2 < 3u; ++id_2) {
        G3Frame part = g3_frame(diff, r_1, id_2, false, g);
        best_2 = g3_air_test(id_2, part.origin, part.direction, best_2,
                             g, vehicleColors, nativeVehicle, _buffer_sizes);
        LOOP_IS_BOUNDED
    }
    return best_2;
}

Bounce g3_air_shade(
    uint id_1, metal::float3 o, metal::float3 r, metal::float3 sun_1,
    float d_9, float primId, constant Globals& g,
    device type_15 const& vehicleColors, constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 color_3 = {};
""" + paint + "\n\n"


# Only the scheduling and payload change. The city validity lane determines
# the terrain bound. It must be read before reliefHit, even for a losing city.
_PICK = """    const uint cityKind = 3u, terrainKind = 4u, missKind = 5u;
    G3Pick best = G3Pick {hit_3.d, -1.0f, missKind};
    if (g.canopy_origin.z < 0.5) {
        best = g3_flying(p_20 - g.origin.xyz, r_3, best, g, vehicleColors,
                         nativeVehicle, _buffer_sizes);
    }
    float reach_5 = metal::mix(500.0, 1100.0, 1.0 - metal::smoothstep(650.0, 2450.0, dist_3));
    if (!(water_1) || (metal::abs(p_20.z) < 7750.0)) {
        float limit_6 = metal::min(reach_5, best.d);
        metal::float2 city = reflectedHit(p_20, r_3, limit_6, 0.11, nativeScene);
        if (!(city.y < 0.0)) {
            float tag = surfaceColors[static_cast<uint>(city.y)].w;
            if (!(tag < 0.5) && (city.x < limit_6)) {
                best = G3Pick {city.x, city.y, cityKind};
            }
        }
    }
    if (((r_3.y <= 0.78) && (!(water_1) || (r_3.y > 0.0))) && (best.d > 6.0)) {
        metal::float2 _e72 = reliefHit(p_20, r_3, best.d, 6.0, nativeRelief);
        if ((_e72.y >= 0.0) && (!(water_1) || ((p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26)))) {
            // reliefHit can expand a very short interval to 6.001 m.
            // Match A even when the returned distance exceeds the old bound.
            best = G3Pick {_e72.x, _e72.y, terrainKind};
        }
    }

    if (best.kind == terrainKind) {
        hit_3 = terrainReturn(p_20, r_3, best.d, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);
    } else if (best.kind == cityKind) {
        metal::float4 tint = material(best.primId, surfaceColors, _buffer_sizes);
        CityHit _e43 = surface_hit(best.d, r_3, tint);
        metal::float3 _e47 = building_light(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
        hit_3 = Bounce {_e43.d, {}, _e47, 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, _e43.d)};
    } else if (best.kind < cityKind) {
        G3Frame part = g3_frame(p_20 - g.origin.xyz, r_3, best.kind, true, g);
        hit_3 = g3_air_shade(best.kind, part.origin, part.direction, part.light,
                             best.d, best.primId, g, vehicleColors, _buffer_sizes);
    }
"""


def transform(src: str, mode="on") -> str:
    """off → A, split → GS (exact scene_ray clone), on → G. No I/O."""
    if mode == "off":
        return src
    if mode not in ("split", "on"):
        raise ValueError("G3 mode must be off, split or on")
    if _MARK in src or "g3_glass_ray(" in src:
        raise ValueError("G3 already applied")
    digest = sha256(src.encode("utf-8")).hexdigest()
    if digest in _PASS:
        return src
    if digest not in _RT.values():
        raise ValueError("G3 requires an unmodified frozen 218 A1 source")
    scene = _function(src, "Bounce scene_ray")
    entry = _function(src, "metal::float3 city_reflection")
    _cut(entry, _CALL)
    left, right = _cut(src, entry)
    glass = scene.replace("Bounce scene_ray(", "Bounce g3_glass_ray(")
    if mode == "on":
        before, _ = _cut(glass, "    float _e21 = g.canopy_origin.z;")
        tail = glass[glass.index("    float _e95 = "):]
        glass = _air(src) + before + _PICK + tail
    new_entry = entry.replace(_CALL, _CALL.replace("scene_ray(", "g3_glass_ray("))
    return left + _MARK + " " + mode + "\n" + glass + "\n\n" + new_entry + right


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
