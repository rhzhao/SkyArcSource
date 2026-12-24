
# The ray and any-hit/closest retry run first in both modes. A hit distance
# from this very invocation is necessary. Never guess it from an old frame.
# +0 must be present as both flight input and product. Restrict the crown
# factor to [1/8, 1], the receiver to [0,2240], and the actual distance to
# [float(0.58),960]. Both smoothsteps then have strictly negative arguments
# after normalization and return zero. The factor is positive. Only its
# product is used; multiplying that +0 by 1 gives the identical +0.
_ZERO = """    if ((as_type<uint>(f1_vis) == 0u) && (as_type<uint>(f1_plane) == 0u) &&
        (as_type<uint>(f1_crown) >= 0x3e000000u) && (as_type<uint>(f1_crown) <= 0x3f800000u) &&
        (as_type<uint>(dist_5) <= 0x450c0000u) &&
        (as_type<uint>(_e60.d) >= 0x3f147ae1u) && (as_type<uint>(_e60.d) <= 0x44700000u) &&
        (g.origin.w == 0.0) && (g.optics.x == 1.0)) {
        return 1.0;
    }
"""
_FADE = ("    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d)))"
         " * (1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));")
_TOWN = "town_sun(p_72, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes)"


def _adapt(src, forward, common, mode):
    base = _function(src, "float town_sun")
    copied = _once(base, "float town_sun(\n", "float f1_town_sun(\n"
                   "    float f1_vis, float f1_plane, float f1_crown,\n")
    _check(copied.index("CityHit _e60 = city_query(") < copied.index(_FADE), "city query order")
    _check(common.count("_e176") == 2 and common.count("_e177") == 2 and
           common.count("float _e176 = " + _TOWN + ";\n"
                        "                float _e177 = vis_3;\n"
                        "                vis_3 = _e177 * _e176;") == 1, "sole factor consumer")
    if mode == "on":
        copied = _once(copied, _FADE, _ZERO + _FADE)
    common = _once(common, _TOWN, "f1_town_sun(vis_3, _e128, _e131, " + _TOWN[9:])
    return copied + "\n\n", common

