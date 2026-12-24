"""Sprint217 H07. Reuse a fragment's raw view distance in its fog pass."""
from hashlib import sha256

KEYS = ("distance",)
INPUTS = {
    "hardware": "909b0d731ccdcc2eb97f24c457deef017dc63df2db8660d8afba75bb1ca1361a",
    "daylight": "e312480f2438e47838093572b08475987f0b3e21530d366dbc619f364737894a",
    "clear_dusk": "6dcaa77721ff839609842e60b3ad0039d881b34b07dd3eb41ec740c8c50d4c34",
    "nocturnal": "01fbe86d9bfd5b4b7a94444bb51f62463270cc5dcce93a6c62286518aaa74931",
    "night": "f537edea2d1c3a2d2b9d2cb1a18ffdd06d520094f8b82ec4af7e7431fd0a647a",
}


def once(src, old, new):
    if src.count(old) != 1:
        raise ValueError("H07 anchor missing or ambiguous: " + old[:60])
    return src.replace(old, new, 1)


def section(src, head):
    if src.count(head) != 1:
        raise ValueError("H07 function missing or ambiguous")
    i = src.index(head)
    return src[i:src.index("\n}", i) + 2]


def apply(src: str) -> str:
    if "h07_" in src or sha256(src.encode()).hexdigest() not in INPUTS.values():
        raise ValueError("H07 requires pristine Sprint217 B")
    fog = section(src, "metal::float3 fog(\n")
    land = section(src, "metal::float4 landscape(\n")
    header = fog[:fog.index(") {") + 3]
    helper = once(fog, "metal::float3 fog(\n", "metal::float3 h07_fog(\n    float h07_range,\n")
    helper = once(helper, """    float extinction = {};
    metal::float3 shaded = {};
    metal::float4 _e4 = g.eye;
    metal::float3 ray_7 = p_11 - _e4.xyz;
    float d_8 = metal::max(0.01, metal::length(ray_7));
    metal::float3 rd_12 = ray_7 / metal::float3(d_8);
""", """    const float d_8 = metal::max(0.01, h07_range);
""")
    helper = once(helper, "    extinction = (0.000051", "    float extinction = (0.000051")
    helper = once(helper, "    shaded = c_16;", "    metal::float3 shaded = c_16;")
    helper = once(helper, """    metal::float3 _e164 = marine_scatter(rd_12, g);
    float transmittance = metal::exp(-(attenuation)) * (1.0 - metal::smoothstep(0.96, 1.32, ratio));""",
                  """    const float transmittance = metal::exp(-(attenuation)) * (1.0 - metal::smoothstep(0.96, 1.32, ratio));
    const metal::float3 ray_7 = p_11 - g.eye.xyz;
    const metal::float3 rd_12 = ray_7 / metal::float3(d_8);
    const metal::float3 _e164 = marine_scatter(rd_12, g);""")
    wrapper = header + """
    return h07_fog(metal::length(p_11 - g.eye.xyz), c_16, p_11, g,
                   noise_tex, repeat_samp, twilight_map, sky_volume);
}"""
    anchor = """    metal::float4 _e27 = g.eye;
    float dist_16 = metal::length(s_23.p - _e27.xyz);"""
    if land.count(anchor) != 1 or land.count("dist_16 =") != 1:
        raise ValueError("H07 distance source changed")
    before, sep, tail = land.partition(anchor)
    calls = [line for line in tail.splitlines() if " = fog(" in line]
    if land.count("fog(") != 17 or len(calls) != 17:
        raise ValueError("H07 fog site count changed")
    for call in calls:
        if not call.endswith(", s_23.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);"):
            raise ValueError("H07 receiver mismatch")
        tail = once(tail, call, call.replace(" = fog(", " = h07_fog(dist_16, "))
    out = once(src, fog, helper + "\n\n" + wrapper)
    return once(out, land, before + sep + tail)
