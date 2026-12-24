"""JF2-01 side experiment only. Input must be pristine 218 A1, never R2 on."""
from hashlib import sha256

_SHA = (
    "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
    "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
    "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
    "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
)


def function(src, name):
    key = "metal::float3 " + name + "(\n"
    if src.count(key) != 1:
        raise ValueError("JF2 missing definition: " + name)
    start = src.index(key)
    return src[start:src.index("\n}", start) + 2]


def transform(src: str, mode="on") -> str:
    if mode == "off":
        return src
    if mode not in ("split", "on") or sha256(src.encode()).hexdigest() not in _SHA:
        raise ValueError("JF2 independent trial requires pristine 218 A1")
    origin = function(src, "sky_from")
    window = function(src, "window_sky")
    direct = "sky_from(p_40, dir_1, g, noise_tex, repeat_samp, twilight_map)"
    if not all(x in window for x in (direct, "metal::float4 _e5 = g.sun;",
                                     "float _e8 = sat(metal::dot(dir_1, _e5.xyz));")):
        raise ValueError("JF2 window input drift")
    if not all(x in origin for x in ("metal::float4 _e17 = g.sun;",
                                     "float _e20 = sat(metal::dot(rd_6, _e17.xyz));")):
        raise ValueError("JF2 sky input drift")
    # One invocation's existing disc only. Keep each branch's coefficients,
    # pow(a,4), pow(a,6), nested parentheses, twilight returns and final max.
    sky = origin.replace("sky_from(\n", "f2_sky_disc(\n    metal::float3 discPowers,\n", 1)
    changed = window.replace(direct, "f2_sky_disc(discPowers, " + direct[len("sky_from("):])
    terms = []
    for exponent, component in zip((23,162,920), "xyz"):
        source = f"metal::pow(_e8, {exponent}.0)"
        target = f"metal::pow(_e20, {exponent}.0)"
        if changed.count(source) != 1 or sky.count(target) != 2:
            raise ValueError("JF2 expected exactly two sky branches")
        terms.append(source)
        changed = changed.replace(source, "discPowers." + component)
        if mode == "on":
            sky = sky.replace(target, "discPowers." + component)
    init = "    metal::float3 discPowers = metal::float3(" + ", ".join(terms) + ");\n"
    changed = changed.replace("    float disc_2 =", init + "    float disc_2 =", 1)
    return src.replace(window, sky + "\n\n" + changed, 1)
