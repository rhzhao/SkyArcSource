"""Optional winner-only replacement for G1's split GP diagnostics, never a shipping arm."""
from pathlib import Path
import runpy

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
G1 = D/"jobs/02/R1/G1/patch.py"

# High nibble E disambiguates these from G1 D|flags,weight. No hash or float ID.
# kind 0: no scene ray, 1: emitted miss, 2..4: air part, 5 city, 6 terrain, 7 invalid.
M5 = """// duo219 GP219 M5-ID-v1. One final winner per opaque receiver.
struct GP219 { uint code; uint candidate; float d; };
inline void m5_begin(thread GP219& gp, bool water) {
    gp.code = gp.code == 0u ? ((water ? 0x08000000u : 0u) | 0x01000000u) : 0x07000000u;
    gp.d = 0.0f;
}
inline void m5_keep(thread GP219& gp, uint kind, float d) {
    if (gp.candidate > 0x00ffffffu || ((gp.code >> 24u) & 7u) == 7u) {
        gp.code = 0x07000000u;
        return;
    }
    gp.code = (gp.code & 0x08000000u) | (kind << 24u) | gp.candidate;
    gp.d = d;
}
inline metal::float4 gp219_pack(thread const GP219& gp, float mode, metal::float4 color) {
    if (mode != 219.0f) return color;
    return metal::float4(as_type<float>(0xe0000000u | gp.code), gp.d, 0.0f, 1.0f);
}

"""


def one(src, key, value):
    if src.count(key) != 1:
        raise ValueError(f"M5 anchor drift: {key!r}")
    return src.replace(key, value)


def transform(src: str, mode="on") -> str:
    if mode == "off":
        return src
    if mode not in ("on","split") or "GP219" in src:
        raise ValueError("M5 needs pristine 218 source and off/split/on")
    g1 = runpy.run_path(str(G1))
    # G1 checks each of the five frozen input SHA256s before any replacement.
    s = g1["transform"](src, "split")
    if mode == "split":
        return s
    if ("gp219_pack(gp, g.direction.w, " not in s or "mode != 219.0f" not in g1["HEADER"]
            or "[[color(1)]]" in s):
        raise ValueError("M5 requires G1 v2 color(0) replay")
    s = one(s, g1["HEADER"], "")
    s = one(s, "metal::float2 airHit(\n", M5+"metal::float2 airHit(\n")
    for name in ("airHit","air_intersection","flying","reliefHit"):
        s = one(s, f" {name}(\n", f" {name}(\n    thread GP219& gp,\n")
    # depthOnly's independent local must not overwrite the main reflection.
    s = one(s, "Bounce _e264 = air_intersection(id_6",
            "GP219 m5Depth = {};\n            Bounce _e264 = air_intersection(m5Depth, id_6")
    for start in ("_e87 = airHit(", "_e110 = air_intersection(",
                  "_e25 = flying(", "_e72 = reliefHit("):
        s = one(s, start, start+"gp, ")
    for name in ("airHit","reliefHit"):
        i = s.index("metal::float2 "+name+"(\n")
        j = s.index("\n}", i)
        ret = "    return metal::float2(hit.distance, float(hit.primitive_id));"
        s = s[:i]+one(s[i:j], ret, "    gp.candidate = hit.primitive_id;\n"+ret)+s[j:]
    # Capture *after* the original narrow coplanar query, before float conversion.
    ret = "    return metal::float2(closest, float(index));"
    s = one(s, ret, "    gp.candidate = index;\n"+ret)
    for key, stmt in (
        ("    float _e21 = g.canopy_origin.z;", "m5_begin(gp, water_1);"),
        ("    metal::float4 _e98 = vehiclePaint(_e87.y,", "m5_keep(gp, 2u + id_1, d_9);"),
        ("            metal::float3 _e47 = building_light(p_20,", "m5_keep(gp, 5u, _e43.d);"),
        ("            hit_3 = _e89;", "m5_keep(gp, 6u, _e72.x);"),
        ("        CityHit _e308 = city_ray(gp, p_59", "m5_begin(gp, true);"),
        ("        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);", "m5_keep(gp, 5u, _e308.d);"),
    ):
        s = one(s, key, key[:len(key)-len(key.lstrip())]+stmt+"\n"+key)
    return s


def apply(root: Path):
    """No shared hooks. Assembly explicitly chooses G1 GP *or* M5 for its separate copy."""
    root = root.resolve(strict=True)
    if (D/"work").resolve() not in root.parents or not (root/"graphics/src/apple").is_dir():
        raise ValueError("M5 only supports a clone under D/work")
    return None


def id_host_sources(root: Path):
    """Optional isolated clone only. Return preflighted G1 host bodies for the integrator.
    No writes, no monkey-patching G1, no accepting a mixture of D and E libraries.
    """
    apply(root)
    apple = root.resolve(strict=True)/"graphics/src/apple"
    g1 = runpy.run_path(str(G1))
    for lib in g1["LIBS"]:
        name = lib+".metal"
        p = apple/"bench219/GP"/name
        if p.resolve() != p or p.read_text() != transform((D/"baseline/A1"/name).read_text()):
            raise ValueError("expected exact M5-ID source "+name)
    names = {edit[0] for edit in g1["host_edits"]()}
    for name in names | {"gp219.rs","lab218.rs"}:
        p = apple/name
        if p.is_symlink() or p.resolve() != p or (p.exists() and
                (p.stat().st_nlink != 1 or name == "gp219.rs")):
            raise ValueError("unsafe or already installed host "+name)
    if "fn lib_origin(" not in (apple/"lab218.rs").read_text():
        raise ValueError("C03 required")
    out = g1["host_sources"]({n:(apple/n).read_text() for n in names})
    if "MTLPixelFormat::RG32Float" not in out["gp219.rs"]:
        raise ValueError("G1 host must match v2 RG32Float replay")
    return out
