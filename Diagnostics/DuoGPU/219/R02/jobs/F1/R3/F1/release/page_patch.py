"""Build 219 R02 / JF1-01 standalone companion. One frozen 218 A1 source in, one MSL source out.

No reads or writes on import or transform. The host owns packaging and fallback.
"""
import hashlib
import re
import textwrap


_A1 = frozenset((
    "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
    "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
    "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
    "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
))


def _check(ok, reason):
    if not ok:
        raise ValueError("F1: " + reason)


def _cut(s, anchor):
    _check(s.count(anchor) == 1, "missing/ambiguous anchor " + repr(anchor[:76]))
    return s.split(anchor, 1)


def _once(s, anchor, replacement):
    left, right = _cut(s, anchor)
    return left + replacement + right


def _function(src, signature):
    _, rest = _cut(src, "\n" + signature + "(\n")
    body, end, _ = rest.partition("\n}")
    _check(end and body.count("{") == 1 + body.count("}"), "body of " + signature)
    return signature + "(\n" + body + end


_ARGS = """    Surface s_22,
    metal::float3 p_72, metal::float3 n_27, float dist_16, float footprint_1,
    float light_5, float vis_3, metal::float3 c_23,
"""
_VALUES = "s_22, p_72, n_27, dist_16, footprint_1, light_5, vis_3, c_23, "
_START = "                                if (s_22.part == 3.5) {\n"
_END = "                                } else {\n"


def _arm(land):
    """Cut at the matching outer else. Never infer the end from a temporary."""
    _, rest = _cut(land, _START)
    depth = 1
    for i, line in enumerate(rest.splitlines(keepends=True)):
        if depth == 1 and line == _END:
            return "".join(rest.splitlines(keepends=True)[:i])
        depth += line.count("{") - line.count("}")
        _check(depth >= 1, "facade block ended without its else")
    raise ValueError("F1: unclosed 3.5 dispatch")



_LANG = "// language: metal2.4\n"

def _anchor(s, pattern):
    hits = list(re.finditer(pattern, s, re.MULTILINE))
    _check(len(hits)==1, "non-unique structure " + pattern)
    return hits[0].group()


def _radiance(land):
    return _anchor(land, r"^    metal::float3 \w+ = c_23;$(?=\n    metal::float3 \w+ = n_27;\n    float \w+ = vis_3;)")

_FOG_ARGS = ", s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume"
_PAVE_BIND = ("g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, "
              "nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes")


def _validate(src, mode):
    _check(mode in ("split", "on"), "unknown mode")
    _check("// duo219 " not in src and "f1_forward(" not in src, "already patched")
    _check(hashlib.sha256(src.encode("utf-8")).hexdigest() in _A1, "wrong A1 input")


def _section(s, start, end):
    _, rest = _cut(s, start)
    return start + _cut(rest, end)[0]


def _block(text, start):
    """Complete braced Naga block. Handles the nested roof and metal arms."""
    _, rest = _cut(text, start)
    _check(start.endswith("{"), "block opening")
    depth = 1
    for i, ch in enumerate(rest):
        depth += int(ch == "{") - int(ch == "}")
        if depth == 0:
            return start + rest[:i+1]
    raise ValueError("F1: missing closing brace")


def _reindent(body, n=4):
    return textwrap.indent(textwrap.dedent(body), " " * n)


def _arms(land):
    """Lift the actual nine exits to linear radiance, retaining every operand.

    The caller has a single daytime fog/tonemap. The air, metal, wall, glass,
    water and window cases must never be passed through ground lighting twice.
    """
    branch = textwrap.dedent(_arm(land))
    pattern = (r"(?m)^([ ]+)metal::float3 (_e\d+) = fog\((.+)" + re.escape(_FOG_ARGS) +
               r"\);\n\1metal::float4 (_e\d+) = tonemap\(\2\);\n\1return \4;")
    linear, n = re.subn(pattern, r"\1return \3;", branch)
    _check(n == 9 and "tonemap(" not in linear and "fog(" not in linear, "nine linear exits")
    tests = re.findall(r"(?m)^if \(.+?\) \{$", linear)
    _check(len(tests) == 10, "material predicates")
    tags = ("51.0", "52.0", "47.0", "49.0", "54.0", "32.0", "38.0", "33.0", "24.0", "31.0")
    _check(all(t in test for t, test in zip(tags, tests)), "material order")
    cases = [_block(linear, test) + "\n" for test in tests]
    cases[9] = "float _e2559 = n_27.y;\n" + cases[9]
    number = "float material_1 = metal::rint(s_22.paint.w);\n"
    entry = _anchor(linear, r"^metal::float3 \w+ = n_27;\n(?=float \w+ = vis_3;\nmetal::float3 \w+ = district_paving\()")
    paving = _section(linear, entry, tests[8])
    _check("".join(cases[:4]) + number + "".join(cases[4:8]) +
           paving + "".join(cases[8:]) == linear, "no unaccounted material operations")
    return cases, number, paving


_FORWARD = ("g", "noise_tex", "repeat_samp", "height_tex", "blocks", "_buffer_sizes")


def _compact(land):
    """Keep the 3.5 path only. All other part values use A1 landscape.

    Copy the derivative prologue byte for byte, including the two-sided ridge
    test. Leave the landing calculation and runtime lighting factors intact.
    No shadow-test order, comparison sample or MSL binding is hoisted.
    """
    prefix, _ = _cut(land, "    if ((base_5 && (dist_16 >= 5180.0)) && !(airport_2)) {")
    for local in ("float foam_1 = {};", "metal::float3 froth_color = metal::float3(0.62, 0.75, 0.76);",
                  "metal::float3 surface = {};", "float exposed = 1.0;",
                  "metal::float3 finish = {};", "metal::float3 reflectedSky = metal::float3(0.0);"):
        prefix = _once(prefix, "    " + local + "\n", "")
    common = _section(land, "    bool _e90 = no_direct_sun(g);", "    if (s_22.part == 7.0) {")
    # These two predicates exclude 3.5. Leave the sky, flight, crown, district,
    # shadow rays and building eclipse computations of every receiver intact.
    for needle in ("detail_sun(", "0.97 * s_22.occlusion.x"):
        test = next(line for line in reversed(common[:common.index(needle)].splitlines())
                        if line.startswith("        if ") and line.endswith("{"))
        block = _block(common, test)
        _check(needle in block and "3.5" not in test, "non-facade condition")
        common = _once(common, block + "\n", "")
    prologue = prefix + common
    prologue = _once(prologue, "metal::float4 landscape(", "metal::float4 f1_landscape(")
    _check(prologue.index("district_normal(") < prologue.index("metal::fwidth(") <
           prologue.index("at_night(") < prologue.index("flight_sun(") <
           prologue.index("crown_sun(") < prologue.index("district_shadow(") <
           prologue.index("town_sun(") < prologue.index("building_eclipse(") <
           prologue.index("sun_visibility("), "derivative and shadow order")
    # Forwarding jet and contact as parameters preserves the same call to
    # ground_radiance. Its penumbra and all input reads stay in A1 code.
    landing = _anchor(land, r"^    if \(landing_1\) \{\n        float \w+ = gear_contact\(")
    prologue += _section(land, landing, _radiance(land))
    tail = _cut(land, "    metal::float3 lit_9 = ")[1].split("\n", 1)[1]
    args = _VALUES + "base_5, jet_1, contact_1, " + ", ".join(_FORWARD)
    result = prologue + "    metal::float3 lit_9 = f1_forward(" + args + ");\n" + tail
    return _page_prologue(result)


def _forward(land):
    params = land.split("\n) {", 1)[0].splitlines()[2:]
    bindings = _FORWARD
    resources = [s.rstrip(",") for s in params if s.rstrip(",").split()[-1] in bindings]
    _check(tuple(s.split()[-1] for s in resources) == bindings, "forward resources")
    cases, number, paving = _arms(land)
    start = ("metal::float3 f1_forward(\n" + _ARGS +
             "    bool base_5, float jet_1, float contact_1,\n" +
             ",\n".join(resources) + "\n) {\n    metal::float3 finish = {};\n")
    # 33/34/35 are *raw*, not rounded IDs. Near-integer interpolants that
    # miss this exact test must go through the default bond, even on JF1.
    body = cases[7] + number
    hot = cases[6] + cases[2]
    body += hot
    n = _anchor(paving, r"^metal::float3 \w+ = n_27;$").split()[1]
    vis = _anchor(paving, r"^float \w+ = vis_3;$").split()[1]
    args = "s_22.paint, p_72, footprint_1, " + n
    paving = _once(paving, "district_paving(" + args + ", light_5 * " + vis + ", " + _PAVE_BIND + ")",
                   "f1_core_paving(" + args + ", noise_tex, repeat_samp)")
    body += paving + cases[8]
    ground = _section(land, _radiance(land), _anchor(land, r"^    metal::float3 \w+ = fog\(lit_9,"))
    result = start + _reindent(body) + ground + "    return lit_9;\n}"
    return result


def _paving(src):
    """The four approved paving cases plus A1's default grey bond."""
    a = _function(src, "metal::float3 district_paving")
    bond = _section(a, _anchor(a, r"^ {32}float \w+ = curb_line\(metal::fract\(p_42.y"),
                    "                            }\n")
    tail = "    metal::float3 _e1156 = c_19;\n    return _e1156;\n}"
    _check(a.endswith(tail), "paving tail")
    top = _section(a, "    if ((k_6 == 66.0) || (k_6 == 65.0)) {", "    if ((k_6 >= 24.0)")
    tiles = re.findall(r"(?m)^    if \(.+\) \{$", top)
    _check(len(tiles) == 4, "tile families")
    tile_blocks = [_block(top, test) + "\n" for test in tiles]
    _check("".join(tile_blocks) == top, "paving extraction")
    front = "".join(tile_blocks[i] for i in (2, 3, 0, 1))
    head = """metal::float3 f1_core_paving(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 c_19 = a_8.xyz;
    metal::float2 uv_3 = {};
    float k_6 = metal::rint(a_8.w);
"""
    return head + front + _reindent(bond) + tail


def _drop_unused(function):
    """Remove internal parameters only. Leave the public Metal ABI alone."""
    decl, body = _cut(function, "\n) {\n")
    for k in ("vehicleColors", "nativeVehicle", "surfaceColors"):
        decl, count = re.subn(r"(?m)^    [^\n]+ " + k + r",\n", "", decl)
        _check(count == 1 and k not in body, "reflection-only argument " + k)
    return decl + "\n) {\n" + body


def _page_sun(src):
    """Only the *shadow* side of city_query. Keep original any→closest retry."""
    query = _function(src, "CityHit city_query")
    query = _cut(query, "    metal::float2 _e39 = reflectedHit(")[0]
    query = _once(query, "CityHit city_query(", "CityHit f1_shadow_query(")
    query = _once(query, "    bool shadow,\n", "")
    query = _once(query, "    device type_15 const& surfaceColors,\n", "")
    query = _once(query, " nativeScene,\n    constant _mslBufferSizes& _buffer_sizes\n", " nativeScene\n")
    query = _once(query, "    if (shadow) {\n", "    {\n") + "}"
    sun = _function(src, "float town_sun")
    sun = _once(sun, "float town_sun(", "float f1_town_sun(")
    sun = _once(sun, "    device type_15 const& surfaceColors,\n", "")
    sun = _once(sun, "= city_query(", "= f1_shadow_query(")
    sun = _once(sun, ", true, g, nativeScene, surfaceColors, _buffer_sizes);", ", g, nativeScene);")
    _check(query.count("nativeAny(") == query.count("nativeHit(") == 1 and
           "reflectedHit" not in query and "surfaceColors" not in sun, "opaque shadow closure")
    return query + "\n\n" + sun


def _page_night(src):
    """Dynamic hardware only. Keep real airport, lamp, drum and station light.

    The 3.5 opaque whitelist excludes rivers, glass, lit rooms, roads and
    moving effects. No static nocturnal library requires this function.
    """
    night = _function(src, "metal::float3 night_scene")
    night = _once(night, "metal::float3 night_scene(", "metal::float3 f1_page_night(")
    for k in ("nativeScene", "surfaceColors"):
        night, n = re.subn(r"(?m)^    [^\n]+ " + k + r",\n", "", night)
        _check(n == 1, "night " + k)
    # Keep the original 47 exit, airport paving and the entire 61..65 group.
    night = _once(night, _section(night, "    if (s_20.part < 0.5) {",
                                   "    if (((s_20.part == 4.0) ||"), "")
    night = _once(night, _section(night, "    if ((s_20.part == 7.0) ||",
                                   "        if (airport && ((k_8 == 48.0)"), "    {\n")
    # No allowed k selects a room, glass or terminal. Preserve the original
    # wall/brick receiver predicate and the call to lamp_irradiance.
    rooms = _section(night, "    if ((metal::abs(n_26.y) < 0.67)", "    metal::float3 _e888 = c_22;")
    night = _once(night, rooms, "")
    night = _once(night, "    bool terminal_1 = (s_20.part == 8.0) && airport;\n", "")
    _check(night.count("lamp_irradiance(") == 2 and "city_ray(" not in night, "night closure")
    return night


def _page_prologue(compact):
    compact = _once(compact, "metal::float4 f1_landscape(", "metal::float4 f1_opaque_core(")
    compact = _once(compact, "= night_scene(", "= f1_page_night(")
    compact = _once(compact, ", twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);",
                    ", twilight_map, blocks, _buffer_sizes);")
    compact = _once(compact, "town_sun(p_72, dist_16, g, nativeScene, surfaceColors, blocks,",
                    "f1_town_sun(p_72, dist_16, g, nativeScene, blocks,")
    return _drop_unused(compact)


def _insert(src, tag, body, target):
    land = _function(src, "metal::float4 landscape")
    entry = _function(src, "fragment facade_fsOutput facade_fs")
    _check(entry.count("f_2.part = 3.5;") == 1, "packed facade tag")
    changed = _once(entry, "= landscape(", "= " + target + "(")
    changed = _once(changed, ", vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief,",
                        ", nativeScene, nativeRelief,")
    _check("[[" not in body and body.count("{") == body.count("}"), "helper scope")
    out = _once(src, land, body + "\n\n" + land)
    out = _once(out, entry, changed)
    _check(out.count("= landscape(") == 4,
           "view separation")
    return _once(out, _LANG, _LANG + "// duo219 " + tag + "\n")


def _literal(src: str, mode="on") -> str:
    """Separate PSO library, never a drop-in replacement for all facade draws.

    C03 must compile the ordinary PSO from A and select this PSO only for
    runs proven by the same immutable page. Off/constant night need no PSO.
    """
    if mode == "off":
        return src
    _validate(src, mode)
    land = _function(src, "metal::float4 landscape")
    if mode == "split":
        # Pure interface control. Defined after landscape so the A1 call is
        # visible in MSL. A1, including its material arm, remains intact.
        entry = _function(src, "fragment facade_fsOutput facade_fs")
        signature = _cut(land, "\n) {\n")[0].replace(" landscape(", " f1_page_split(")
        args = [line.rstrip(",").split()[-1] for line in signature.splitlines()[1:]]
        wrapper = signature + "\n) {\n    return landscape(" + ", ".join(args) + ");\n}"
        out = _once(src, land, land + "\n\n" + wrapper)
        out = _once(out, entry, _once(entry, "= landscape(", "= f1_page_split("))
        return _once(out, _LANG, _LANG + "// duo219 JF1-01 split\n")
    common = _compact(land)
    # Generate the same companion shape everywhere. Night selection MUST use A.
    # It is source-identical in the daylight chain (at_night becomes false).
    helpers = [_page_sun(src), _page_night(src)]
    helpers.extend((_paving(src), _forward(land), common))
    body = "\n\n".join(helpers)
    for banned in ("reflectedHit(", "city_ray(", "city_query(", "vehicleColors", "nativeVehicle",
                   "surfaceColors", "water_radiance(", "kovik_surface(", "facade_glass("):
        _check(banned not in body, "reflection in opaque core " + banned)
    return _insert(src, "JF1-01 on", body, "f1_opaque_core")


# The original night library alone takes no Globals argument. Use the
# complete hardware A1 predicate at the same position, including sunset.
# Daylight has positive gain, nocturnal has zero gain and zero period bits.
# The generic library remains valid for continuous time and weather.
_PREDICATE = """bool f1_at_night(
    constant Globals& g
) {
    float _e3 = g.sun.w;
    bool _e6 = sunset(g);
    return (_e3 == 0.0) && !(_e6);
}"""


def transform(src: str, mode="on") -> str:
    out = _literal(src, mode)
    if mode == "off" or mode == "split":
        return out
    predicate = _PREDICATE
    if hashlib.sha256(src.encode("utf-8")).hexdigest() == "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877":
        predicate = _once(predicate, "g.sun.w", "0.24f")
    clone = _function(out, "metal::float4 f1_opaque_core")
    step = re.findall(r"(?m)^    bool _e60 = at_night\((?:g)?\);$", clone)
    _check(len(step) == 1, "period call")
    new = _once(clone, step[0], "    bool _e60 = f1_at_night(g);")
    return _once(out, clone, predicate + "\n\n" + new)
