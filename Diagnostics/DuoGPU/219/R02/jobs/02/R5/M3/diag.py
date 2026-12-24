"""02/M3 R4 · independent A-reference glass plane for G1 / M5 (diagnostic only).

R4 (N02-R3-04): the parent's g3_commit call is REPLACED, not followed by a
reset, so the parent's duplicate-emission rule (obs.kind != 0 -> 7) still
fires. Aircraft are no longer re-picked (m3_flying drifted 1 ULP under O2 in
F5's fixture): part / primitive / paint come from the parent's own A
observation and are accepted only if M3 independently agrees an aircraft won
at the bit-identical distance; this one field group is therefore NOT
independent and is labelled so. Retired parents (old G, GI) are refused with
no research exception (decision: no old-G entry).

R2's own 220..224 replay hook and its extraction of the retired g3_glass_ray
are removed (N02-R2-04): the only 220 diagnostic path is G1's four planes
(A-E, G-E, A-C, G-C). This module adds an optional cross-check plane in the
SAME GP219v1 encoding, independent of G3's instrumentation, and of any
candidate parent (old G, GI, or the next glass candidate):

    m3_plane(g3_a_diag_src, base, payload, manifest) -> str
        g3_a_diag_src: the parent's A-arm GP219 diagnostic library for
                       `payload` (for 220: G3 R3 probe.diagnostic(src, 'A', ...)).
        base:          the frozen A1 library it came from.
        payload:       'M5-ID' (E plane) or 'G3-MAT' (C plane).
        manifest:      the parent's plane manifest JSON path (gc3.json). The
                       input SHA must be listed under A-E / A-C; SHAs of the
                       retired parents (R2 g3.json old G, gi.json GI) are
                       always refused, as are those manifests themselves.
    Result: the same library, except that city_reflection's observation is
    overwritten by M3's independent A record after the real A call. Colour,
    bindings, entry points, replay mode (g.direction.w == 219) and encoding
    are unchanged. Marker "// duo219 GP219 M3 A glass only" identifies it.

Encoding (G3/G1 GP219v1): word0 = magic | kind << 24 | primitive (24 bit),
word1 = FP32 distance (E) or material tag (C). kind 0 no ray, 1 empty,
2/3/4 aircraft part 0/1/2, 5 city, 6 terrain, 7 rejected. C tag: city /
aircraft = table float4.w; terrain = 1 shore, 2 slope, 3 urban blend.
A record: M3 core m3_scene_hit (A's own flying() untouched). City tag
(material(id).w, only for ids in [0, 2^24)) and terrain tag are independent;
aircraft fields are the parent's (see R4 note). g3_commit (the parent's)
cross-checks every record against the real A Bounce.d of the same call.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import patch as M3  # noqa: E402

PAYLOADS = {"M5-ID": "0xe0000000u", "G3-MAT": "0xc0000000u"}
G3_MARK = "// duo219 GP219 G3 A glass only"
M3_MARK = "// duo219 GP219 M3 A glass only"
DBEGIN = "// ==== M3 R4 independent A glass record · begin ===="
DEND = "// ==== M3 R4 independent A glass record · end ===="
_CALL = "    Bounce _e41 = "
_RETIRED = ("jobs/02/R2/G3/g3.json", "jobs/02/R2/G3/gi.json", "jobs/02/R2/G1/g3.json", "jobs/02/R2/G1/gi.json")
_TERRAIN = ("    metal::float3 h_4 = p_19 + (hi * r_2);",
            "    float _e7 = bed(h_4.xz, height_tex);",
            "    float urban = 1.0 - metal::smoothstep(0.71, 1.22, metal::length((h_4.xz - metal::float2(2160.0, -2430.0)) / metal::float2(1730.0, 3370.0)));",
            "    if (((_e7 > 0.2) && (_e7 < 90.0)) && (urban > 0.0)) {",
            "    if (_e7 < 0.2) {")


def _land(base: str) -> str:
    t = M3.function(base, "Bounce terrainReturn")
    for line in _TERRAIN:
        if t.count(line + "\n") != 1:
            raise ValueError("diag: terrainReturn branch anchors drifted")
    return ("// Same branch that set terrainReturn's shade: 1 shore, 2 slope, 3 urban.\n"
            "float m3_land(metal::float3 p_19, metal::float3 r_2, float hi,\n"
            "    metal::texture2d<float, metal::access::sample> height_tex) {\n"
            + _TERRAIN[0] + "\n" + _TERRAIN[1] + "\n" + _TERRAIN[2] + "\n"
            "    float land = (_e7 < 0.2) ? 1.0f : 2.0f;\n"
            + _TERRAIN[3] + "\n        land = 3.0f;\n    }\n    return land;\n}\n\n")


def _shas(path, key):
    import json
    data = json.loads(Path(path).read_text())
    return set((data.get(key) or {}).values())


def _candidate(params: str) -> str:
    """GC3 style: build a G3Candidate and let the parent's own g3_commit check it."""
    a = M3._ARGS
    return (
        "G3Candidate m3_a_candidate(\n    thread const G3Candidate& parent," + params + ") {\n"
        "    M3SceneHit h = m3_scene_hit(" + a + ");\n"
        "    G3Candidate w = {1u, 0.0f, 0.0f, 0.0f};\n"
        "    if (h.kind == 5u) {\n"
        "        w = G3Candidate {6u, h.id, h.d, m3_land(p_20, r_3, h.d, height_tex)};\n"
        "    } else if (h.kind == 4u) {\n"
        "        bool inRange = (h.id >= 0.0f) && (h.id < 16777216.0f);\n"
        "        w = G3Candidate {5u, h.id, h.d, inRange ? material(h.id, surfaceColors, _buffer_sizes).w : -1.0f};\n"
        "    } else if (h.kind == 1u) {\n"
        "        // Aircraft fields are borrowed from the parent's A observation (not\n"
        "        // independent); M3 independently confirms the winner and distance bits.\n"
        "        // No table is read here, so no unproven ID can index one.\n"
        "        bool ok = (parent.kind >= 2u) && (parent.kind <= 4u) &&\n"
        "                  (as_type<uint>(parent.distance) == as_type<uint>(h.d));\n"
        "        w = ok ? parent : G3Candidate {7u, -1.0f, h.d, -1.0f};\n"
        "    }\n"
        "    return w;\n"
        "}\n"
    )


_COMMIT = "    g3_commit(obs, winner, _e41.d);"


def m3_plane(g3_a_diag_src: str, base: str, payload: str, manifest) -> str:
    import os
    if payload not in PAYLOADS:
        raise ValueError("diag: payload must be M5-ID or G3-MAT")
    if M3._h(base) not in M3._RT:
        raise ValueError("diag: base is not a frozen 218 A1 RT library")
    src = g3_a_diag_src
    key = "A-E" if payload == "M5-ID" else "A-C"
    digest = M3._h(src)
    root = Path(os.environ.get("D", "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02"))
    for old in _RETIRED:
        if not (root / old).exists():
            continue
        if (root / old).read_bytes() == Path(manifest).read_bytes():
            raise ValueError(f"diag: {old} is a retired parent's manifest (no old-G entry)")
        if digest in _shas(root / old, key):
            raise ValueError(f"diag: input is a retired parent's plane ({old}); do not mix with the new parent")
    if digest not in _shas(manifest, key):
        raise ValueError(f"diag: input SHA not listed under {key} in {manifest}")
    gc3 = "inline void g3_commit(" in src and "struct G3Candidate {" in src
    if "struct G3Observation {" not in src or not gc3:
        raise ValueError("diag: not a GC3-style A-arm GP219 diagnostic library (g3_commit/G3Candidate)")
    if src.count("uint word = " + PAYLOADS[payload] + " | (obs.kind << 24u) | obs.prim;") != 1:
        raise ValueError("diag: payload does not match the G3 library")
    if M3_MARK in src or DBEGIN in src:
        raise ValueError("diag: already applied")
    # Everything the M3 core calls must be the frozen text. scene_ray itself may
    # be instrumented by the parent's probe; the core is anchored on `base`.
    for head in ("Bounce flying", "Bounce air_intersection", "Bounce terrainReturn",
                 "__attribute__((noinline)) metal::float2 reflectedHit", "CityHit city_query",
                 "metal::float4 material", "CityHit surface_hit", "metal::float2 reliefHit",
                 "metal::float4 vehiclePaint"):
        if M3.function(src, head) != M3.function(base, head):
            raise ValueError(f"diag: {head} differs from base")
    if M3.signature(M3.function(src, "metal::float3 building_light")) != \
            M3.signature(M3.function(base, "metal::float3 building_light")):
        raise ValueError("diag: building_light signature differs from base")
    blk = M3.block(base)
    fn = M3.function(src, "Bounce scene_ray")
    at = src.index(fn) + len(fn) + 1
    out = src[:at] + "\n" + blk + src[at:]
    entry = M3.function(out, "metal::float3 city_reflection")
    if entry.count(_CALL) != 1 or "thread G3Observation& obs," not in entry:
        raise ValueError("diag: city_reflection glass call drifted")
    args = ("o_3, ray_6, fp_2, dist_15, false, g, noise_tex, repeat_samp, height_tex, twilight_map, "
            "vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes")
    sig = M3.signature(M3.function(base, "Bounce scene_ray"))
    params = sig[len("Bounce scene_ray("): -len(") {")]
    if entry.count(_COMMIT) != 1:
        raise ValueError("diag: GC3 commit drifted")
    # Replace the single commit: duplicate emission keeps tripping obs.kind != 0.
    hook = "    g3_commit(obs, m3_a_candidate(winner, " + args + "), _e41.d);  // M3 independent A record"
    new_entry = entry.replace(_COMMIT, hook, 1)
    funcs = (DBEGIN + "\n" + _land(base) + _candidate(params) + DEND + "\n\n")
    at = out.index(entry)
    out = out[:at] + funcs + new_entry + out[at + len(entry):]
    for mark in (G3_MARK, "// duo219 GP219 GC3 A glass only"):
        if mark in out:
            return out.replace(mark, M3_MARK, 1)
    return out.replace("struct G3Observation {", M3_MARK + "\nstruct G3Observation {", 1)
