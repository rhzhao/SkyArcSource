"""Sprint217 H06. Operates on one clean B translation in memory."""
from hashlib import sha256

KEYS = ("wall", "paving")
B = {
    "hardware": "909b0d731ccdcc2eb97f24c457deef017dc63df2db8660d8afba75bb1ca1361a",
    "daylight": "e312480f2438e47838093572b08475987f0b3e21530d366dbc619f364737894a",
    "clear_dusk": "6dcaa77721ff839609842e60b3ad0039d881b34b07dd3eb41ec740c8c50d4c34",
    "nocturnal": "01fbe86d9bfd5b4b7a94444bb51f62463270cc5dcce93a6c62286518aaa74931",
    "night": "f537edea2d1c3a2d2b9d2cb1a18ffdd06d520094f8b82ec4af7e7431fd0a647a",
}

def once(src, old, new):
    if src.count(old) != 1:
        raise ValueError(old)
    return src.replace(old, new)

WALL = """    // H06: two independent coordinate pairs, explicit LOD as in noise.
    const metal::float4 h06uv = metal::float4(horizontal * 1.31, q_18.y * 0.078, q_18 * 11.0);
    const metal::float4 h06f = metal::fract(h06uv);
    const metal::float4 h06coord = ((metal::floor(h06uv) + ((h06f * h06f) * (metal::float4(3.0) - (2.0 * h06f)))) + metal::float4(0.5)) / metal::float4(256.0);
    float _e287 = noise_tex.sample(repeat_samp, h06coord.xy, metal::level(0.0)).x;
    float _e290 = noise_tex.sample(repeat_samp, h06coord.zw, metal::level(0.0)).x;
"""

def apply(src: str, keys=None) -> str:
    if sha256(src.encode()).hexdigest() not in B.values():
        raise ValueError("Expected clean B")
    keys = KEYS if keys is None else ((keys,) if isinstance(keys, str) else tuple(keys))
    if len(set(keys)) != len(keys) or set(keys).difference(KEYS):
        raise ValueError(keys)
    if "wall" in keys:
        src = once(src, """    float _e287 = noise(metal::float2(horizontal * 1.31, q_18.y * 0.078), noise_tex, repeat_samp);
    float _e290 = noise(q_18 * 11.0, noise_tex, repeat_samp);
""", "")
        anchor = "    float _e215 = span_1.y;"
        src = once(src, anchor, WALL + anchor)
    if "paving" in keys:
        for uv in ("uv_17", "_e89"):
            src = once(src, f"noise(metal::floor({uv}), noise_tex, repeat_samp)",
                       f"noise_tex.sample(repeat_samp, (metal::floor({uv}) + metal::float2(0.5)) / metal::float2(256.0), metal::level(0.0)).x")
    return src
