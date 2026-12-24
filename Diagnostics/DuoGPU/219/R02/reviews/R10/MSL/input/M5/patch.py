"""Optional winner-only replacement for G1's split GP diagnostics, never a shipping arm."""
from pathlib import Path
import json
import re
from hashlib import sha256

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
LIBS = ("hardware","daylight","clear_dusk","nocturnal","night")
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


# Frozen G1 v2 thread plumbing. No executable imports from other jobs.
HEADER = """// duo219 GP219-v1: reuse the original color(0) in a diagnostic-only replay.
struct GP219 { uint bits; uint winner; uint candidates; float weight; };
inline metal::float4 gp219_pack(thread const GP219& gp, float mode, metal::float4 color) {
    if (mode != 219.0f) return color;
    uint flags = 0xd0000000u | gp.bits | (gp.winner << 19u) | (gp.candidates << 24u);
    // The high nibble keeps the bit pattern finite and normal in RG32Float.
    return metal::float4(as_type<float>(flags), gp.weight, 0.0f, 1.0f);
}

"""
CHAIN = ('reflectedHit', 'city_query', 'city_ray', 'scene_ray', 'water_radiance',
         'city_reflection', 'facade_glass', 'district_paving', 'kovik_surface',
         'night_scene', 'hills', 'landscape')
# The secondary draw stops immediately after sky. Transparent draws neither
# write depth nor label the underlying receiver. Mirror callers still pass an
# empty thread-local value, but never encode it in their outputs.
PSO = {'air':'air_vs', 'skin':'air_vs', 'deck':'deck_vs', 'facade':'facade_vs',
       'land':'land_vs', 'town':'settlement_vs', 'ridge':'ridge_vs', 'sea':'sea_vs',
       'grove':'grove_vs', 'sky':'sky_vs', 'traffic':'traffic_vs'}
FRAG = {key: {'land':'terrain', 'town':'land', 'grove':'tree'}.get(key,key)+'_fs' for key in PSO}
MIRROR = ('mirror_ridge_fs','mirror_land_fs','facade_clip_fs')


def _split(src, arm):
    s = src
    # Only thread-local arguments. The non-reflection callers consume no tag
    # and must not contaminate landscape's values (notably town_sun).
    s = one(s, '__attribute__((noinline)) metal::float2 reflectedHit(',
            HEADER + '__attribute__((noinline)) metal::float2 reflectedHit(')
    extra = {"G": ("g3_glass_ray","g3_air_test","g3_flying"), "GS": ("g3_glass_ray",),
             "F": ("f1_forward","f1_landscape"), "FS": ("f1_forward","f1_landscape"),
             "F2": ("f2_curtain","f2_window"), "M3": ("m3_scene_hit","m3_scene_ray")}
    chain = CHAIN + extra.get(arm, ())
    for name in chain:
        s = one(s, f' {name}(\n', f' {name}(\n    thread GP219& gp,\n')
    for name in chain:
        s = wire(s, name)
    for start in ('CityHit _e60 = city_query(gp, p_24', 'CityHit _e41 = city_ray(gp, o_4',
                  'CityHit _e446 = city_ray(gp, origin_1'):
        s = one(s, start, 'GP219 gpUnused = {};\n    ' + start.replace('(gp,', '(gpUnused,'))
    for name in (*FRAG.values(), *MIRROR):
        key = f'fragment {name}Output {name}(\n'
        if s.count(key) != 1:
            raise ValueError('GP219 missing ' + name)
        pos = s.index('\n) {\n', s.index(key)) + 5
        end = s.index('\n}', pos)
        body = s[pos:end]
        if name not in MIRROR:
            ret = 'return ' + name + 'Output { '
            lines = [line for line in body.splitlines() if ret in line]
            if not lines:
                raise ValueError('GP219 no output ' + name)
            for line in lines:
                if not line.endswith(' };'):
                    raise ValueError('GP219 unexpected return ' + line)
                expr = line.split(ret)[1][:-3]
                new = line.replace(ret + expr, ret + 'gp219_pack(gp, g.direction.w, ' + expr + ')')
                body = one(body, line, new)
        s = s[:pos] + '    GP219 gp = {};\n' + body + s[end:]
    if "// duo219 " in src:
        s = one(s, HEADER, HEADER.replace("// duo219 ", "// "))
    return s


def wire(s, name):
    # Definitions have already gained the first argument. Word boundaries
    # separate scene_ray from m3_scene_ray. Do not match comments.
    pattern = r"(?m)^([^/\n]*?\b" + re.escape(name) + r"\()(?!\n    thread GP219& gp,)"
    s, n = re.subn(pattern, r"\g<1>gp, ", s)
    if not n:
        raise ValueError("no calls to "+name)
    return s


def _id(split, arm):
    header = HEADER if HEADER in split else HEADER.replace("// duo219 ", "// ")
    s = one(split, header, "")
    body = M5 if "// duo219 " not in s else M5.replace("// duo219 ", "// ")
    s = one(s, "metal::float2 airHit(\n", body+"metal::float2 airHit(\n")
    for name in ("airHit","air_intersection","flying","reliefHit"):
        s = one(s, f" {name}(\n", f" {name}(\n    thread GP219& gp,\n")
        s = wire(s, name)
    s = one(s, "Bounce _e264 = air_intersection(gp, id_6",
            "GP219 m5Depth = {};\n            Bounce _e264 = air_intersection(m5Depth, id_6")
    # Anchors scoped to the accepted branch in the particular frozen function.
    def before(fn, line, stmt):
        nonlocal s
        start = s.index(" "+fn+"(\n")
        end = s.index("\n}", start)
        indent = line[:len(line)-len(line.lstrip())]
        s = s[:start]+one(s[start:end], line, indent+stmt+"\n"+line)+s[end:]

    for name in ("airHit","reliefHit"):
        before(name,"    return metal::float2(hit.distance, float(hit.primitive_id));",
               "gp.candidate = hit.primitive_id;")
    before("reflectedHit","    return metal::float2(closest, float(index));","gp.candidate = index;")
    before("air_intersection","    metal::float4 _e98 = vehiclePaint(_e87.y,",
           "m5_keep(gp, 2u + id_1, d_9);")
    for fn in (["scene_ray", "g3_glass_ray"] if arm=="GS" else ["scene_ray"]):
        before(fn, "    float _e21 = g.canopy_origin.z;", "m5_begin(gp, water_1);")
        before(fn, "            metal::float3 _e47 = building_light(p_20,", "m5_keep(gp, 5u, _e43.d);")
        before(fn, "            hit_3 = _e89;", "m5_keep(gp, 6u, _e72.x);")
    before("night_scene", "        CityHit _e308 = city_ray(gp, p_59", "m5_begin(gp, true);")
    before("night_scene", "        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);",
           "m5_keep(gp, 5u, _e308.d);")
    if arm == "G":
        before("g3_air_test","    return G3Pick {d_9,", "m5_keep(gp, 2u + id_1, d_9);")
        before("g3_glass_ray","    const uint cityKind =", "m5_begin(gp, water_1);")
        before("g3_glass_ray","                best = G3Pick {city.x,", "m5_keep(gp, 5u, city.x);")
        before("g3_glass_ray","            best = G3Pick {_e72.x,", "m5_keep(gp, 6u, _e72.x);")
    if arm == "M3":
        before("m3_scene_hit","    float _e21 = g.canopy_origin.z;", "m5_begin(gp, water_1);")
        for k in (2,3):
            before("m3_scene_hit",f"            h.kind = {k}u;",f"m5_keep(gp, {k+3}u, h.d);")
    return s


def sha(s):
    return sha256(s.encode()).hexdigest()


def frozen(name):
    expected = {"sources.json":"cfbfb1a89a5fd40f36f526789ab6a95c49221c845a641e1e7d05239d365c482d",
                "fingerprints.json":"ab8d948b20d3d65586c7e8cc5ac4602fdaf7dd6190e303645413c39edf1a915f"}
    data = Path(__file__).with_name(name).read_bytes()
    if sha256(data).hexdigest() != expected[name]:
        raise ValueError("drift in "+name)
    return json.loads(data)


def transform(src: str, mode="on") -> str:
    if mode == "off":
        return src
    if mode not in ("split","on"):
        raise ValueError("mode must be off, split or on")
    row = frozen("sources.json")["variants"].get(sha(src))
    if not row or "GP219" in src:
        raise ValueError("unknown or stacked source")
    split = _split(src, row["arm"])
    if sha(split) != row["split"]:
        raise ValueError("split output drift")
    if mode == "split":
        return split
    out = _id(split, row["arm"])
    if sha(out) != row["M5-ID"]:
        raise ValueError("M5-ID output drift")
    return out


def apply(root: Path):
    """No common hooks. Never install an ID probe in a normal lab package."""
    root = root.resolve(strict=True)
    if (D/"work").resolve() not in root.parents or not (root/"graphics/src/apple").is_dir():
        raise ValueError("expected a private D/work clone")


def host_sources(root):
    apple = root.resolve(strict=True)/"graphics/src/apple"
    out = {}
    for name, expected in frozen("sources.json")["host"].items():
        p = apple/name
        if p.resolve(strict=True) != p or sha256(p.read_bytes()).hexdigest() != expected:
            raise ValueError("wrong assembled 219 host "+name)
        out[name] = p.read_text()
    return out


def id_host_sources(root: Path, arm="A"):
    """Read-only preflight on an already G1-wired private clone. No hook replay."""
    apply(root)
    out = host_sources(root)
    rows = frozen("sources.json")["variants"].values()
    for n, lib in enumerate(LIBS, 1):
        p = root.resolve()/"graphics/src/apple/bench219/GP"/(lib+".metal")
        expected = [r["M5-ID"] for r in rows if r["arm"]==arm and r["library"]==n]
        if p.resolve(strict=True) != p or [sha256(p.read_bytes()).hexdigest()] != expected:
            raise ValueError("mixed or unrecognized M5-ID "+lib)
    return out
