"""Independent GP read provenance. Separate replay and files, never a timing arm."""
from hashlib import sha256
from pathlib import Path
import runpy

P = runpy.run_path(str(Path(__file__).with_name("probe.py")))
one, block = P["one"], P["_F"]["block"]
FAULTS = {"late_rgb": ("first", "late"), "late_control": ("early",),
          "simd_coalesce": ("leader", "divergent", "forced_share")}

# The sole address used for a city material in this pass is also the value
# that escapes with the load. No independently supplied "reported" index.
_READER = """struct F3Load {
    metal::float4 value;
    uint source;
};

inline F3Load f3_fetch(device type_15 const& page, uint bytes, uint j) {
    if (bytes == 0u || (bytes & 15u) != 0u || bytes > 0x10000000u ||
        j > 0x00ffffffu || j >= (bytes >> 4u)) {
        return F3Load {metal::float4(0.0), 0xffffffffu};
    }
    return F3Load {page[j], j};
}

inline metal::float4 f3_observe(thread GP219& gp, F3Load record, uint phase) {
    if (gp.n != phase || record.source > 0x00ffffffu || record.source != gp.raw) {
        gp.code = 0x07000000u;
    }
    if (phase == 0u) {
        gp.first = record.source;
    }
    gp.last = record.source;
    gp.n += 1u;
    return record.value;
}

"""
_PACK = """    const bool bad = ((gp.code >> 24u) & 7u) == 7u || view > 0.5f || gp.n > 2u;
    if (bad) {
        return metal::float4(as_type<float>(0xe7000000u), 0.0f, 0.0f, 0.0f);
    }
    const uint a = 0xa0000000u | (gp.n << 24u) | gp.first;
    const uint b = 0xb0000000u | (gp.cityD > 0.0f ? 0x01000000u : 0u) | gp.last;
    const uint c = 0xc0000000u | (gp.site << 24u) | gp.raw;
    return metal::float4(as_type<float>(a), as_type<float>(b), as_type<float>(c), gp.reach);
"""

def _address(name, inject):
    # Distinct sources, deliberately identical float4 fixture. No speculative read.
    return f"({name} == 37u ? 63u : ({name} == 63u ? 37u : {name}))" if inject else name


def _load(index, swap=False, phase=0):
    return "f3_observe(gp, f3_fetch(surfaceColors, gp.bound, " + _address(index, swap) + f"), {phase}u)"


def _instrument(s, arm, fault):
    if fault is not None and fault not in FAULTS.get(arm, ()):
        raise ValueError("unregistered negative control")
    # Latch before conversion. Terrain overwrites candidate, never raw/first/last.
    s = one(s, "    gp.candidate = index;\n    return metal::float2(closest, float(index));",
            "    gp.raw = index;\n    gp.candidate = index;\n    return metal::float2(closest, float(index));")
    s = one(s, "    gp.site = gp.pending;", "    gp.site = gp.pending;\n    gp.reach = gp.site == 6u ? 850.0f : 0.0f;")
    reach = "    if (!(water_1) || (metal::abs(p_20.z) < 7750.0)) {"
    if s.count(reach) != (1 if arm == "off" else 2):
        raise ValueError("missing scene reach")
    s = s.replace(reach, "    gp.reach = reach_5;\n" + reach)
    q = block(s, "CityHit city_query(\n")
    table = "    metal::float4 _e44 = material(_e39.y, surfaceColors, _buffer_sizes);"
    s = one(s, q, _READER + one(q, table, "    gp.bound = _buffer_sizes.size15;\n    metal::float4 _e44 = " +
                                  _load("static_cast<uint>(_e39.y)") + ";"))
    if arm in ("late_control", "late_rgb", "simd_coalesce"):
        key = "    const uint cityID = static_cast<uint>(_e39.y);"
        s = one(s, key, "    gp.bound = _buffer_sizes.size15;\n" + key)
    if arm == "simd_coalesce":
        s = one(s, "        metal::float4 leader = {};", "        uint leaderSource = 0xffffffffu;\n        metal::float4 leader = {};")
        s = one(s, "            leader = surfaceColors[firstID];",
                "            const F3Load row = f3_fetch(surfaceColors, gp.bound, " +
                _address("firstID", fault=="leader") + ");\n            leaderSource = row.source;\n            leader = row.value;")
        s = one(s, "        const metal::float4 tint = metal::simd_broadcast_first(leader);",
                """        const uint source = metal::simd_broadcast_first(leaderSource);
        const metal::float4 tint = f3_observe(gp, F3Load {metal::simd_broadcast_first(leader), source}, 0u);""")
        s = one(s, "    const metal::float4 tint = surfaceColors[cityID];",
                "    const metal::float4 tint = " + _load("cityID", fault=="divergent") + ";")
        if fault == "forced_share":
            s = one(s, "if (uniformID && cityID == firstID)", "if (true)")
    elif arm == "late_control":
        s = one(s, "early = surfaceColors[cityID];", "early = " + _load("cityID", fault=="early") + ";")
    elif arm == "late_rgb":
        s = one(s, "word = surfaceColors[cityID].w;", "word = " + _load("cityID", fault=="first") + ".w;")
        h = block(s, "metal::float3 f3_building_light(\n")
        late = one(h, "    F3City hit_2,", "    F3City hit_2,\n    thread GP219& gp,")
        if late.count("surfaceColors[cityID]") != 3:
            raise ValueError("late branch drift")
        late = late.replace("surfaceColors[cityID]", _load("cityID", fault=="late", 1))
        s = one(s, h, late)
        s = one(s, "f3_building_light(p_20, r_3, _e43, fp_1,", "f3_building_light(p_20, r_3, _e43, gp, fp_1,")
    if arm in ("late_control", "late_rgb", "simd_coalesce"):
        scene = block(s, "Bounce f3_scene_ray(\n")
        keep = "            m5_keep(gp, 5u, _e43.d);"
        scene2 = one(scene, keep, keep + """
            if (gp.n != 1u || gp.first != gp.city) { gp.code = 0x07000000u; }""")
        assign = "            hit_3 = Bounce {_e43.d,"
        n = "2u" if arm == "late_rgb" else "1u"
        scene2 = one(scene2, assign, "            if (gp.n != " + n +
                     " || gp.last != gp.city) { gp.code = 0x07000000u; }\n" + assign)
        s = one(s, scene, scene2)
    # Do not convert an out-of-domain hardware index to a table subscript.
    bound = "    gp.bound = _buffer_sizes.size15;"
    s = s.replace(bound, """    if (gp.raw > 0x00ffffffu) {
        gp.code = 0x07000000u;
        return miss;
    }
""" + bound)
    for signature in ("Bounce scene_ray(", "Bounce f3_scene_ray("):
        if signature not in s:
            continue
        body = block(s, signature)
        s = one(s, body, one(body, "    float _e95 =", """    const uint finalKind = (gp.code >> 24u) & 7u;
    if ((finalKind == 5u || finalKind == 6u) && as_type<uint>(hit_3.d) != as_type<uint>(gp.d)) {
        gp.code = 0x07000000u;
    }
    float _e95 ="""))
    pack = block(s, "metal::float4 gp219_pack(")
    return one(s, pack, pack[:pack.index("    uint side =")] + _PACK + "}\n")


def source(src, arm, fault=None):
    """Positive LOAD only. R6 controls require the extra integer attachments."""
    if fault is not None:
        raise ValueError("generic LOAD errors cannot locate faults; use witness.source")
    return _instrument(P["diagnostic"](src, arm), arm, fault)


def verify_source(src, arm, generated, fault=None):
    # Whole-output lock also rejects alternate spellings and alias bypasses.
    if generated.count("return F3Load {page[j], j};") != 1 or generated.count("page[") != 1:
        raise ValueError("source not bound to the single dereference")
    for sig in ("CityHit city_query(", "CityHit f3_city_query(", "F3City f3_city_query(",
                "metal::float3 f3_building_light("):
        if sig in generated and "surfaceColors[" in block(generated, sig):
            raise ValueError("bypass of the provenance reader")
    if generated != source(src, arm, fault):
        raise ValueError("unregistered payload source")
    return sha256(generated.encode()).hexdigest()


def writer(g1_source):
    """New names and tags so a second pass cannot overwrite the original planes."""
    out = P["_writer"](g1_source)
    out = one(out, '        let city_path = file.with_extension("f3city");', '''        let load_path = file.with_extension("f3load");
        let file = load_path.as_path();
        let city_path = file.with_extension("f3read");''')
    return one(one(out, "GP219v1 ", "F3LOADv1 "), "F3CITYv1 ", "F3READv1 ")



def host_sources(root: Path, arm: str):
    """Separate positive LOAD GP clone. Held modes and fault variants are excluded."""
    return P["_host_sources"](root,arm,source,writer)
