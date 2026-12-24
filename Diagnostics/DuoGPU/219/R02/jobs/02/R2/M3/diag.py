"""02/M3 R2 · A/G dual-path glass hit diagnostic adapter for G1 / M5.

Diagnostic only. Never part of a formal or timing library.

For the SAME glass ray (city_reflection's o_3, ray_6, fp_2, dist_15, water=false)
in the same fragment invocation it records, per path:
    d     winner distance (float, exact)
    id    the hardware wrapper's float primitive ID (city table index after the
          +-0.002 m / equal-distance lowest-ID ordering, relief or aircraft
          primitive), -1 none. Exact in float below 2^24 (5.8 M city triangles).
    mat   same-snapshot material word: material(id).w for city (class + octa
          normal), vehiclePaint(id).w for aircraft, 0 otherwise
    kind  0 sky, 1..3 aircraft part 0..2, 4 city, 5 terrain, 6 optics off,
          -1 path absent (library without G3)
plus the REAL outputs of both shading paths: scene_ray(...).d and
g3_glass_ray(...).d, so the records are tied to the code that actually ran.
No RGB is used anywhere.

A path: M3 R2 m3_scene_hit (derived from the frozen scene_ray/flying/
air_intersection text, independent of G3). G path: G3's own pick code,
copied verbatim from g3_glass_ray between its kind declaration and its first
shading branch. Any drift of either anchor -> ValueError.

Python API
  inject(src, base=None)      add M3 core (if absent) + structs + functions;
                              base = frozen A1 text when src is G1-instrumented
  hook_gp219(src, base)       G1 composition: GP219 gains `M3DiagPair m3`,
                              city_reflection fills it before its glass call,
                              gp219_pack emits word sel when g.direction.w is
                              219 + sel (sel 1..5 -> 220..224); 219 keeps GP.
  words(sel)                  what each replay holds (RG32Float, exact floats)
CLI
  python3 -B diag.py compare W1 W2 W3 W4 W5 --size WxH [--limit N]
      W<sel> raw little-endian float32 RG pairs (x = A, y = G) per pixel, as
      read back from the replay of that sel. Exit 0 identical, 1 differences,
      2 bad input. Distances and IDs are compared bit-for-bit.
"""
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import patch as M3  # noqa: E402

DBEGIN = "// ==== M3 R2 A/G glass hit diagnostic · begin ===="
DEND = "// ==== M3 R2 A/G glass hit diagnostic · end ===="
G_FROM = "    const uint cityKind = 3u, terrainKind = 4u, missKind = 5u;"
G_TO = "\n    if (best.kind == terrainKind) {"
WORDS = {1: "id", 2: "d", 3: "mat", 4: "kind", 5: "real Bounce.d (scene_ray, g3_glass_ray)"}

_TYPES = """struct M3DiagHit {
    float d;
    float id;
    float mat;
    float kind;
};
struct M3DiagPair {
    M3DiagHit a;
    M3DiagHit g;
    float ad;
    float gd;
};
inline metal::float2 m3_diag_word(thread const M3DiagPair& p, uint sel) {
    switch (sel) {
        case 1u: return metal::float2(p.a.id, p.g.id);
        case 2u: return metal::float2(p.a.d, p.g.d);
        case 3u: return metal::float2(p.a.mat, p.g.mat);
        case 4u: return metal::float2(p.a.kind, p.g.kind);
        default: return metal::float2(p.ad, p.gd);
    }
}
"""


def _gp(src: str) -> bool:
    return " scene_ray(\n    thread GP219& gp,\n" in src


def _has_g3(src: str) -> bool:
    return "\nBounce g3_glass_ray(\n" in src


def _g_pick(src: str) -> str:
    fn = M3.function(src, "Bounce g3_glass_ray")
    if fn.count(G_FROM) != 1 or fn.count(G_TO) != 1:
        raise ValueError("diag: G3 pick anchors drifted; adapter needs an update")
    body = fn[fn.index(G_FROM): fn.index(G_TO)]
    for need in ("reflectedHit(", "reliefHit(", "best = G3Pick {", "g3_flying("):
        if need not in body:
            raise ValueError(f"diag: G3 pick lost {need!r}")
    for banned in ("terrainReturn(", "building_light(", "g3_air_shade(", "hit_3 ="):
        if banned in body:
            raise ValueError(f"diag: G3 pick block now shades ({banned})")
    return body


def _funcs(src: str, base: str) -> str:
    sig = M3.signature(M3.function(src, "Bounce scene_ray"))
    params = sig[len("Bounce scene_ray("): -len(") {")]
    if _gp(src):  # G1 threads GP219 through scene_ray; keep its own params out.
        params = params.replace("\n    thread GP219& gp,", "", 1)
    if ", ".join(l.strip().rstrip(",").split()[-1].lstrip("&")
                 for l in params.strip("\n").split("\n")) != M3._ARGS:
        raise ValueError("diag: scene_ray parameter list drifted")
    args = M3._ARGS
    gp_arg = "gpScratch, " if _gp(src) else ""
    gp_decl = "    GP219 gpScratch = {};\n" if _gp(src) else ""
    mat = ("    float mat = (k >= 1.0 && k <= 3.0) ? vehiclePaint(id, vehicleColors, _buffer_sizes).w\n"
           "        : ((k == 4.0) ? material(id, surfaceColors, _buffer_sizes).w : 0.0);\n")
    if "M3SceneHit m3_flying(" in src:
        raise ValueError("diag: core built with defer_air; use the default core")
    out = M3._air(base, shade=False) + "\n" + (
        "M3DiagHit m3_diag_record(float d, float id, float k,\n"
        "    device type_15 const& vehicleColors, device type_15 const& surfaceColors,\n"
        "    constant _mslBufferSizes& _buffer_sizes) {\n" + mat +
        "    return M3DiagHit {d, id, mat, k};\n}\n\n"
        "M3DiagHit m3_diag_a_pick(" + params + ") {\n"
        "    M3SceneHit h = m3_scene_hit(" + args + ");\n"
        "    float k = float(h.kind);\n"
        "    float id = h.id;\n"
        "    if (h.kind == 1u) {\n"
        "        // A shades aircraft in place and keeps no ID; re-pick parts for the ID only.\n"
        "        // -2 marks a re-pick whose distance is not bit-equal to A's (contraction drift).\n"
        "        M3SceneHit a = m3_flying(p_20, r_3, M3SceneHit {12600.0, -1.0, 0u, 0.0, metal::float3(0.0)}, g, vehicleColors, nativeVehicle, _buffer_sizes);\n"
        "        k = float(a.kind);\n"
        "        id = (a.d == h.d) ? a.id : -2.0;\n"
        "    }\n"
        "    return m3_diag_record(h.d, id, k, vehicleColors, surfaceColors, _buffer_sizes);\n}\n\n"
    )
    if _has_g3(src):
        out += (
            "M3DiagHit m3_diag_g_pick(" + params + ") {\n"
            "    Bounce hit_3 = Bounce {12600.0, {}, metal::float3(0.0), 0.0};\n"
            "    float _e14 = g.optics.x;\n"
            "    if (_e14 < 0.5) {\n        return M3DiagHit {12600.0, -1.0, 0.0, 6.0};\n    }\n"
            + ("    GP219 gp = {};  // scratch for G1-threaded calls, never encoded\n"
               if _gp(src) and "(gp, " in _g_pick(src) else "")
            + _g_pick(src) +
            "    float k = (best.kind < cityKind) ? float(best.kind + 1u)\n"
            "        : ((best.kind == cityKind) ? 4.0 : ((best.kind == terrainKind) ? 5.0 : 0.0));\n"
            "    float id = (k == 0.0) ? -1.0 : best.primId;\n"
            "    return m3_diag_record(best.d, id, k, vehicleColors, surfaceColors, _buffer_sizes);\n}\n\n"
        )
    g_rec = ("m3_diag_g_pick(" + args + ")" if _has_g3(src)
             else "M3DiagHit {-1.0, -1.0, -1.0, -1.0}")
    gd = ("g3_glass_ray(" + args + ").d" if _has_g3(src) else "-1.0")
    out += (
        "M3DiagPair m3_diag_glass_pair(" + params + ") {\n" + gp_decl +
        "    M3DiagPair p;\n"
        "    p.a = m3_diag_a_pick(" + args + ");\n"
        "    p.g = " + g_rec + ";\n"
        "    p.ad = scene_ray(" + gp_arg + args + ").d;\n"
        "    p.gd = " + gd + ";\n"
        "    return p;\n}\n"
    )
    return out


_UNTOUCHED = ("Bounce flying", "Bounce air_intersection", "metal::float4 material",
              "CityHit surface_hit", "metal::float2 reliefHit")


def _core(src: str, base: str) -> str:
    """M3 core built from the frozen base, inserted after src's scene_ray.

    G1 threads `thread GP219& gp` through reflectedHit/scene_ray, so M3's own
    anchors cannot be read from src. They are read from `base` (the frozen A1
    library src came from) and the functions the core calls are checked equal.
    """
    if M3.BEGIN in src:
        return src
    if base is None:
        return M3.inject(src)
    if M3._h(base) not in M3._RT:
        raise ValueError("diag: base is not a frozen 218 A1 RT library")
    for head in _UNTOUCHED:
        if M3.function(src, head) != M3.function(base, head):
            raise ValueError(f"diag: {head} differs from base")
    for head in ("metal::float3 building_light", "Bounce terrainReturn"):
        if M3.signature(M3.function(src, head)) != M3.signature(M3.function(base, head)):
            raise ValueError(f"diag: {head} signature differs from base")
    rh = M3.function(src, "__attribute__((noinline)) metal::float2 reflectedHit")
    rh = "\n".join(l for l in rh.split("\n") if "gp." not in l and "thread GP219& gp," not in l)
    if rh != M3.function(base, "__attribute__((noinline)) metal::float2 reflectedHit"):
        raise ValueError("diag: reflectedHit changed beyond GP219 counters")
    blk = M3.block(base)
    if _gp(src):
        a = "        metal::float2 _e39 = reflectedHit(p_20,"
        b = "    M3SceneHit h = M3SceneHit {12600.0, -1.0, 0u, 0.0, metal::float3(0.0)};\n"
        if blk.count(a) != 1 or blk.count(b) != 1:
            raise ValueError("diag: core anchors drifted")
        blk = blk.replace(a, a.replace("reflectedHit(", "reflectedHit(gpScratch, "))
        blk = blk.replace(b, b + "    GP219 gpScratch = {};  // never encoded\n")
    fn = M3.function(src, "Bounce scene_ray")
    at = src.index(fn) + len(fn) + 1
    return src[:at] + "\n" + blk + src[at:]


def inject(src: str, base: str = None) -> str:
    """Add M3 core (if absent) + diag types/functions. Refuses a second copy."""
    if DBEGIN in src or "M3DiagPair" in src:
        raise ValueError("diag: already present")
    out = _core(src, base)
    if M3.BEGIN not in out:
        raise ValueError("diag: M3 core missing")
    # Types (and m3_diag_word) must precede GP219 if G1 is present.
    anchor = "struct GP219 {" if "struct GP219 {" in out else M3.BEGIN
    if out.count(anchor) != 1:
        raise ValueError("diag: type anchor drift")
    out = out.replace(anchor, DBEGIN + " types\n" + _TYPES + anchor, 1)
    entry = M3.function(out, "metal::float3 city_reflection")
    at = out.index(entry)
    return out[:at] + DBEGIN + "\n" + _funcs(out, base if base is not None else src) + DEND + "\n\n" + out[at:]


_PACK = "    if (mode != 219.0f) return color;"
_PACK_NEW = ("    if (mode >= 219.5f && mode <= 224.5f) {\n"
             "        return metal::float4(m3_diag_word(gp.m3, uint(mode - 219.0f + 0.5f)), 0.0f, 1.0f);\n"
             "    }\n" + _PACK)
_GPSTRUCT = "struct GP219 { uint bits; uint winner; uint candidates; float weight; };"


def hook_gp219(src: str, base: str) -> str:
    """Compose with G1's GP219 library (with or without G3). Diagnostic replay only."""
    if src.count(_GPSTRUCT) != 1 or src.count(_PACK) != 1:
        raise ValueError("diag: G1 GP219 anchors drifted")
    out = inject(src, base)
    out = out.replace(_GPSTRUCT, _GPSTRUCT[:-3] + " M3DiagPair m3; };", 1)
    out = out.replace(_PACK, _PACK_NEW, 1)
    entry = M3.function(out, "metal::float3 city_reflection")
    callee = "g3_glass_ray(" if _has_g3(out) else "scene_ray("
    lines = [l for l in entry.split("\n") if l.startswith("    Bounce _e41 = " + callee)]
    if len(lines) != 1 or " thread GP219& gp," not in entry:
        raise ValueError("diag: city_reflection glass call drifted")
    call = ("    gp.m3 = m3_diag_glass_pair(o_3, ray_6, fp_2, dist_15, false, g, noise_tex, repeat_samp, "
            "height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, "
            "nativeRelief, ridge_mask, _buffer_sizes);")
    new_entry = entry.replace(lines[0], call + "\n" + lines[0], 1)
    return out.replace(entry, new_entry, 1)


# ---------------------------------------------------------------- offline
def _read(path, n):
    raw = Path(path).read_bytes()
    if len(raw) != n * 8:
        raise ValueError(f"{path}: {len(raw)} bytes, expected {n * 8}")
    return raw


def compare(files, w, h, limit=20):
    n = w * h
    planes = {sel: _read(f, n) for sel, f in zip(range(1, 6), files)}
    stats = {"pixels": n, "kind": 0, "id": 0, "d_bits": 0, "mat": 0,
             "a_vs_real": 0, "g_vs_real": 0, "g_absent": 0}
    where = []
    for i in range(n):
        o = i * 8
        a = {sel: planes[sel][o:o + 4] for sel in planes}
        g = {sel: planes[sel][o + 4:o + 8] for sel in planes}
        akind = struct.unpack("<f", a[4])[0]
        gkind = struct.unpack("<f", g[4])[0]
        if gkind == -1.0:
            stats["g_absent"] += 1
        bad = []
        if a[4] != g[4]:
            bad.append("kind")
        if a[1] != g[1]:
            bad.append("id")
        if a[2] != g[2]:
            bad.append("d_bits")
        if a[3] != g[3]:
            bad.append("mat")
        if 5 in planes:
            if a[5] != a[2] and akind != 6.0:
                bad.append("a_vs_real")
            if gkind != -1.0 and g[5] != g[2] and gkind != 6.0:
                bad.append("g_vs_real")
        for b in bad:
            stats[b] += 1
        if bad and len(where) < limit:
            where.append((i % w, i // w, bad, akind, gkind,
                          struct.unpack("<f", a[1])[0], struct.unpack("<f", g[1])[0],
                          struct.unpack("<f", a[2])[0], struct.unpack("<f", g[2])[0]))
    return stats, where


def main(argv):
    if len(argv) < 2 or argv[1] != "compare":
        print(__doc__)
        return 2
    try:
        args = argv[2:]
        size = args[args.index("--size") + 1]
        limit = int(args[args.index("--limit") + 1]) if "--limit" in args else 20
        files = [a for a in args if not a.startswith("--") and a not in (size, str(limit))]
        if len(files) not in (4, 5):
            raise ValueError("need W1..W4 (and optionally W5)")
        w, h = (int(x) for x in size.lower().split("x"))
        stats, where = compare(files, w, h, limit)
    except (ValueError, IndexError, OSError) as e:
        print("diag input error:", e)
        return 2
    print(stats)
    for row in where:
        print("diff x=%d y=%d %s kindA=%g kindG=%g idA=%g idG=%g dA=%r dG=%r" % (row[0], row[1], ",".join(row[2]), *row[3:]))
    differs = any(stats[k] for k in ("kind", "id", "d_bits", "mat", "a_vs_real", "g_vs_real"))
    return 1 if differs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
