"""GC3 RG32F localization only. Load the adjacent production transform by digest."""
from hashlib import sha256
from pathlib import Path
import runpy

PATCH = "a8d0bdc563be49d842976eba214eb89d2ebdbc89d834718cb3a935012917f9c2"


def _production():
    path = Path(__file__).with_name("patch.py")
    if path.is_symlink() or sha256(path.read_bytes()).hexdigest() != PATCH:
        raise ValueError("GC3 production drift")
    return runpy.run_path(str(path))


_HEADER = """struct G3Observation {
    uint kind;
    uint prim;
    float distance;
    float tag;
};

struct G3Candidate {
    uint kind;
    float prim;
    float distance;
    float tag;
};

// The candidate follows the actual replacement operations. In particular
// equal-distance aircraft and the 6.001 relief clamp are never re-sorted.
// Check and convert exactly once, only after the last replacement.
inline void g3_commit(thread G3Observation& obs, G3Candidate win, float d) {
    if (obs.kind != 0u) {
        obs.kind = 7u;
        return;
    }
    if (win.kind == 1u) {
        obs.kind = (d == 12600.0f) ? 1u : 7u;
        return;
    }
    if (win.kind < 2u || win.kind > 6u ||
        as_type<uint>(win.distance) != as_type<uint>(d) ||
        as_type<uint>(d) == 0u || as_type<uint>(d) > as_type<uint>(12600.0f) ||
        as_type<uint>(win.prim) >= 0x4b800000u || as_type<uint>(win.tag) >= 0x4b800000u) {
        obs.kind = 7u;
        return;
    }
    uint prim = static_cast<uint>(win.prim);
    uint tag = static_cast<uint>(win.tag);
    if (static_cast<float>(prim) != win.prim || static_cast<float>(tag) != win.tag ||
        ((win.kind == 6u) ? (tag < 1u || tag > 3u || d < 6.0f) :
         (tag < 65536u || (win.kind < 5u && (tag >> 16u) != 2u)))) {
        obs.kind = 7u;
        return;
    }
    obs.kind = win.kind;
    obs.prim = prim;
    obs.distance = win.distance;
    obs.tag = win.tag;
}

inline metal::float4 g3_encode(thread const G3Observation& obs, float mode, metal::float4 color) {
    if (mode != 219.0f) return color;
    uint word = G3_MAGIC | (obs.kind << 24u) | obs.prim;
    return metal::float4(as_type<float>(word), G3_VALUE, 0.0f, 1.0f);
}

"""

_FRAGS = ("air", "skin", "deck", "facade", "terrain", "land", "ridge", "sea",
          "tree", "sky", "traffic")


def _helpers(src, fn, one):
    def copy(signature, param):
        name = signature.split()[-1]
        return one(fn(src,signature), name+"(\n", "g3obs_"+name+"(\n    "+param+",\n")

    # These private copies and all call-site observations are identical on both
    # sides. They are reachable only through an emitted city_reflection ray.
    terrain = copy("Bounce terrainReturn", "thread float& g3Land")
    for old, new in (
        ("    float sun_2 = {};", "    g3Land = 2.0f;\n    float sun_2 = {};"),
        ("    if (_e7 < 0.2) {", "    if (_e7 < 0.2) {\n        g3Land = 1.0f;"),
        ("        float _e174 = noise(", "        g3Land = 3.0f;\n        float _e174 = noise("),
    ):
        terrain = one(terrain,old,new)
    air = copy("Bounce air_intersection", "thread G3Candidate& winner")
    air = one(air, "    return Bounce {d_9, {}, _e228, 1.0};",
              """    winner = G3Candidate {2u + id_1, _e87.y, d_9, _e98.w};
    return Bounce {d_9, {}, _e228, 1.0};""")
    fly = copy("Bounce flying", "thread G3Candidate& winner")
    fly = one(fly, "= air_intersection(", "= g3obs_air_intersection(winner, ")
    query = copy("CityHit city_query", "thread metal::float2& cityInfo")
    query = one(query, "    CityHit _e49 = surface_hit(",
                "    cityInfo = metal::float2(_e39.y, _e44.w);\n    CityHit _e49 = surface_hit(")
    city = copy("CityHit city_ray", "thread metal::float2& cityInfo")
    city = one(city, "= city_query(", "= g3obs_city_query(cityInfo, ")
    return "\n\n".join((terrain, air, fly, query, city)) + "\n\n"


def _watch(body, one, tab):
    marker = tab + "float _e21 = g.canopy_origin.z;"
    body = one(body, marker, tab+"metal::float2 cityInfo = {};\n"+tab+"float g3Land = 0.0f;\n"+marker)
    for name, arg in (("flying","winner"), ("city_ray","cityInfo"), ("terrainReturn","g3Land")):
        body = one(body, "= "+name+"(", "= g3obs_"+name+"("+arg+", ")
    for when, what in (("if (_e43.d < limit_6) {", "5u, cityInfo.x, _e43.d, cityInfo.y"),
                       ("hit_3 = _e89;", "6u, _e72.y, _e72.x, g3Land")):
        body = one(body, when, when+"\n"+tab+"        winner = G3Candidate {"+what+"};")
    return body


def diagnostic(src: str, target_arm: str, payload="M5-ID") -> str:
    """Derive from A1 or GC3 as selected. No host writes or dispatch."""
    if target_arm not in ("A", "G") or payload not in ("M5-ID","G3-MAT"):
        raise ValueError("GC3 expects A/G and M5-ID/G3-MAT")
    p = _production()
    s = p["transform"](src,"off" if target_arm == "A" else "on")
    if sha256(src.encode()).hexdigest() in p["_PASS"]:
        return src
    _function, _one = p["_function"], p["_one"]
    header = _HEADER.replace("G3_MAGIC", "0xe0000000u" if payload == "M5-ID" else "0xc0000000u")
    header = header.replace("G3_VALUE", "obs.distance" if payload == "M5-ID" else "obs.tag")
    extra = _helpers(s, _function, _one)
    entry = _function(s, "metal::float3 city_reflection")
    if target_arm == "A":
        # Preserve A's actual scene_ray (including its own optics test) in the
        # diagnostic-only copy. Leave the shared water call graph untouched.
        header = "// duo219 GP219 GC3 A glass only\n" + header
        ray = _one(_function(s,"Bounce scene_ray"), "Bounce scene_ray(\n",
                   "Bounce g3obs_scene_ray(\n    thread G3Candidate& winner,\n")
        extra += _watch(ray, _one, "    ") + "\n\n"
        new = _one(entry, "= scene_ray(", "= g3obs_scene_ray(winner, ")
    else:
        new = _watch(entry, _one, "        ")
    new = _one(new, "    Bounce _e41", "    G3Candidate winner = {1u, 0.0f, 0.0f, 0.0f};\n    Bounce _e41")
    new = _one(new, "    return metal::mix(background,",
               "    g3_commit(obs, winner, _e41.d);\n    return metal::mix(background,")
    s = _one(s, entry, header + extra + new)
    for name, count in (("city_reflection", 2), ("facade_glass", 4), ("district_paving", 1),
                        ("kovik_surface", 1), ("landscape", 5)):
        s = _one(s, f" {name}(\n", f" {name}(\n    thread G3Observation& obs,\n")
        key = "= " + name + "("
        if s.count(key) != count:
            raise ValueError("G3 diagnostic call drift: " + name)
        s = s.replace(key, key + "obs, ")
    # Opaque replay uses exactly the same slots, depth order and return paths.
    # Mirror consumers need a local argument but never encode the observation.
    for name in _FRAGS + ("mirror_land", "facade_clip"):
        fn = name + "_fs"
        body = _function(s, f"fragment {fn}Output {fn}")
        out = _one(body, "\n) {\n", "\n) {\n    G3Observation obs = {};\n")
        if name in _FRAGS:
            ret = f"return {fn}Output {{ "
            lines = [line for line in out.splitlines() if ret in line]
            if not lines or "Globals& g" not in out:
                raise ValueError("G3 missing replay return or uniform " + name)
            for line in lines:
                if not line.endswith(" };"):
                    raise ValueError("G3 unexpected replay return " + name)
                value = line.split(ret)[1][:-3]
                out = _one(out, line, line.replace(ret + value, ret + "g3_encode(obs, g.direction.w, " + value + ")"))
        s = _one(s, body, out)
    return s
