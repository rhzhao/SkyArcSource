"""Build 219 R02 · 02/M3 R3msl · shared reflected-scene hit record (glass + water).

Full standalone draft (MSL public-rule adaptation of 02/R3); R1/R2/R3 untouched. The default MSL block is
byte-identical to R2 96e544bd (F5 R2 CPU O0/O2 zero-diff), markers included. Pure text transform over the
frozen 218 A1 hardware-RT libraries, no top-level side effects.

  transform(src, mode='on') -> str
      off    frozen input verified, returned unchanged (dirty input rejected)
      split  interface only (block injected, no call site changed)
      on     inland water entry (water_radiance) calls m3_scene_ray
      sea    diagnostic only: water_radiance and sea_fs call m3_scene_ray
  inject(src, building_light_fn='building_light') -> str
      composition helper (G3/F3/F5/diag). Anchors only the functions the block
      calls. Same block already present -> unchanged; drift -> ValueError.
  block(src, building_light_fn='building_light', defer_air=False, valid_fn=None) -> str
      valid_fn (N02-R2-05, opt-in): name of a caller-supplied MSL function
      `bool NAME(float id, device type_15 const& surfaceColors,
      constant _mslBufferSizes& _buffer_sizes)` defined BEFORE the block, that
      must equal `!(material(id).w < 0.5)` for the same snapshot. Replaces only
      the validity read in m3_scene_hit; default None = original text.
  apply(root)   validates root, never writes a bench219 arm (M3 owns none).

R2 record: {d, id, kind} only across reliefHit. kind 0 sky, 1..3 aircraft part
0..2, 4 city, 5 terrain, 6 optics off. Aircraft is picked like A (parts 0..2,
a valid hardware answer replaces the previous part even on ties) and shaded
only if it is the final winner, by code derived verbatim from the library's own
flying / air_intersection. Glass (city_reflection) is never rewired: G3 owns it.
"""
import re
from hashlib import sha256
from pathlib import Path
from textwrap import dedent, indent

_RT = {
    "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",  # hardware
    "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",  # daylight
    "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",  # clear_dusk
    "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",  # nocturnal
    "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",  # night
}
_PASS = {
    "37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd",  # apple
    "799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9",  # post
}
MODES = ("off", "split", "on", "sea")
API = "M3-R3"  # unchanged public entry points; R3msl only tightens checks
CORE_REVISION = "R2-96e544bd"
# Locked public entry points (R3). selftest asserts these exact signatures.
PUBLIC = {
    "transform": "(src: str, mode: str = 'on') -> str",
    "inject": "(src: str, building_light_fn: str = 'building_light', valid_fn: str = None) -> str",
    "block": "(src: str, building_light_fn: str = 'building_light', defer_air: bool = False, valid_fn: str = None) -> str",
    "apply": "(root: pathlib.Path)",
    "function": "(src: str, head: str) -> str",
}
MSL_PUBLIC = ("struct M3SceneHit", "m3_scene_hit(<scene_ray params>)",
              "m3_scene_shade(<scene_ray params>, M3SceneHit h)", "m3_scene_ray(<scene_ray params>)")
NAMES = ("hardware.metal", "daylight.metal", "clear_dusk.metal", "nocturnal.metal", "night.metal")
BEGIN = "// ==== M3 R2 shared reflected-scene hit record · begin ===="
END = "// ==== M3 R2 shared reflected-scene hit record · end ===="

# Hashes from D/baseline/A1/hardware.metal; identical in the other four after
# normalising scene_ray's two extinction lines (clear_dusk folds them to 0.0f).
_ATM_LINES = ("    float _e95 = ", "    float _e102 = ")
# M4-R2-04 (adapted): each frozen library's own period specialisation.
_PERIOD = {
    "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877": "0.0f",  # clear_dusk folds atmosphere/climate/sun.w
}
_PERIOD_FIELDS = ("g.atmosphere.x", "g.climate.x", "g.sun.w")
# "Into the package every library is frozen": the only accepted outputs of
# transform(frozen input, mode). Anything else is refused, never warned.
_PRODUCTION = {
    "split": {
        "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9": "bde6b59f261082a13f53438b7b6dd9783035157d9b35307e9b46e70844d302fa",
        "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d": "ab98ce06824d5906f1326907c2e4565a55dba2805796d9ca254488c038932709",
        "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877": "bd085f2a845c8950af764bd86941379e1edd6ba69b6d9e8c8bf80140004d3179",
        "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896": "d64755a1e612a59a155ab5e02dc239f817fd8e56756002f8091f4f0e81cfc7d5",
        "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6": "7f740cf9d303a05bd82b7516c344d437d52f35b8e9d66a0661a55a397647839b",
    },
    "on": {
        "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9": "bc63e908e279e1a55c062be98a94e85db5740df05c3df7d84b397aa9456a51d1",
        "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d": "f8625ec4bd8bfe77cfd8fd09d80327d4448ae993e62cba8606b277f25ade7add",
        "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877": "ca64deacebf69b106cc2fde3b553306d9ed7bc881a35ec3489298fba8fcc31e6",
        "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896": "a72d0d84de6d9834b40aa2292036150154b74c8c9135d4c0030e0e83ac5c78f8",
        "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6": "6cfd932a02d06c8992a48e4c52d1182e9fa9a347f8f58d04b01ca5ff854fbdbd",
    },
    "sea": {
        "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9": "4ce6adc25070620036241cc503e4601687258ad5b406e22e5de002a114febb5f",
        "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d": "e35920016d7ffca5d16c95dcd3ad3300cb4460bdfefc0d89abe0e7430a26f623",
        "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877": "65f0f3a8fae9c0b9b7a90579604c84ac17a221975b551b4e935dc9bc1a6bf432",
        "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896": "227cbe107fee1705eb94616d0883bc385102c02234b8fbb702614a82078f08da",
        "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6": "19d19242d1d4a799af98fb48ad27a134e809957664dbc0063d34876fe1c23dc8",
    },
}

_DEPS = {
    "Bounce scene_ray": "6a96972a05996727f247f2efd1c1fa04149859b188082996d134b11c570828bd",
    "CityHit city_query": "c04804fcfd2e0c8583cfd8154e11de09650c65904d2eb62d734ac4ec5639e66e",
    "__attribute__((noinline)) metal::float2 reflectedHit": "ef822e7100e81d48a28b641d2129e67b34ca10c60a7939f6116cc8a08808369c",
    "metal::float4 material": "0e40e97a899127bea12f0cd3d3cabd5a8e1e56bccdb42348f154b59f8cf2ece8",
    "CityHit surface_hit": "1aaec8522fe87c93b9b3e8939f706cde534cc02c43d26d1063f1d9fef901195e",
    "metal::float2 reliefHit": "f944e9a71a2e646b71414b5fb15e17b21060f01f98475021b5e11a0246c996d8",
    "Bounce flying": None,            # filled below, full text
    "Bounce air_intersection": None,  # full text
}
_HEADS = {
    "metal::float3 building_light": "c97a0d7a1bb8fea57747a46069f0c55dc6ed87cd528b803807300fdd9fc34b34",
    "Bounce terrainReturn": "ec4c7b457fdcdbe0c162d7a104e2f6cd95cb389c218d12b79c6174c9d2ac43c6",
}
# Call sites are anchored only when they are rewired.
_WATER = ("metal::float3 water_radiance",
          "    Bounce _e38 = scene_ray(p_21 + metal::float3(0.0, 0.04, 0.0), r_4, dist_4 * 0.001, dist_4, true, ")
_SEA = ("fragment sea_fsOutput sea_fs",
        "        Bounce _e1079 = scene_ray((_e1067.xyz + s_9.p) + metal::float3(0.0, 0.035, 0.0), rayRT, dist_17 * 0.001, dist_17, true, ")
_ARGS = ("p_20, r_3, fp_1, dist_3, water_1, g, noise_tex, repeat_samp, height_tex, "
         "twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, "
         "nativeRelief, ridge_mask, _buffer_sizes")


def _h(text: str) -> str:
    return sha256(text.encode()).hexdigest()


def function(src: str, head: str) -> str:
    anchor = "\n" + head + "(\n"
    if src.count(anchor) != 1:
        raise ValueError(f"M3: expected exactly one {head!r}")
    start = src.index(anchor) + 1
    end = src.index("\n}\n", start)
    return src[start:end + 2]


def signature(fn: str) -> str:
    return fn[: fn.index(") {") + 3]


def _normalise_scene_ray(fn: str):
    out, atm = [], set()
    for line in fn.split("\n"):
        for lead in _ATM_LINES:
            if line.startswith(lead) and line.endswith(";"):
                atm.add(line[len(lead):-1])
                line = lead + "@ATM;"
        out.append(line)
    if len(atm) != 1 or next(iter(atm)) not in ("g.atmosphere.x", "0.0f"):
        raise ValueError("M3: scene_ray extinction lines drifted")
    return "\n".join(out), atm.pop()


def _code(text: str) -> str:
    return "\n".join(l.split("//", 1)[0] for l in text.split("\n"))


def _period_consistent(src: str, atm: str) -> None:
    """scene_ray's extinction specialisation must match the rest of the period
    chain the block shades with (terrainReturn, building_light). Rejects e.g. a
    clear_dusk scene_ray pasted into hardware/night (M4-R2-04 counterexample A)."""
    folded = atm == "0.0f"
    for head in ("Bounce terrainReturn", "metal::float3 building_light"):
        code = _code(function(src, head))
        live = any(re.search(r"(?<![\w.])" + re.escape(f) + r"(?!\w)", code) for f in _PERIOD_FIELDS)
        if folded == live:
            raise ValueError(f"M3: period chain mixed: scene_ray {atm} vs {head}")


def _anchors(src: str) -> str:
    """Verify every function the block depends on. Returns the extinction expr."""
    norm, atm = _normalise_scene_ray(function(src, "Bounce scene_ray"))
    _period_consistent(src, atm)
    for head, want in _DEPS.items():
        text = norm if head == "Bounce scene_ray" else function(src, head)
        if _h(text) != want:
            raise ValueError(f"M3: {head} drifted from frozen 218")
    for head, want in _HEADS.items():
        if _h(signature(function(src, head))) != want:
            raise ValueError(f"M3: {head} signature drifted")
    return atm


def _cut(text: str, a: str, b: str = None) -> str:
    if text.count(a) != 1 or (b is not None and text.count(b) != 1):
        raise ValueError(f"M3: anchor drift near {a[:40]!r}")
    i = text.index(a)
    return text[i:] if b is None else text[i:text.index(b)]


def _air(src: str, shade: bool = True) -> str:
    """m3_air_test / m3_flying (+ m3_air_frame / m3_air_shade) from A's own text.

    Opt-in only (defer_air=True) and the diag adapter. F5 R2 CPU -O2
    -ffp-contract=fast showed this re-expression of A's part loop contracts the
    carried bound differently (1 ULP, 1199/32768), so the default block keeps
    A's flying() untouched.
    """
    fly = function(src, "Bounce flying")
    air = function(src, "Bounce air_intersection")
    test = _cut(air, "    float _e9 = g.flap.w;", "    if (depthOnly) {")
    paint = _cut(air, "    metal::float4 _e98 = vehiclePaint(_e87.y,")
    if paint.count("_e87") != 1 or "best_1" in paint or "depthOnly" in paint:
        raise ValueError("M3: air shading tail drifted")
    paint = paint.replace("vehiclePaint(_e87.y,", "vehiclePaint(primId,")
    paint = paint.rstrip("\n").rstrip("}").rstrip("\n") + "\n"
    basis = _cut(fly, "    metal::float4 _e32 = g.body[0];", "    bool loop_init_3 = true;")
    pose = _cut(fly, "            a_6 = inv_2 * diff;", "            uint _e104 = id_2;")
    pose = indent(dedent(pose), "    ")
    loop_call = ("            Bounce _e110 = air_intersection(_e104, _e105, _e106, _e107, _e108, false, "
                 "g, vehicleColors, nativeVehicle, _buffer_sizes);")
    swaps = [
        ("Bounce flying(", "M3SceneHit m3_flying("),
        ("    Bounce hit_1,", "    M3SceneHit hit_1,"),
        ("    Bounce best_2 = {};", "    M3SceneHit best_2 = {};"),
        ("        Bounce _e28 = best_2;", "        M3SceneHit _e28 = best_2;"),
        ("            Bounce _e108 = best_2;", "            M3SceneHit _e108 = best_2;"),
        (loop_call, "            M3SceneHit _e110 = m3_air_test(_e104, _e105, _e106, _e108, "
                    "g, vehicleColors, nativeVehicle, _buffer_sizes);"),
        ("    Bounce _e114 = best_2;", "    M3SceneHit _e114 = best_2;"),
    ]
    for a, b in swaps:
        if fly.count(a) != 1:
            raise ValueError(f"M3: flying drifted near {a.strip()[:40]!r}")
        fly = fly.replace(a, b)
    if "Bounce" in fly:
        raise ValueError("M3: flying still carries Bounce")
    pick = (
        "M3SceneHit m3_air_test(\n    uint id_1,\n    metal::float3 o,\n    metal::float3 r,\n"
        "    M3SceneHit best_1,\n    constant Globals& g,\n    device type_15 const& vehicleColors,\n"
        "    metal::raytracing::primitive_acceleration_structure nativeVehicle,\n"
        "    constant _mslBufferSizes& _buffer_sizes\n) {\n" + test +
        "    // Same as A: a valid hardware answer replaces the previous part, ties included.\n"
        "    return M3SceneHit {d_9, _e87.y, id_1 + 1u};\n}\n\n"
        + fly + "\n")
    if not shade:
        return pick
    return pick + (
        "struct M3AirFrame {\n    metal::float3 o;\n    metal::float3 r;\n    metal::float3 l;\n};\n\n"
        "M3AirFrame m3_air_frame(metal::float3 diff, metal::float3 r_1, uint id_2, constant Globals& g) {\n"
        "    metal::float3 a_6 = {};\n    metal::float3 b_1 = {};\n    metal::float3 l = {};\n"
        + basis + pose + "    return M3AirFrame {a_6, b_1, l};\n}\n\n"
        "Bounce m3_air_shade(\n    uint id_1,\n    metal::float3 o,\n    metal::float3 r,\n"
        "    metal::float3 sun_1,\n    float d_9,\n    float primId,\n    constant Globals& g,\n"
        "    device type_15 const& vehicleColors,\n    constant _mslBufferSizes& _buffer_sizes\n) {\n"
        "    metal::float3 color_3 = {};\n" + paint + "}\n"
    )


_VALID_FROM = ("            metal::float4 _e44 = material(_e39.y, surfaceColors, _buffer_sizes);\n"
               "            if (!(_e44.w < 0.5) && (_e39.x < limit_6)) {\n")


def block(src: str, building_light_fn: str = "building_light", defer_air: bool = False, valid_fn: str = None) -> str:
    if not building_light_fn.isidentifier():
        raise ValueError("M3: building_light_fn must be an identifier")
    if valid_fn is not None and (not valid_fn.isidentifier() or defer_air):
        raise ValueError("M3: valid_fn must be an identifier and needs the default core")
    atm = _anchors(src)
    sig = signature(function(src, "Bounce scene_ray"))
    params = sig[len("Bounce scene_ray("): -len(") {")]
    args = ", ".join(l.strip().rstrip(",").split()[-1].lstrip("&")
                     for l in params.strip("\n").split("\n"))
    if args != _ARGS:
        raise ValueError("M3: scene_ray parameter list drifted")
    shade = params.rstrip("\n") + ",\n    M3SceneHit h\n"
    tpl = _TEMPLATE_AIR if defer_air else _TEMPLATE
    body = (tpl.replace("@AIR@", _air(src) if defer_air else "").replace("@SHADE_PARAMS@", shade)
            .replace("@PARAMS@", params).replace("@ARGS@", args).replace("@ATM@", atm)
            .replace("@BUILDING_LIGHT@", building_light_fn))
    if valid_fn is not None:
        if body.count(_VALID_FROM) != 1:
            raise ValueError("M3: validity anchor drifted")
        body = body.replace(_VALID_FROM, "            if (" + valid_fn + "(_e39.y, surfaceColors, _buffer_sizes) && (_e39.x < limit_6)) {\n")
    head = BEGIN if not defer_air else BEGIN + " (defer_air, experimental, blocked by F5 O2)"
    if valid_fn is not None:
        head = BEGIN + " (valid_fn=" + valid_fn + ")"
    return head + "\n" + body + END + "\n"


_TEMPLATE_AIR = """// Resolve first, shade only the final winner. Same order, bounds, biases and
// validity read as scene_ray: aircraft parts 0..2 -> reflectedHit (+-0.002 m,
// equal distance lowest ID) -> material(id).w >= 0.5 && d < limit -> reliefHit
// (r.y <= 0.78, water r.y > 0, d > 6, water 0.26 m shore gate, |z| < 7750).
// Local to one call, one snapshot of nativeVehicle / nativeScene / nativeRelief /
// surfaceColors / vehicleColors. Never stored across draws or frames.
// kind: 0 sky, 1..3 aircraft part 0..2, 4 city, 5 terrain, 6 optics off.
// id: the hardware wrapper's float primitive ID of the winner, -1 otherwise.
struct M3SceneHit {
    float d;
    float id;
    uint kind;
};

@AIR@
M3SceneHit m3_scene_hit(@PARAMS@) {
    M3SceneHit h = M3SceneHit {12600.0, -1.0, 0u};
    float _e14 = g.optics.x;
    if (_e14 < 0.5) {
        h.kind = 6u;
        return h;
    }
    float _e21 = g.canopy_origin.z;
    if (_e21 < 0.5) {
        h = m3_flying(p_20, r_3, h, g, vehicleColors, nativeVehicle, _buffer_sizes);
    }
    float reach_5 = metal::mix(500.0, 1100.0, 1.0 - metal::smoothstep(650.0, 2450.0, dist_3));
    if (!(water_1) || (metal::abs(p_20.z) < 7750.0)) {
        float _e41 = h.d;
        float limit_6 = metal::min(reach_5, _e41);
        // city_ray -> city_query(shadow = false); surface_hit only moves d.
        metal::float2 _e39 = reflectedHit(p_20, r_3, limit_6, 0.11, nativeScene);
        if (!(_e39.y < 0.0)) {
            metal::float4 _e44 = material(_e39.y, surfaceColors, _buffer_sizes);
            if (!(_e44.w < 0.5) && (_e39.x < limit_6)) {
                h = M3SceneHit {_e39.x, _e39.y, 4u};
            }
        }
    }
    float _e65 = h.d;
    if (((r_3.y <= 0.78) && (!(water_1) || (r_3.y > 0.0))) && (_e65 > 6.0)) {
        float _e70 = h.d;
        metal::float2 _e72 = reliefHit(p_20, r_3, _e70, 6.0, nativeRelief);
        if ((_e72.y >= 0.0) && (!(water_1) || ((p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26)))) {
            // reliefHit may expand a very short bound to 6.001 m, as in A.
            h = M3SceneHit {_e72.x, _e72.y, 5u};
        }
    }
    return h;
}

Bounce m3_scene_shade(@SHADE_PARAMS@) {
    Bounce hit_3 = Bounce {12600.0, {}, metal::float3(0.0), 0.0};
    if (h.kind == 6u) {
        return hit_3;
    }
    if (h.kind == 5u) {
        Bounce _e89 = terrainReturn(p_20, r_3, h.d, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);
        hit_3 = _e89;
    } else if (h.kind == 4u) {
        float reach_5 = metal::mix(500.0, 1100.0, 1.0 - metal::smoothstep(650.0, 2450.0, dist_3));
        metal::float4 _e44 = material(h.id, surfaceColors, _buffer_sizes);
        CityHit _e43 = surface_hit(h.d, r_3, _e44);
        metal::float3 _e47 = @BUILDING_LIGHT@(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
        hit_3 = Bounce {_e43.d, {}, _e47, 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, _e43.d)};
    } else if (h.kind >= 1u) {
        metal::float4 _e6 = g.origin;
        M3AirFrame part = m3_air_frame(p_20 - _e6.xyz, r_3, h.kind - 1u, g);
        hit_3 = m3_air_shade(h.kind - 1u, part.o, part.r, part.l, h.d, h.id, g, vehicleColors, _buffer_sizes);
    }
    float _e95 = @ATM@;
    float _e102 = @ATM@;
    float extinction_1 = (_e102 > 0.0) ? (3.912 / metal::max(1.0, _e95)) : 0.000035;
    float _e108 = hit_3.d;
    float _e112 = hit_3.weight;
    hit_3.weight = _e112 * metal::exp(-(_e108) * extinction_1);
    return hit_3;
}

Bounce m3_scene_ray(@PARAMS@) {
    M3SceneHit h = m3_scene_hit(@ARGS@);
    return m3_scene_shade(@ARGS@, h);
}
"""


_TEMPLATE = """// Resolve first, shade only the final winner. Same order, bounds, biases and
// validity read as scene_ray: A's own flying() (untouched, aircraft shaded in
// place exactly as A) -> reflectedHit (+-0.002 m, equal distance lowest ID) ->
// material(id).w >= 0.5 && d < limit, city weight evaluated where A does ->
// reliefHit (r.y <= 0.78, water r.y > 0, d > 6, water 0.26 m shore gate,
// |z| < 7750). Deferred: building_light (+ surface_hit) and terrainReturn.
// Local to one call, one snapshot of nativeVehicle / nativeScene / nativeRelief /
// surfaceColors / vehicleColors. Never stored across draws or frames.
// kind: 0 sky, 1 aircraft, 4 city, 5 terrain, 6 optics off. id: hardware float
// primitive ID for city / terrain, -1 otherwise (aircraft ID: diag adapter).
struct M3SceneHit {
    float d;
    float id;
    uint kind;
    float weight;
    metal::float3 air;
};

M3SceneHit m3_scene_hit(@PARAMS@) {
    M3SceneHit h = M3SceneHit {12600.0, -1.0, 0u, 0.0, metal::float3(0.0)};
    float _e14 = g.optics.x;
    if (_e14 < 0.5) {
        h.kind = 6u;
        return h;
    }
    float _e21 = g.canopy_origin.z;
    if (_e21 < 0.5) {
        Bounce _e25 = flying(p_20, r_3, Bounce {12600.0, {}, metal::float3(0.0), 0.0}, g, vehicleColors, nativeVehicle, _buffer_sizes);
        h.d = _e25.d;
        h.air = _e25.rgb;
        h.weight = _e25.weight;
        h.kind = (_e25.weight != 0.0) ? 1u : 0u;
    }
    float reach_5 = metal::mix(500.0, 1100.0, 1.0 - metal::smoothstep(650.0, 2450.0, dist_3));
    if (!(water_1) || (metal::abs(p_20.z) < 7750.0)) {
        float _e41 = h.d;
        float limit_6 = metal::min(reach_5, _e41);
        // city_ray -> city_query(shadow = false); surface_hit only moves d.
        metal::float2 _e39 = reflectedHit(p_20, r_3, limit_6, 0.11, nativeScene);
        if (!(_e39.y < 0.0)) {
            metal::float4 _e44 = material(_e39.y, surfaceColors, _buffer_sizes);
            if (!(_e44.w < 0.5) && (_e39.x < limit_6)) {
                h.d = _e39.x;
                h.id = _e39.y;
                h.kind = 4u;
                h.weight = 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, _e39.x);
            }
        }
    }
    float _e65 = h.d;
    if (((r_3.y <= 0.78) && (!(water_1) || (r_3.y > 0.0))) && (_e65 > 6.0)) {
        float _e70 = h.d;
        metal::float2 _e72 = reliefHit(p_20, r_3, _e70, 6.0, nativeRelief);
        if ((_e72.y >= 0.0) && (!(water_1) || ((p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26)))) {
            // reliefHit may expand a very short bound to 6.001 m, as in A.
            h.d = _e72.x;
            h.id = _e72.y;
            h.kind = 5u;
        }
    }
    return h;
}

Bounce m3_scene_shade(@SHADE_PARAMS@) {
    Bounce hit_3 = Bounce {12600.0, {}, metal::float3(0.0), 0.0};
    if (h.kind == 6u) {
        return hit_3;
    }
    if (h.kind == 5u) {
        Bounce _e89 = terrainReturn(p_20, r_3, h.d, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);
        hit_3 = _e89;
    } else if (h.kind == 4u) {
        metal::float4 _e44 = material(h.id, surfaceColors, _buffer_sizes);
        CityHit _e43 = surface_hit(h.d, r_3, _e44);
        metal::float3 _e47 = @BUILDING_LIGHT@(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
        hit_3 = Bounce {_e43.d, {}, _e47, h.weight};
    } else if (h.kind == 1u) {
        hit_3 = Bounce {h.d, {}, h.air, h.weight};
    }
    float _e95 = @ATM@;
    float _e102 = @ATM@;
    float extinction_1 = (_e102 > 0.0) ? (3.912 / metal::max(1.0, _e95)) : 0.000035;
    float _e108 = hit_3.d;
    float _e112 = hit_3.weight;
    hit_3.weight = _e112 * metal::exp(-(_e108) * extinction_1);
    return hit_3;
}

Bounce m3_scene_ray(@PARAMS@) {
    M3SceneHit h = m3_scene_hit(@ARGS@);
    return m3_scene_shade(@ARGS@, h);
}
"""


def _strip_block(src: str) -> str:
    if src.count(BEGIN) != 1 or src.count(END) != 1:
        raise ValueError("M3: partial or duplicate M3 block")
    a = src.index(BEGIN) - 1
    b = src.index(END) + len(END) + 1
    if src[a] != "\n":
        raise ValueError("M3: block layout drifted")
    return src[:a] + src[b:]


def _has_valid_fn(src: str, valid_fn: str) -> bool:
    head = src[: src.index("\nBounce scene_ray(\n")]
    return len(re.findall(r"\n(?:inline\s+)?bool\s+" + re.escape(valid_fn) + r"\s*\(", head)) == 1


def inject(src: str, building_light_fn: str = "building_light", valid_fn: str = None) -> str:
    """Insert the block once after scene_ray. Idempotent for the same block."""
    if valid_fn is not None and not _has_valid_fn(src, valid_fn):
        raise ValueError("M3: valid_fn must be defined before scene_ray")
    if BEGIN in src or END in src:
        base = _strip_block(src)
        want = block(base, building_light_fn, valid_fn=valid_fn)
        have = src[src.index(BEGIN): src.index(END) + len(END) + 1]
        if have != want:
            raise ValueError("M3: a different M3 block is already present")
        return src
    if "M3SceneHit" in src or "m3_scene_" in src:
        raise ValueError("M3: stray M3 symbols without a block")
    want = block(src, building_light_fn, valid_fn=valid_fn)
    fn = function(src, "Bounce scene_ray")
    at = src.index(fn) + len(fn)
    if not src[at:].startswith("\n"):
        raise ValueError("M3: unexpected layout after scene_ray")
    return src[:at + 1] + "\n" + want + src[at + 1:]


def _rewire(src: str, site) -> str:
    head, call = site
    fn = function(src, head)
    if fn.count(call) != 1 or src.count(call) != 1:
        raise ValueError(f"M3: call site in {head} drifted")
    return src.replace(call, call.replace("scene_ray(", "m3_scene_ray(", 1), 1)


def transform(src: str, mode: str = "on") -> str:
    if mode not in MODES:
        raise ValueError(f"M3: unknown mode {mode!r}")
    digest = _h(src)
    if digest in _PASS:
        return src
    if digest not in _RT:
        raise ValueError("M3: input is not one of the frozen 218 A1 RT libraries (drift or re-entry)")
    if mode == "off":
        return src
    _, atm = _normalise_scene_ray(function(src, "Bounce scene_ray"))
    if atm != _PERIOD.get(digest, "g.atmosphere.x"):
        raise ValueError("M3: library period specialisation does not match its frozen identity")
    out = inject(src)
    if mode in ("on", "sea"):
        out = _rewire(out, _WATER)
    if mode == "sea":
        out = _rewire(out, _SEA)
    if _h(out) != _PRODUCTION[mode][digest]:
        raise ValueError("M3: derived output is not the frozen production text")
    return out


def apply(root: Path):
    """M3 owns no bench219 arm key and never writes one (N02-R1-07)."""
    root = Path(root).resolve()
    base = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
    if base not in root.parents:
        raise ValueError("M3: apply only targets a clone under R02/work")
    return []


_DEPS["Bounce flying"] = "5298506d935c0669fd3307874f1a9d5f12799761836b37fe2e4969176a7004db"
_DEPS["Bounce air_intersection"] = "ecbce76863ea229a4f7fc7a28437b0261fe76e11a3f53edb14f3a6eabada876e"
