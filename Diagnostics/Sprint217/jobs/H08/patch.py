"""H08: share solar lobes within one sky lookup, on the frozen B libraries."""
from hashlib import sha256

KEYS = ("solar_lobes",)
BASE = {
    'hardware': '909b0d731ccdcc2eb97f24c457deef017dc63df2db8660d8afba75bb1ca1361a',
    'daylight': 'e312480f2438e47838093572b08475987f0b3e21530d366dbc619f364737894a',
    'clear_dusk': '6dcaa77721ff839609842e60b3ad0039d881b34b07dd3eb41ec740c8c50d4c34',
    'nocturnal': '01fbe86d9bfd5b4b7a94444bb51f62463270cc5dcce93a6c62286518aaa74931',
    'night': 'f537edea2d1c3a2d2b9d2cb1a18ffdd06d520094f8b82ec4af7e7431fd0a647a',
}


def _one(src, anchor):
    if src.count(anchor) != 1:
        raise ValueError("H08 anchor mismatch: " + anchor)
    return src.index(anchor)


def _function(src, name):
    start = _one(src, "metal::float3 " + name + "(\n")
    return src[start:src.index("\n}", start)+2]


def apply(src: str) -> str:
    if "h08_" in src or sha256(src.encode()).hexdigest() not in BASE.values():
        raise ValueError("H08 requires unmodified 217 B")
    sky = _function(src, "sky_from")
    window = _function(src, "window_sky")
    # Keep runtime and library-specialized guards exactly as generated.
    signature = sky[:_one(sky, "    metal::float3 c_13 = {};")]
    night = sky[_one(sky, "    bool _e2 = "):_one(sky, "    metal::float4 _e17 = g.sun;")]
    weather = sky[_one(sky, "    float y_3 = "):_one(sky, "    bool _e56 = ")]
    twilight = sky[_one(sky, "    bool _e56 = "):_one(sky, "    bool _e68 = ")]
    daytime = sky[_one(sky, "    bool _e68 = "):]
    # Only the two sky branches with a visible disc consume these terms.
    for power in (23, 162, 920):
        term = f"metal::pow(_e20, {power}.0)"
        if daytime.count(term) != 2:
            raise ValueError("H08 solar lobe mismatch")
        daytime = daytime.replace(term, f"lobe{power}")
    for name in ("_e116", "_e164"):
        anchor = f"metal::float3 {name} = sunColor(g);"
        _one(daytime, anchor)
        daytime = daytime.replace(anchor, f"metal::float3 {name} = solar;")

    # Return true only for paths which formerly returned before sunset().
    early = signature.replace("metal::float3 sky_from(", "inline bool h08_indirect_sky(").replace(
        " twilight_map\n", " twilight_map,\n    thread metal::float3& result\n")
    early += night + twilight
    for ret, indent in (("metal::mix(metal::float3(0.002, 0.0055, 0.019), _e13, air)", 8),
                        ("_e64", 12), ("_e67", 8)):
        anchor = "return " + ret + ";"
        _one(early, anchor)
        early = early.replace(anchor, "result = " + ret + ";\n" + " " * indent + "return true;")
    early += "    return false;\n}\n\n"

    direct = """inline metal::float3 h08_direct_sky(
    metal::float3 rd_6, constant Globals& g, float _e20,
    float lobe23, float lobe162, float lobe920, metal::float3 solar
) {
    metal::float3 c_13 = {};
""" + weather + daytime
    ordinary = signature + """    metal::float3 background = {};
    if (h08_indirect_sky(world, rd_6, g, noise_tex, repeat_samp, twilight_map, background)) {
        return background;
    }
    float x = sat(metal::dot(rd_6, g.sun.xyz));
    return h08_direct_sky(rd_6, g, x, metal::pow(x, 23.0),
                          metal::pow(x, 162.0), metal::pow(x, 920.0), sunColor(g));
}"""
    glass = window[:_one(window, "    metal::float4 _e5 = g.sun;")] + """    float x = sat(metal::dot(dir_1, g.sun.xyz));
    float lobe23 = metal::pow(x, 23.0);
    float lobe162 = metal::pow(x, 162.0);
    float lobe920 = metal::pow(x, 920.0);
    float disc_2 = ((0.454 * lobe23) + (0.81 * lobe162)) + (1.02 * lobe920);
    metal::float3 _e25 = {};
    bool complete = h08_indirect_sky(p_40, dir_1, g, noise_tex, repeat_samp, twilight_map, _e25);
    metal::float3 _e26 = sunColor(g);
    if (!complete) {
        _e25 = h08_direct_sky(dir_1, g, x, lobe23, lobe162, lobe920, _e26);
    }
""" + window[_one(window, "    float _e28 = sat(exposure);"):]
    return src.replace(sky, early + direct + "\n\n" + ordinary).replace(window, glass)
