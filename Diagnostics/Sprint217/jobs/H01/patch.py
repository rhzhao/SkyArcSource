"""Sprint217 H01. Pure B-only town_sun distance specialization."""
from hashlib import sha256

KEYS = ("distance",)
SHA = frozenset("""
909b0d731ccdcc2eb97f24c457deef017dc63df2db8660d8afba75bb1ca1361a
e312480f2438e47838093572b08475987f0b3e21530d366dbc619f364737894a
6dcaa77721ff839609842e60b3ad0039d881b34b07dd3eb41ec740c8c50d4c34
01fbe86d9bfd5b4b7a94444bb51f62463270cc5dcce93a6c62286518aaa74931
f537edea2d1c3a2d2b9d2cb1a18ffdd06d520094f8b82ec4af7e7431fd0a647a
""".split())
OLD = """    CityHit _e60 = city_query(p_24 + metal::float3(0.0, 0.12, 0.0), _e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);
    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d))) * (1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));"""
NEW = """    // H01: keep the full ray for both traversals. Any need not be closest.
    float h01Distance = 1150.0;
    if (!(g.optics.x < 0.5)) {
        metal::float3 h01Origin = p_24 + metal::float3(0.0, 0.12, 0.0);
        metal::float2 h01First = nativeAny(h01Origin, _e57.xyz, 1150.0, 0.58, nativeScene);
        if (!(h01First.y < 0.0)) {
            if (h01First.x <= (0.84 * 1150.0)) {
                h01Distance = h01First.x;
            } else {
                h01Distance = nativeHit(h01Origin, _e57.xyz, 1150.0, 0.58, nativeScene).x;
            }
        }
    }
""" + OLD.splitlines()[1].replace("_e60.d","h01Distance")

def apply(src: str) -> str:
    if "h01Distance" in src or sha256(src.encode()).hexdigest() not in SHA:
        raise ValueError("H01 requires the original Sprint217 B shader")
    if src.count(OLD) != 1 or src.count("float town_sun(") != 1:
        raise ValueError("unexpected town_sun anchor")
    return src.replace(OLD, NEW, 1)
