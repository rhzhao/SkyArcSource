
# These four returns are reached by exact, interpolated paint.w values.
# Classification has no branch carrying derivatives or RT. It is consumed
# *after* all shadow comparisons and intersections, never before them.
_CLASS = """    bool f1_terminal = (s_22.part == 3.5) && (g.origin.w == 0.0) && (g.optics.x == 1.0) &&
        ((s_22.paint.w == 51.0) || (s_22.paint.w == 52.0) ||
         (s_22.paint.w == 47.0) || (s_22.paint.w == 53.0) || (s_22.paint.w == 49.0));
"""
_LIGHT = """    float _e226 = fbm(p_72.xz * 0.00073, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0 : ((0.9 + (0.1 * _e226)) * _e231);
"""


def _adapt(src, forward, common, mode):
    exits = forward.split(") {\n", 1)[1].split("    float material_1 =", 1)[0]
    _check(re.findall(r"s_22\.paint\.w == (\d+)\.0", exits) == ["51", "52", "47", "53", "49"],
           "terminal material predicates")
    _check(exits.count("return F1Surface {") == exits.count(", true };") == 4 and
           not re.search(r"\b(?:vis_3|light_5|jet_1)\b", exits), "live terminal light")
    if mode == "split":
        return "", common
    anchor = "    bool _e90 = no_direct_sun(g);\n"
    _check(common.index("metal::fwidth(") < common.index("night_scene(") < common.index(anchor)
           < common.index("flight_sun(") < common.index("town_sun(")
           < common.index("building_eclipse(") < common.index(_LIGHT)
           < common.index("f1_forward("), "light order")
    common = _once(common, anchor, _CLASS + anchor)
    # Only this first fbm and this first sun_visibility are dead. Fog,
    # reflections, material-specific noise and the final tonemap stay live.
    live = _LIGHT.replace("float light_5 =", "light_5 =")
    guarded = ("    float light_5 = 1.0;\n"
               "    if (!f1_terminal || _e90) {\n" +
               textwrap.indent(live, "    ") + "    }\n")
    return "", _once(common, _LIGHT, guarded)

