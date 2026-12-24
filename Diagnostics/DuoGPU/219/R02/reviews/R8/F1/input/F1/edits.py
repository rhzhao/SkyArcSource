"""JF1-R2-02 single-variable edits. Reference bodies for the standalone selectors. handoff.py checks drift."""
import re
import textwrap
from patch import _function, _once, _cut, _check


def _guard(body, begin, end, condition, targets):
    """Guard assignments only. Leave the multiply, mix and add trees intact."""
    first = re.findall(r"(?m)^( +)float " + begin + r" = ", body)
    _check(len(first) == 1, "guard site " + begin)
    pad = first[0]
    head = pad + "float " + begin + " = "
    left, rest = _cut(body, head)
    tail = pad + end
    mid, right = _cut(rest, tail)
    chunk = head + mid
    init = ""
    for name, fallback in targets:
        init += pad + "float " + name + " = " + fallback + ";\n"
        chunk = _once(chunk, "float " + name + " = ", name + " = ")
    return (left + init + pad + "if (!(" + condition + ")) {\n" +
            textwrap.indent(chunk, "    ") + pad + "}\n" + tail + right)


def _wall(src, fs, common):
    t = _function(src, "metal::float3 wall_finish")
    t = _once(t, " wall_finish(", " f1_wall_finish(")
    # k=43,44: the low-frequency wear term is not faded.
    t = _guard(t, "gap_4", "float _e79 =", "fade_2 == 0.0",
               [(x,"0.0") for x in ("gap_4","bevel","fibre","board")])
    # k=45: test the actual rounded weight, never infer it from a distance.
    w = "1.0 - metal::smoothstep(0.04, 0.275, fp_7)"
    t = _once(t, "(" + w + ")", "f1_rib_weight")
    t = _once(t, "        float fold =", "        float f1_rib_weight = " + w + ";\n        float fold =")
    t = _guard(t, "fold", "float _e136 =", "f1_rib_weight == 0.0",
               [("fold","0.0"),("gleam","0.0")])
    # k=38..41 and 64 via k=39. Do not move either sample across _e287.
    t = _guard(t, "_e269", "float lime =", "clarity == 0.0",
               [("joint_2","0.0"),("_e275","0.5")])
    t = _guard(t, "_e290", "float variation_2 =", "clarity == 0.0", [("_e290","0.5")])
    return t, _once(fs, "= wall_finish(", "= f1_wall_finish("), common


def _paving(src, fs, common):
    t = _function(src, "metal::float3 district_paving")
    t = _once(t, " district_paving(", " f1_paving(")
    # Match the entire weight in the original return expression. No shorter
    # fade range, no changes to reflection, window, park, joint or lamp math.
    rows = [
        ("_e34", "metal::float3 _e35 =", "1.0 - metal::smoothstep(0.15, 1.6, fp_6)"),
        ("_e100", "return _e88", "1.0 - metal::smoothstep(0.1, 0.65, fp_6)"),
        ("_e116", "float grain_2 =", "metal::smoothstep(0.026, 0.15, fp_6)"),
        ("_e157", "float _e161 =", "1.0 - metal::smoothstep(0.25, 1.0, fp_6)"),
        ("_e1137", "float _e1141 =", "1.0 - metal::abs(n_12.y)"),
    ]
    for variable, end, expression in rows:
        name = "f1_weight" + variable
        grain = variable == "_e116"
        t = _once(t, expression if grain else "("+expression+")", name)
        pos = "float " + variable + " ="
        pad = re.findall(r"(?m)^( +)" + pos, t)[0]
        t = _once(t, pos, "float " + name + " = " + expression + ";\n" + pad + pos)
        test = name + (" == 1.0" if grain else " == 0.0")
        t = _guard(t, variable, end, test, [(variable, "0.5" if grain else "0.0")])
    return t, _once(fs, "= district_paving(", "= f1_paving("), common


def _contact(src, fs, common):
    t = _function(src, "metal::float3 street_contact")
    t = _once(t, " street_contact(", " f1_street_contact_vis(")
    _check(fs.count("_e2549") == 2 and " * _e2549.x;" in fs, "x-only contact consumer")
    t = _once(t, "    float paved = 0.0;\n    float planted = 0.0;\n", "")
    left, rest = _cut(t, "            float edge_3 =")
    reach = "            float reach_8 ="
    _, right = _cut(rest, reach)
    t = left + "            if (weight == 0.0) { continue; }\n" + reach + right
    t = _once(t, "    float _e186 = paved;\n    float _e187 = planted;\n", "")
    t = _once(t, "_e185, _e186, _e187", "_e185, 0.0, 0.0")
    # Retain the rounded length and saturate. Comparing squared gaps can
    # change the result by one ULP at the support boundary.
    screen = """            float _e61 = blocks[index_3 + 2u].w;
            if (_e61 < 0.0) {
                continue;
            }
"""
    t = _once(t, screen, "")
    start = "            float _e177 = sq("
    t = _once(t, start, "            if (_e174 == 1.0) { continue; }\n" + screen + start)
    # Original loop increments j at its top, also on both continue paths.
    _check(t.count("continue;") == 3 and t.count("LOOP_IS_BOUNDED") == 1, "contact progress")
    return t, _once(fs, "= street_contact(", "= f1_street_contact_vis("), common


def _bed(src, fs, common):
    eclipse = _function(src, "float building_eclipse")
    ground = _function(src, "metal::float3 ground_radiance")
    land = _function(src, "metal::float3 land_radiance")
    pair = ", f1_height, f1_ready"
    value = ",\n    float f1_height, bool f1_ready\n) {"
    output = ",\n    thread float& f1_height, thread bool& f1_ready\n) {"
    eclipse = _once(eclipse, " building_eclipse(", " f1_building_eclipse(")
    eclipse = _once(eclipse, "\n) {", output)
    sample = "    float _e14 = bed(p_33.xz, height_tex);\n"
    eclipse = _once(eclipse, sample, sample + "    f1_height = _e14;\n    f1_ready = true;\n")
    ground = _once(ground, " ground_radiance(", " f1_ground_radiance(")
    ground = _once(ground, "\n) {", value)
    # A miss reads at the original program point and only in the original
    # branch. The stored scalar belongs exclusively to this invocation.
    read = "bed(p_14.xz, height_tex)"
    ground = _once(ground, read, "f1_ready ? f1_height : " + read)
    land = _once(land, " land_radiance(", " f1_land_radiance(")
    land = _once(land, "\n) {", value)
    land = _once(land, "= ground_radiance(", "= f1_ground_radiance(")
    land = _once(land, "g, height_tex);", "g, height_tex" + pair + ");")
    fs = _once(fs, "\n) {", value)
    fs, n = re.subn(r"= land_radiance\((\w+, p_72, [^;]+, g, height_tex)\);",
                    r"= f1_land_radiance(\1" + pair + ");", fs)
    _check(n == 2, "two p_72 land calls")
    common = _once(common, "    float contact_1 = 1.0;\n",
                   "    float contact_1 = 1.0;\n    float f1_height = 0.0;\n    bool f1_ready = false;\n")
    for name, expected in (("building_eclipse", "(p_72, g, repeat_samp, height_tex,"),
                           ("f1_forward", "(s_22, p_72,"), ("ground_radiance", "(_e3031, p_72,")):
        # Only match the final ground tail. Other geometry positions retain A.
        pre = "= " + name + expected
        other = name if name == "f1_forward" else "f1_" + name
        left, rest = _cut(common, pre)
        args, close, right = rest.partition(");")
        _check(close and "\n" not in args and "height_tex" in expected + args, "same height texture")
        common = left + "= " + other + expected + args + pair + close + right
    return "\n\n".join([eclipse,ground,land]), fs, common



def _corner(src, fs, common):
    # Separate from reuse. Every invocation reads b,c and the one selected
    # corner. Use a single rounded predicate for the address and the return.
    t = _function(src, "float bed")
    t = _once(t, " bed(", " f1_bed(")
    pred = "((d_6.x + d_6.y) > 1.0)"
    t = _once(t, "return " + pred + " ?", "return f1_upper ?")
    t = _once(t, "    metal::float4 _e25 = height_tex.read(metal::uint2(m), 0);",
              "    bool f1_upper = " + pred + ";\n"
              "    metal::int2 corner = f1_upper ? (m + metal::int2(1)) : m;\n"
              "    metal::float4 _e25 = height_tex.read(metal::uint2(corner), 0);")
    t = _once(t, "    metal::float4 _e48 = height_tex.read(metal::uint2(m + metal::int2(1)), 0);\n"
                 "    float e = _e48.x;", "    float e = _e25.x;")
    _check(t.count(".read(") == 3, "corner read count")
    helpers = [t]
    for sig, name in [("float", "building_eclipse"), ("metal::float3", "ground_radiance"),
                      ("metal::float3", "land_radiance")]:
        body = _function(src, sig + " " + name)
        body = _once(body, " " + name + "(", " f1_" + name + "(")
        target = "ground_radiance" if name == "land_radiance" else "bed"
        helpers.append(_once(body, "= " + target + "(", "= f1_" + target + "("))
    _check(fs.count("= land_radiance(") == 2, "land sites")
    fs = fs.replace("= land_radiance(", "= f1_land_radiance(")
    for target in ("building_eclipse(p_72,", "ground_radiance(_e3031, p_72,"):
        common = _once(common, "= " + target, "= f1_" + target)
    return "\n\n".join(helpers), fs, common

