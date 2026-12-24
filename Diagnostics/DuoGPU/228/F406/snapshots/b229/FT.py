"""Duo 228 A1 reply. Two independent F-input exports, no disk or runtime switch."""
from hashlib import sha256
from textwrap import dedent, indent


def transform_r3(src: str, lib: str) -> str:
    """F to frozen 227 R3 only. Never invokes the A1 implementation."""
    pins = {
        "daylight": ("d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
                     "8c89653b8608a036537ba0f4b25298fb936850c71a87e798c2e59ec72fbd5ddc"),
        "clear_dusk": ("01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
                       "5c2ffed9fe83fcedf4e496f9884f6c20c4452142c4b997462e1577540592aa52"),
    }
    if lib not in pins:
        return src
    if not isinstance(src, str) or sha256(src.encode()).hexdigest() != pins[lib][0]:
        raise ValueError("R3 requires frozen F " + lib)
    caller = "    f_2.part = 3.5;\n    Surface _e4 = f_2;\n    metal::float4 _e5 = f1_landscape(_e4, g,"
    if src.count(caller) != 1 or src.count("f1_landscape(") != 2:
        raise ValueError("R3 requires the single 3.5 facade caller")
    start = src.index("inline metal::float4 f1_landscape(\n")
    stop = src.index("\nmetal::float4 landscape(\n", start)
    scope = src[start:stop]
    first = scope.index("    if (s_22.part == 7.0) {\n")
    last = scope.index("    if (landing_1) {\n        float _e3030 = gear_contact", first)
    chain = scope[first:last]
    tag = "if (s_22.part == 3.5) {\n"
    if chain.count(tag) != 1 or chain.count("f1_forward(") != 1:
        raise ValueError("R3 ambiguous facade branch")
    branch = chain.split(tag, 1)[1].splitlines()[:3]
    if (not branch[0].strip().startswith("const F1Surface valueF1 = f1_forward(")
            or branch[1].strip() != "if (valueF1.complete) { return valueF1.color; }"
            or branch[2].strip() != "c_23 = valueF1.color.xyz;"):
        raise ValueError("R3 unexpected facade branch")
    result = src[:start+first] + indent(dedent("\n".join(branch)), "    ") + "\n" + src[start+last:]
    if sha256(result.encode()).hexdigest() != pins[lib][1]:
        raise ValueError("R3 differs from archived 227 R3 " + lib)
    return result


def transform(src: str, lib: str) -> str:
    # Freeze the complete input, including caller, uniform layout, weather and
    # all callees. R3 is a verified intermediate, never an accepted input.
    hashes = {
        "daylight": ("d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
                     "8c89653b8608a036537ba0f4b25298fb936850c71a87e798c2e59ec72fbd5ddc"),
        "clear_dusk": ("01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
                       "5c2ffed9fe83fcedf4e496f9884f6c20c4452142c4b997462e1577540592aa52"),
    }
    if lib not in hashes:
        return src
    if not isinstance(src, str) or sha256(src.encode()).hexdigest() != hashes[lib][0]:
        raise ValueError("A1 requires frozen F " + lib)

    def once(s, anchor):
        if s.count(anchor) != 1:
            raise ValueError("A1 missing or duplicated anchor " + anchor)
        return s.index(anchor)

    def span(s, left, right):
        i, j = once(s, left), once(s, right)
        if j <= i:
            raise ValueError("A1 reversed anchors")
        return s[i:j]

    # Only facade_fs calls f1_landscape, forcing part=3.5. Hash-check
    # equivalence to offline R3 before specializing any material.
    once(src, "    f_2.part = 3.5;\n    Surface _e4 = f_2;\n    metal::float4 _e5 = f1_landscape(_e4, g,")
    sig = "inline metal::float4 f1_landscape(\n"
    old = span(src, sig, "\nmetal::float4 landscape(\n")
    pre = old[:once(old, "    if (s_22.part == 7.0) {\n")]
    end = old[once(old, "    if (landing_1) {\n        float _e3030 = gear_contact"):]
    dispatch = span(old, "const F1Surface valueF1 = f1_forward(", "c_23 = valueF1.color.xyz;")
    dispatch = indent("\n".join(line.strip() for line in dispatch.splitlines() if line.strip())
                      + "\n" + "c_23 = valueF1.color.xyz;\n", "    ")
    short = pre + dispatch + end
    if sha256(src.replace(old, short).encode()).hexdigest() != hashes[lib][1]:
        raise ValueError("A1 unexpected F facade control flow")

    # Every retained expression is taken from the same library. Keep the
    # original call graph available for all non-exact and unrecognized tags.
    paving = span(src, "metal::float3 district_paving(\n", "metal::float3 wall_finish(\n")
    wall = span(src, "metal::float3 wall_finish(\n", "metal::float4 kovik_pane(\n")
    forward = span(src, "inline F1Surface f1_forward(\n", sig)
    zero = paving[once(paving, "                                float _e1137 = curb_line("):]
    zero = zero[:zero.index("\n                            }")]
    street = span(paving, "    if (k_6 == 48.0) {\n", "    if ((k_6 >= 24.0)")
    street = street.replace("    }\n    if (k_6 == 46.0) {", "    } else {")
    contact = span(forward, "        metal::float3 _e2549 = street_contact(", "\n    }\n    float _e2559")
    brick_coord = span(wall, "    float horizontal = ", "    if ((k_2 == 43.0)")
    brick_span = span(wall, "        span_1 = metal::float2(0.356, 0.132);", "\n    }\n    if (k_2 == 41.0)")
    brick_tail = wall[once(wall, "    float _e215 = span_1.y;"):]
    helpers = """inline metal::float3 a1_nora_zero(
    metal::float3 c_19, metal::float3 p_42, float fp_6, metal::float3 n_12,
    metal::texture2d<float, metal::access::sample> noise_tex, metal::sampler repeat_samp
) {
""" + indent(dedent(zero), "    ") + """
    return c_19;
}

inline metal::float3 a1_nora_street(
    float k_6, metal::float3 c_19, metal::float3 p_42, float fp_6,
    metal::texture2d<float, metal::access::sample> noise_tex, metal::sampler repeat_samp
) {
""" + street + """}

inline metal::float3 a1_nora_brick(
    metal::float3 colour, metal::float3 p_43, metal::float3 n_13, float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex, metal::sampler repeat_samp
) {
    const float k_2 = 40.0;
""" + brick_coord + "    metal::float2 " + brick_span.lstrip() + "\n" + brick_tail

    # The wall branch reaches land_radiance(..., 3.5, paint.xyz), an
    # exact wrapper over the same ground_radiance(..., 1.0, 1.0). For a
    # facade base_5 and landing_1 are false. Rejoin at F's unchanged tail.
    once(src, "ground_radiance(albedo_1, p_15, n_4, dist_1, sunlit_1, part_2, transfer_1, 1.0, 1.0, g, height_tex);")
    hot = """    if (s_22.paint.w == 0.0) {
        c_23 = a1_nora_zero(c_23, p_72, footprint_1, n_27, noise_tex, repeat_samp);
    } else if (s_22.paint.w == 40.0) {
        c_23 = a1_nora_brick(c_23, p_72, n_27, footprint_1, noise_tex, repeat_samp);
    } else if ((s_22.paint.w == 48.0) || (s_22.paint.w == 46.0)) {
        c_23 = a1_nora_street(s_22.paint.w, c_23, p_72, footprint_1, noise_tex, repeat_samp);
""" + contact + """
    } else {
""" + indent(dispatch, "    ") + "    }\n"
    result = src.replace(old, helpers + pre + hot + end)
    expected = {
        "daylight": "f09e6bddd713cf29107f358b13bbec1100a2ebeb36b39fba2cdf61bac860a23f",
        "clear_dusk": "7a6a80f83d94b8ea6377bc41086dd34b47d5a7d6c42f160135d9fac4afeffcbe",
    }
    if sha256(result.encode()).hexdigest() != expected[lib]:
        raise ValueError("A1 differs from the reviewed 228 A1 " + lib)
    return result
