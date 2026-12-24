"""Sprint 217 H02. B only, generated MSL string in/out."""
from hashlib import sha256

KEYS = ("unlit", "pane")
SHA = frozenset("""
909b0d731ccdcc2eb97f24c457deef017dc63df2db8660d8afba75bb1ca1361a
e312480f2438e47838093572b08475987f0b3e21530d366dbc619f364737894a
6dcaa77721ff839609842e60b3ad0039d881b34b07dd3eb41ec740c8c50d4c34
01fbe86d9bfd5b4b7a94444bb51f62463270cc5dcce93a6c62286518aaa74931
f537edea2d1c3a2d2b9d2cb1a18ffdd06d520094f8b82ec4af7e7431fd0a647a
""".split())
OLD = """                float _e177 = town_sun(p_77, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
                float _e178 = vis_3;
                vis_3 = _e178 * _e177;"""
COMMON = """                // H02: only direct returns independent of both town and relief.
                const float h02part = s_23.part;
                const float h02w = s_23.paint.w;
                const bool h02district = h02part == 3.5;
"""
UNLIT = """                const bool h02unlit = h02part == 4.0 ||
                    (h02part >= 90.0 && h02w == 4.0) ||
                    (h02district && (h02w == 47.0 || h02w == 49.0 ||
                        h02w == 51.0 || h02w == 52.0 || h02w == 53.0));
"""
PANE = """                const bool h02pane = h02part == 8.0 ||
                    (h02district && (h02w == 32.0 || h02w == 37.0 ||
                        h02w == 59.0 || h02w == 63.0));
"""
TAIL = """                if (H02_CONDITION) {
                    // Also disable the downstream vis > 0.04 eclipse query.
                    vis_3 = 0.0;
                } else {
                    float _e177 = town_sun(p_77, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
                    float _e178 = vis_3;
                    vis_3 = _e178 * _e177;
                }"""

def block(keys):
    decl = COMMON
    terms = []
    if "unlit" in keys:
        decl += UNLIT
        terms.append("h02unlit")
    if "pane" in keys:
        decl += PANE
        terms.append("(h02pane && metal::dot(n_29, g.sun.xyz) < -0.01)")
    return decl + TAIL.replace("H02_CONDITION", " || ".join(terms))


def apply(src: str, keys=None) -> str:
    if "h02part" in src or src.count(OLD) != 1 or sha256(src.encode()).hexdigest() not in SHA:
        raise ValueError("H02 needs an unmodified Sprint217 B shader with one landscape town block")
    if keys is None:
        keys = ("unlit",)
    elif isinstance(keys, str):
        keys = (keys,)
    if not isinstance(keys, (list, tuple)) or any(k not in KEYS for k in keys) or len(set(keys)) != len(keys):
        raise ValueError("H02 accepts distinct unlit and pane keys")
    return src.replace(OLD, block(keys), 1) if keys else src
