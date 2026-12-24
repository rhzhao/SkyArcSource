"""H03. Single-key glass specialization for Sprint217 B."""
from hashlib import sha256

KEYS = ("glass",)
SHA = {
    "hardware": "909b0d731ccdcc2eb97f24c457deef017dc63df2db8660d8afba75bb1ca1361a",
    "daylight": "e312480f2438e47838093572b08475987f0b3e21530d366dbc619f364737894a",
    "clear_dusk": "6dcaa77721ff839609842e60b3ad0039d881b34b07dd3eb41ec740c8c50d4c34",
    "nocturnal": "01fbe86d9bfd5b4b7a94444bb51f62463270cc5dcce93a6c62286518aaa74931",
    "night": "f537edea2d1c3a2d2b9d2cb1a18ffdd06d520094f8b82ec4af7e7431fd0a647a",
}
BEGIN = "    if (!(water_1) || (metal::abs(p_20.z) < 7750.0)) {"
END = "    float _e95 = "
GLASS = """    if (!water_1) { // H03: optics checked above; never use the shadow query.
        float bound = metal::min(reach_5, hit_3.d);
        metal::float2 pairH03 = reflectedHit(p_20, r_3, bound, 0.11, nativeScene);
        if (!(pairH03.y < 0.0)) {
            metal::float4 tintH03 = material(pairH03.y, surfaceColors, _buffer_sizes);
            if (!(tintH03.w < 0.5) && (pairH03.x < bound)) {
                CityHit cityH03 = surface_hit(pairH03.x, r_3, tintH03);
                metal::float3 rgbH03 = building_light(p_20, r_3, cityH03, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
                hit_3 = Bounce {cityH03.d, {}, rgbH03, 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, cityH03.d)};
            }
        }
        if ((r_3.y <= 0.78) && (hit_3.d > 6.0)) {
            metal::float2 landH03 = reliefHit(p_20, r_3, hit_3.d, 6.0, nativeRelief);
            if (landH03.y >= 0.0) {
                hit_3 = terrainReturn(p_20, r_3, landH03.x, false, g, noise_tex, repeat_samp, height_tex, ridge_mask);
            }
        }
    } else {
"""

def apply(src: str) -> str:
    if "pairH03" in src or sha256(src.encode()).hexdigest() not in SHA.values():
        raise ValueError("expected pristine Sprint217 B")
    tag = "Bounce scene_ray(\n"
    for anchor in (tag, BEGIN, "scene_ray(o_3, ray_6, fp_2, dist_15, false, g,",
                   "return CityHit {d_2, {},", "CityHit _e43 = city_ray(p_20,"):
        if src.count(anchor) != 1:
            raise ValueError(anchor)
    start = src.index(tag)
    stop = src.index("\n}", start)
    if src[start:stop].count(END) != 1:
        raise ValueError("extinction anchor")
    lo = src.index(BEGIN, start, stop)
    hi = src.index(END, lo, stop)
    water = "".join("    " + line for line in src[lo:hi].splitlines(True))
    return src[:lo] + GLASS + water + "    }\n" + src[hi:]
