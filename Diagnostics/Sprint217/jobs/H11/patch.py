"""H11 single-call radiance reuse. Source in, source out, B only."""
from hashlib import sha256

KEYS = ("sun_terms",)
BASE = {
    "hardware": "909b0d731ccdcc2eb97f24c457deef017dc63df2db8660d8afba75bb1ca1361a",
    "daylight": "e312480f2438e47838093572b08475987f0b3e21530d366dbc619f364737894a",
    "clear_dusk": "6dcaa77721ff839609842e60b3ad0039d881b34b07dd3eb41ec740c8c50d4c34",
    "nocturnal": "01fbe86d9bfd5b4b7a94444bb51f62463270cc5dcce93a6c62286518aaa74931",
    "night": "f537edea2d1c3a2d2b9d2cb1a18ffdd06d520094f8b82ec4af7e7431fd0a647a",
}
START = "metal::float3 ground_radiance(\n"
END = "\nmetal::float3 land_radiance(\n"


def apply(src: str) -> str:
    if sha256(src.encode()).hexdigest() not in BASE.values() or "h11_" in src:
        raise ValueError("expected one unmodified B library")
    if src.count(START) != 1 or src.count(END) != 1:
        raise ValueError("radiance boundary")
    a, b = src.index(START), src.index(END)
    original = src[a:b]
    canonical = original.replace("g.sun.w", "0.24f").replace("g.climate.x", "0.0f")
    if sha256(canonical.encode()).hexdigest() != "53e6e265948a7a7f74f0aa29480b358ae4e44ae49c2734a893cf4c19b5dceecb":
        raise ValueError("ground_radiance body")
    body = original
    edits = (
        ("    if (part_1 == 0.0) {", """    const metal::float3 h11_sun = sunColor(g);
    const float h11_cos = sat(metal::dot(n_3, g.sun.xyz));
    if (part_1 == 0.0) {"""),
        ("""            metal::float3 _e106 = sunColor(g);
            float _e107 = sat(visibility_2);
            metal::float4 _e110 = g.sun;
            float _e113 = sat(metal::dot(n_3, _e110.xyz));
            metal::float3 fill = metal::mix(sky_1 * 0.66, _e106, _e107 * (0.26 + (0.74 * _e113)));""",
         """            float _e107 = sat(visibility_2);
            metal::float3 fill = metal::mix(sky_1 * 0.66, h11_sun, _e107 * (0.26 + (0.74 * h11_cos)));"""),
        ("""    metal::float4 _e136 = g.sun;
    float _e139 = sat(metal::dot(n_3, _e136.xyz));
    float incidence = _e9 ? 0.0 : _e139;""",
         """    float incidence = _e9 ? 0.0 : h11_cos;
    const float h11_beam = incidence * visibility_2;"""),
        ("(incidence * visibility_2) * jet", "h11_beam * jet"),
        ("""    float beam = incidence * visibility_2;
    metal::float3 _e191 = sunColor(g);
    metal::float3 diffuse = _e191 * (((1.38 + (0.87 * lowSun)) + (0.59 * _e189)) * beam);""",
         """    metal::float3 diffuse = h11_sun * (((1.38 + (0.87 * lowSun)) + (0.59 * _e189)) * h11_beam);"""),
    )
    for old, new in edits:
        if body.count(old) != 1:
            raise ValueError(old)
        body = body.replace(old, new)
    return src[:a] + body + src[b:]
