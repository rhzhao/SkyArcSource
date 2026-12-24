"""CBD217 G1 - WSR (window-wall single sky evaluation). DRAFT, NEVER EXECUTED.

Written by static reading only. No import, no run, no self-test was performed
(the brief forbids running scripts). Whoever wires this must copy it to a K/<code>/
write area, run their own self-test on private copies first, and treat every line
as unreviewed. It is shaped like K/FGL/patch.py so K/stock_extra.py's make() can
load it:  make('<code>', 'split')  and  make('<code>', 'reuse').

Pure function, no I/O:  apply(src: str, key: str = "reuse") -> str

Input: one of the five hardware-RT translations of
D/stock/proof/M03stable ({hardware,daylight,clear_dusk,nocturnal,night}.metal,
217 Arc07). apple.metal and post.metal are returned unchanged. Anything else, or
an already patched text, raises ValueError.

key "split"
    facade_glass is renamed facade_glass_env217 and takes the sky colour as a
    parameter; a wrapper with the original name and signature evaluates
    window_sky exactly as before and forwards it. No call site changes. The
    window-wall path still evaluates the sky twice. This is the structural
    control (pixel floor and timing offset of the split itself).

key "reuse"  (= split + one call-site line)
    district_paving passes the window_sky value it has already computed
    (_e483) straight to facade_glass_env217. The three arguments of the two
    original evaluations are bit-identical: same p, the same reflect(normalize(
    (p - origin) - eye), n) expression, and exposure differing only by the
    order of one two-factor multiplication.

Untouched: window_sky, sky_from, city_reflection, scene_ray, reflectedHit,
landscape, kovik_surface, every entry point, binding, ray, sample and FP32
expression. Text counts of g.sun.w / g.climate.x / g.atmosphere.x, window_sky(,
intersect and sample calls are meant to stay equal; the caller must verify.
"""
import hashlib

TAG = "/*WSR217*/"
KEYS = ("split", "reuse")

RT_SHA = {
    "bdb82c796c1bb692ade6520dfeff72f4c198567ff6b5640fbe44be697f0fcb9a": "hardware",
    "4425900c05c02f704919b428d71e3be5b0e7a0a0c9fa2d03b2f05dee68b04849": "daylight",
    "614a505ac36186e2e04899332856ab0718509b8b71b7741c339277a0e9880019": "clear_dusk",
    "50ae915b932226f819a8bb5ac4e6266169a09b30626645401dce067e593fda38": "nocturnal",
    "1096c8fb48eebd64114d71f4d3b7ffc915fe7966b2040cd4dca8e88a0f46c89c": "night",
}
PASS_SHA = {
    "ff6733b3f787abbb7874eec6ef1260fd6495519e2afe79a49af4677b610c6475": "apple",
    "799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9": "post",
}

SIG = "metal::float3 facade_glass(\n"
NEXT_FN = "\nmetal::float3 district_paving(\n"
BODY_OPEN = ") {\n"
FRAMED = "    bool framed,\n"
PRE_BEGIN = "    metal::float4 _e8 = g.origin;\n"
EYE = "    metal::float3 eyeRay = metal::normalize((p_41 - _e8.xyz) - _e13.xyz);\n"
RAY = "    metal::float3 ray_9 = metal::reflect(eyeRay, n_11);\n"
EXPOSURE = "    float exposure_2 = _e18 ? 0.0 : (light * _e24);\n"
SKY_LINE = "    metal::float3 _e28 = window_sky(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);\n"
ENV_LINE = "    environment = _e28;\n"

# district_paving, window-wall branch. These three lines are the equivalence
# preconditions; they are asserted, not edited.
P_DIR = "        metal::float3 dir_2 = metal::reflect(metal::normalize((p_42 - _e463.xyz) - _e468.xyz), n_12);\n"
P_EXPOSURE = "        float exposure_3 = _e481 ? 0.0 : (_e478 * light_1);\n"
P_SKY = "        metal::float3 _e483 = window_sky(p_42, dir_2, exposure_3, g, noise_tex, repeat_samp, twilight_map);\n"
CALL_OLD = "                metal::float3 _e632 = facade_glass(p_42, n_12, coating, light_1, fp_6, false, g, "
CALL_NEW = "                metal::float3 _e632 = facade_glass_env217(p_42, n_12, coating, light_1, fp_6, false, _e483, g, "

# Functions reachable from window_sky. Every texture sample inside them must
# carry an explicit level, and none may take a derivative.
SKY_CLOSURE = ("window_sky", "sky_from", "horizon", "sunColor", "twilight_sky",
               "twilight_distance", "marine_scatter", "twilight_clouds", "tw_sheet",
               "tw_sun_reach", "tw_footprint", "noise", "rotate")


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _need(text, anchor, what, count=1):
    if text.count(anchor) != count:
        raise ValueError("WSR: anchor %s occurs %d times, expected %d" % (what, text.count(anchor), count))


def _function(src, name):
    """Text of one generated function, from its signature line to the closing brace."""
    start = -1
    for prefix in ("metal::float3 ", "metal::float2 ", "float ", "bool "):
        start = src.find("\n" + prefix + name + "(\n")
        if start >= 0:
            break
    if start < 0:
        raise ValueError("WSR: function %s not found" % name)
    end = src.find("\n}\n", start)
    if end < 0:
        raise ValueError("WSR: function %s has no end" % name)
    return src[start:end + 3]


def _check_closure(src):
    for name in SKY_CLOSURE:
        body = _function(src, name)
        for banned in ("dfdx(", "dfdy(", "fwidth("):
            if banned in body:
                raise ValueError("WSR: %s takes a derivative" % name)
        for line in body.splitlines():
            if ".sample(" in line and "metal::level(" not in line:
                raise ValueError("WSR: %s samples without an explicit level" % name)


def _argument_names(head):
    """Parameter names of the generated signature, in order."""
    names = []
    for line in head[len(SIG):head.index(BODY_OPEN)].splitlines():
        line = line.strip().rstrip(",")
        if line:
            names.append(line.split()[-1])
    return names


def apply(src: str, key: str = "reuse") -> str:
    if not isinstance(src, str):
        raise TypeError("WSR: src must be str")
    if key not in KEYS:
        raise ValueError("WSR: unknown key %r, expected one of %r" % (key, KEYS))
    if "WSR217" in src or "sky217" in src or "facade_glass_env217" in src:
        raise ValueError("WSR: already applied")
    digest = _sha(src)
    if digest in PASS_SHA:
        return src
    if digest not in RT_SHA:
        raise ValueError("WSR: input is not a D/stock/proof/M03stable translation (%s)" % digest[:16])

    _need(src, SIG, "facade_glass signature")
    _need(src, NEXT_FN, "district_paving signature")
    _check_closure(src)

    a = src.index(SIG)
    b = src.index(NEXT_FN, a)
    fn = src[a:b]
    if not fn.endswith("}\n"):
        raise ValueError("WSR: facade_glass does not end where expected")
    cut = fn.index(BODY_OPEN) + len(BODY_OPEN)
    head, body = fn[:cut], fn[cut:]
    _need(head, FRAMED, "framed parameter")
    for anchor, what in ((PRE_BEGIN, "origin read"), (EYE, "eyeRay"), (RAY, "ray"),
                         (EXPOSURE, "exposure"), (SKY_LINE, "window_sky call"),
                         (ENV_LINE, "environment assignment")):
        _need(body, anchor, what)
    if SKY_LINE + ENV_LINE not in body:
        raise ValueError("WSR: window_sky call is not followed by the environment assignment")
    if body.count("window_sky(") != 1:
        raise ValueError("WSR: facade_glass must call window_sky exactly once")

    # The lines the wrapper repeats: from the first Globals read to the sky call.
    pre = body[body.index(PRE_BEGIN):body.index(SKY_LINE) + len(SKY_LINE)]
    names = _argument_names(head)
    if names[:6] != ["p_41", "n_11", "tint_3", "light", "fp_5", "framed"]:
        raise ValueError("WSR: unexpected facade_glass parameters %r" % names[:6])
    forward = ", ".join(names[:6] + ["_e28"] + names[6:])

    env_head = head.replace(SIG, TAG + "\nmetal::float3 facade_glass_env217(\n")
    env_head = env_head.replace(FRAMED, FRAMED + "    metal::float3 sky217,\n")
    env_body = body.replace(SKY_LINE + ENV_LINE, "    environment = sky217;\n")
    wrapper = head + pre + "    return facade_glass_env217(" + forward + ");\n}\n"
    out = src[:a] + env_head + env_body + "\n" + wrapper + src[b:]

    # Window-wall call site and its preconditions, all inside district_paving.
    tail = out[out.index(NEXT_FN):]
    end = tail.index("\n}\n")
    paving = tail[:end]
    for anchor, what in ((P_DIR, "district_paving dir"), (P_EXPOSURE, "district_paving exposure"),
                         (P_SKY, "district_paving window_sky"), (CALL_OLD, "district_paving facade_glass call")):
        _need(paving, anchor, what)
    if not (paving.index(P_DIR) < paving.index(P_EXPOSURE) < paving.index(P_SKY) < paving.index(CALL_OLD)):
        raise ValueError("WSR: district_paving statements are not in the expected order")
    _need(out, CALL_OLD, "facade_glass call from district_paving")

    if key == "reuse":
        out = out.replace(CALL_OLD, CALL_NEW)

    # Light post-conditions. The caller still has to compare bindings, entry
    # points, intersect counts and the clear_dusk == daylight.replace(...) relation.
    if out.count("window_sky(") != src.count("window_sky("):
        raise ValueError("WSR: window_sky call count changed")
    for token in ("g.sun.w", "g.climate.x", "g.atmosphere.x", ".sample(", ".read(", "intersect("):
        if out.count(token) != src.count(token):
            raise ValueError("WSR: count of %s changed" % token)
    return out
