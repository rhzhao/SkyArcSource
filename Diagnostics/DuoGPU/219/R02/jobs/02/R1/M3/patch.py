"""Build 219 R02 · 02/M3 R1 · shared reflected-scene hit record for glass and water.

Pure text transform over the frozen 218 A1 hardware-RT libraries. No top-level
side effects. The injected block only adds a struct and three functions after
`scene_ray`; it never edits an existing function, binding or entry point.

Public API
  transform(src, mode='on') -> str
      off    original text
      split  interface only (block injected, no call site changed)
      on     inland water entry (water_radiance) calls m3_scene_ray
      sea    diagnostic: water_radiance and sea_fs both call m3_scene_ray
  inject(src, building_light_fn='building_light') -> str
      composition helper for G3/F3/F5. Returns src unchanged if the identical
      block is already there, raises ValueError on drift or a different block.
  block(src, building_light_fn='building_light') -> str   the exact block text
  apply(root, key=None)   optional; see docstring.

Glass (city_reflection) is never rewired here: G3 owns the glass patch.
"""
from hashlib import sha256
from pathlib import Path
import os

# Frozen 218 A1 libraries (D/baseline/A1.sha256).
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

BEGIN = "// ==== M3 R1 shared reflected-scene hit record · begin ===="
END = "// ==== M3 R1 shared reflected-scene hit record · end ===="

# Function texts the block depends on, hashed from D/baseline/A1/hardware.metal.
# daylight/nocturnal/night are byte-identical here; clear_dusk differs only on
# the two scene_ray extinction lines (g.atmosphere.x folded to 0.0f), which are
# normalised before hashing and re-emitted per library. _HEADS: signature only.
_ATM_LINES = ("    float _e95 = ", "    float _e102 = ")
_CANON = {
    "Bounce scene_ray": "6a96972a05996727f247f2efd1c1fa04149859b188082996d134b11c570828bd",
    "CityHit city_query": "c04804fcfd2e0c8583cfd8154e11de09650c65904d2eb62d734ac4ec5639e66e",
    "__attribute__((noinline)) metal::float2 reflectedHit": "ef822e7100e81d48a28b641d2129e67b34ca10c60a7939f6116cc8a08808369c",
    "metal::float4 material": "0e40e97a899127bea12f0cd3d3cabd5a8e1e56bccdb42348f154b59f8cf2ece8",
    "CityHit surface_hit": "1aaec8522fe87c93b9b3e8939f706cde534cc02c43d26d1063f1d9fef901195e",
    "metal::float2 reliefHit": "f944e9a71a2e646b71414b5fb15e17b21060f01f98475021b5e11a0246c996d8",
    "metal::float3 water_radiance": "12418bb8c4e0fc01c6a42bf361d3d5c697383735816c981b7bae003a3c55e68e",
}
_HEADS = {
    "Bounce flying": "ee993a8116dbf20110d0c2962633a80530e256e11335fc1c1673df1cc3196a16",
    "metal::float3 building_light": "c97a0d7a1bb8fea57747a46069f0c55dc6ed87cd528b803807300fdd9fc34b34",
    "Bounce terrainReturn": "ec4c7b457fdcdbe0c162d7a104e2f6cd95cb389c218d12b79c6174c9d2ac43c6",
}
_WATER_CALL = "    Bounce _e38 = scene_ray(p_21 + metal::float3(0.0, 0.04, 0.0), r_4, dist_4 * 0.001, dist_4, true, "
_SEA_CALL = "        Bounce _e1079 = scene_ray((_e1067.xyz + s_9.p) + metal::float3(0.0, 0.035, 0.0), rayRT, dist_17 * 0.001, dist_17, true, "


def _h(text: str) -> str:
    return sha256(text.encode()).hexdigest()


def _function(src: str, head: str) -> str:
    anchor = "\n" + head + "(\n"
    if src.count(anchor) != 1:
        raise ValueError(f"M3: expected exactly one {head!r}")
    start = src.index(anchor) + 1
    end = src.index("\n}\n", start)
    return src[start:end + 2]


def _signature(fn: str) -> str:
    return fn[: fn.index(") {") + 3]


def _normalise_scene_ray(fn: str):
    """Return (normalised text, atmosphere expression)."""
    out, atm = [], set()
    for line in fn.split("\n"):
        for lead in _ATM_LINES:
            if line.startswith(lead) and line.endswith(";"):
                atm.add(line[len(lead):-1])
                line = lead + "@ATM;"
        out.append(line)
    if len(atm) != 1:
        raise ValueError("M3: scene_ray extinction lines drifted")
    expr = atm.pop()
    if expr not in ("g.atmosphere.x", "0.0f"):
        raise ValueError(f"M3: unknown extinction specialisation {expr!r}")
    return "\n".join(out), expr


def _check_anchors(src: str) -> str:
    """Verify every dependency against the frozen text. Returns ATM expression."""
    canon = _CANON
    norm, atm = _normalise_scene_ray(_function(src, "Bounce scene_ray"))
    if _h(norm) != canon["Bounce scene_ray"]:
        raise ValueError("M3: scene_ray drifted from frozen 218")
    for head, want in canon.items():
        if head == "Bounce scene_ray":
            continue
        if _h(_function(src, head)) != want:
            raise ValueError(f"M3: {head} drifted from frozen 218")
    for head, want in _HEADS.items():
        if _h(_signature(_function(src, head))) != want:
            raise ValueError(f"M3: {head} signature drifted")
    return atm


def block(src: str, building_light_fn: str = "building_light") -> str:
    """Exact M3 block for this library (parameter list copied from its scene_ray)."""
    if not building_light_fn.isidentifier():
        raise ValueError("M3: building_light_fn must be an identifier")
    atm = _check_anchors(src)
    sig = _signature(_function(src, "Bounce scene_ray"))
    params = sig[len("Bounce scene_ray("): -len(") {")]
    args = ", ".join(
        line.strip().rstrip(",").split()[-1].lstrip("&")
        for line in params.strip("\n").split("\n")
    )
    if args != ("p_20, r_3, fp_1, dist_3, water_1, g, noise_tex, repeat_samp, height_tex, "
                "twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, "
                "nativeRelief, ridge_mask, _buffer_sizes"):
        raise ValueError("M3: scene_ray parameter list drifted")
    shade = params.rstrip("\n") + ",\n    M3SceneHit h\n"
    return _TEMPLATE.replace("@SHADE_PARAMS@", shade).replace("@PARAMS@", params) \
        .replace("@ARGS@", args) \
        .replace("@ATM@", atm).replace("@BUILDING_LIGHT@", building_light_fn)


_TEMPLATE = BEGIN + """
// Resolve first, shade only the final winner. Same query order, bounds, biases
// and validity reads as scene_ray: flying -> city (reflectedHit +-0.002 m,
// equal distance lowest ID, material w >= 0.5, d < limit) -> relief (r.y <= 0.78,
// water r.y > 0, d > 6, water 0.26 m shore gate, |z| < 7750) -> extinction.
// The record is local to one call: one snapshot of nativeVehicle/nativeScene/
// nativeRelief and surfaceColors, never stored across draws or frames.
// kind: 0 sky, 1 aircraft (shaded inline as in A), 2 city, 3 terrain, 4 optics off.
// id: city surface-table index after the +-0.002 m / lowest-ID ordering, or the
// relief primitive; -1 otherwise. Only d/id/kind/weight/air live across the
// relief query; the city surface is re-decoded from material(id) of the same
// snapshot buffer at shade time (same inputs, same CityHit).
struct M3SceneHit {
    float d;
    float id;
    uint kind;
    float weight;
    metal::float3 air;
};

M3SceneHit m3_scene_hit(@PARAMS@) {
    M3SceneHit h;
    h.d = 12600.0;
    h.id = -1.0;
    h.kind = 0u;
    h.weight = 0.0;
    h.air = metal::float3(0.0);
    float _e14 = g.optics.x;
    if (_e14 < 0.5) {
        h.kind = 4u;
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
        // city_ray -> city_query(shadow = false), kept with its primitive ID.
        CityHit _e43 = CityHit {limit_6, {}, metal::float3(0.0), metal::float4(0.0)};
        float cid = -1.0;
        float _q12 = g.optics.x;
        if (!(_q12 < 0.5)) {
            metal::float2 _q39 = reflectedHit(p_20, r_3, limit_6, 0.11, nativeScene);
            if (!(_q39.y < 0.0)) {
                metal::float4 _q44 = material(_q39.y, surfaceColors, _buffer_sizes);
                if (!(_q44.w < 0.5)) {
                    _e43 = surface_hit(_q39.x, r_3, _q44);
                    cid = _q39.y;
                }
            }
        }
        if (_e43.d < limit_6) {
            h.d = _e43.d;
            h.id = cid;
            h.kind = 2u;
            h.weight = 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, _e43.d);
        }
    }
    float _e65 = h.d;
    if (((r_3.y <= 0.78) && (!(water_1) || (r_3.y > 0.0))) && (_e65 > 6.0)) {
        float _e70 = h.d;
        metal::float2 _e72 = reliefHit(p_20, r_3, _e70, 6.0, nativeRelief);
        if ((_e72.y >= 0.0) && (!(water_1) || ((p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26)))) {
            h.d = _e72.x;
            h.id = _e72.y;
            h.kind = 3u;
            h.weight = 1.0 - metal::smoothstep(8200.0, 12600.0, _e72.x);
        }
    }
    return h;
}

Bounce m3_scene_shade(@SHADE_PARAMS@) {
    if (h.kind == 4u) {
        return Bounce {12600.0, {}, metal::float3(0.0), 0.0};
    }
    Bounce hit_3 = Bounce {h.d, {}, h.air, h.weight};
    if (h.kind == 2u) {
        metal::float4 _q44 = material(h.id, surfaceColors, _buffer_sizes);
        CityHit _e43 = surface_hit(h.d, r_3, _q44);
        metal::float3 _e47 = @BUILDING_LIGHT@(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
        hit_3 = Bounce {_e43.d, {}, _e47, h.weight};
    } else if (h.kind == 3u) {
        Bounce _e89 = terrainReturn(p_20, r_3, h.d, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);
        hit_3 = _e89;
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
""" + END + "\n"


def _insert_at(src: str) -> int:
    fn = _function(src, "Bounce scene_ray")
    at = src.index(fn) + len(fn)
    if not src[at:].startswith("\n"):
        raise ValueError("M3: unexpected layout after scene_ray")
    return at + 1


def inject(src: str, building_light_fn: str = "building_light") -> str:
    """Insert the M3 block once. Identical block present -> unchanged."""
    want = block(src if BEGIN not in src else _strip(src), building_light_fn)
    n = src.count(BEGIN)
    if n == 1 and src.count(END) == 1:
        have = src[src.index(BEGIN): src.index(END) + len(END) + 1]
        if have != want:
            raise ValueError("M3: a different M3 block is already present")
        return src
    if n or END in src or "m3_scene_" in src or "M3SceneHit" in src:
        raise ValueError("M3: partial or duplicate M3 block")
    at = _insert_at(src)
    return src[:at] + "\n" + want + src[at:]


def _strip(src: str) -> str:
    if src.count(BEGIN) != 1 or src.count(END) != 1:
        raise ValueError("M3: partial or duplicate M3 block")
    a = src.index(BEGIN) - 1
    b = src.index(END) + len(END) + 1
    if src[a] != "\n":
        raise ValueError("M3: block layout drifted")
    return src[:a] + src[b:]


def _rewire(src: str, call: str, scope_head: str) -> str:
    fn = _function(src, scope_head)
    if fn.count(call) != 1 or src.count(call) != 1:
        raise ValueError(f"M3: call site in {scope_head} drifted")
    new = call.replace("scene_ray(", "m3_scene_ray(", 1)
    return src.replace(call, new, 1)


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
    out = inject(src)
    if mode in ("on", "sea"):
        out = _rewire(out, _WATER_CALL, "metal::float3 water_radiance")
    if mode == "sea":
        out = _rewire(out, _SEA_CALL, "fragment sea_fsOutput sea_fs")
    return out


_NAMES = ("hardware.metal", "daylight.metal", "clear_dusk.metal", "nocturnal.metal", "night.metal")


def apply(root: Path, key=None):
    """Optional. M3 has no selector key of its own (consumed via inject by G3/F3/F5).

    key=None: validate root and return [] without writing.
    key='<K>': write transform(...,'on') of the frozen five libraries to
    root/graphics/src/apple/bench219/<K>/<name>; refuses to overwrite.
    Only for a clone under $D/work, only when the main thread calls it.
    """
    root = Path(root).resolve()
    d = os.environ.get("D")
    if not d or Path(d, "work").resolve() not in root.parents:
        raise ValueError("M3: apply only targets a clone under $D/work")
    if key is None:
        return []
    if key not in ("G", "GS", "FS", "F", "F2", "GP"):
        raise ValueError("M3: unknown bench219 key")
    src_dir = Path(d, "baseline", "A1")
    dst = root / "graphics/src/apple/bench219" / key
    written = []
    for name in _NAMES:
        target = dst / name
        if target.exists():
            raise ValueError(f"M3: refusing to overwrite {target}")
    dst.mkdir(parents=True, exist_ok=True)
    for name in _NAMES:
        (dst / name).write_text(transform((src_dir / name).read_text(), "on"))
        written.append(str(dst / name))
    return written
