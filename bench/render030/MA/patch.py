"""Sprint 217 MA. Handwritten MSL facade_glass module (FP32, hardware RT intact).

apply(src: str, keys=None) -> str
  keys=None  -> whole module (all KEYS).
  keys="sky" or ("sky",) -> single-key attribution, always from the pristine text.

Pure function, no I/O. Input must be one of the five pristine B translations
(D/proof/M03stable/{hardware,daylight,clear_dusk,nocturnal,night}.metal); any
other SHA-256, a stacked/second application, or a drifted anchor raises.

Every rewrite keeps the original FP32 operation trees, operand order and
literals; it only removes recomputation and loop/indexing overhead:
  view     : one (p - origin - eye) vector shared by eyeRay and the city
             reflection distance, one dot(n, sun) shared by exposure and the
             gloss horizon fade, city_reflection inlined (same early-out,
             same scene_ray call / ray origin / fp / dist / fade).
  sky      : facade_glass uses window_sky_fg: the sun-disc pow(x,23/162/920)
             of window_sky are computed once and handed to sky_from, which
             computes the same pows from the same x (sky_from_fgcore with a
             constant-false flag keeps every other caller unchanged).
  ridge    : ridge-occlusion loop unrolled with the literal distances,
             normalize(ray.xz) hoisted, height texture size read once.
  pane_sky : the two window_sky calls outside facade_glass (district_paving
             tower glass, landscape ordinary pane) use window_sky_fg too.
Specialised constants (g.sun.w / g.climate.x / g.atmosphere.x or their
folded literals) are copied from the input, so read counts and the
pipeline.rs clear == daylight.replace(...) identity are preserved.
"""
import hashlib
import re

KEYS = ("view", "sky", "ridge", "pane_sky")
MARK = "/*MA217*/"

PRISTINE = {
    "909b0d731ccdcc2eb97f24c457deef017dc63df2db8660d8afba75bb1ca1361a": "hardware",
    "e312480f2438e47838093572b08475987f0b3e21530d366dbc619f364737894a": "daylight",
    "6dcaa77721ff839609842e60b3ad0039d881b34b07dd3eb41ec740c8c50d4c34": "clear_dusk",
    "01fbe86d9bfd5b4b7a94444bb51f62463270cc5dcce93a6c62286518aaa74931": "nocturnal",
    "f537edea2d1c3a2d2b9d2cb1a18ffdd06d520094f8b82ec4af7e7431fd0a647a": "night",
}
CLEAR_TOKENS = ("g.sun.w", "g.climate.x", "g.atmosphere.x")

FG_PARAMS = """    metal::float3 p_41,
    metal::float3 n_11,
    metal::float3 tint_3,
    float light,
    float fp_5,
    bool framed,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
"""
RES = ("noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, "
       "nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes")


def _one(text, pattern, flags=re.MULTILINE):
    m = list(re.finditer(pattern, text, flags))
    if len(m) != 1:
        raise ValueError("MA217: expected one anchor, found %d: %s" % (len(m), pattern[:80]))
    return m[0]


def _func(src, ret, name):
    """Span of a top-level generated function (signature through closing brace)."""
    m = _one(src, rf"^{re.escape(ret)} {name}\(\n(?:    .*\n)+?\) {{\n(?:.*\n)*?}}\n")
    return m.start(), m.end()


# ----------------------------------------------------------------- sky ----

def _sky_helpers(src):
    s, e = _func(src, "metal::float3", "sky_from")
    text = src[s:e]
    head, body = text.split(") {\n", 1)
    if "    metal::texture2d<float, metal::access::sample> twilight_map\n" not in head:
        raise ValueError("MA217: sky_from signature changed")
    _one(body, r"^    float _e20 = sat\(metal::dot\(rd_6, _e17\.xyz\)\);$")
    _one(body, r"^    metal::float4 _e17 = g\.sun;$")
    for k in ("23.0", "162.0", "920.0"):
        tok = "metal::pow(_e20, %s)" % k
        if body.count(tok) != 2:
            raise ValueError("MA217: sky_from disc pow layout changed (%s)" % k)
        body = body.replace(tok, "(fg_have ? fg_p%s : %s)" % (k[:-2], tok))
    core = (head.replace("metal::float3 sky_from(", "metal::float3 sky_from_fgcore(", 1)
            .replace("    metal::texture2d<float, metal::access::sample> twilight_map\n",
                     "    metal::texture2d<float, metal::access::sample> twilight_map,\n"
                     "    bool fg_have,\n    float fg_p23,\n    float fg_p162,\n    float fg_p920\n", 1)
            + ") {\n    " + MARK + "\n" + body)
    wrapper = head + ") {\n    return sky_from_fgcore(world, rd_6, g, noise_tex, repeat_samp, twilight_map, false, 0.0, 0.0, 0.0);\n}\n"
    src = src[:s] + core + "\n" + wrapper + src[e:]

    s, e = _func(src, "metal::float3", "window_sky")
    ws = src[s:e]
    want = ("    metal::float4 _e5 = g.sun;\n"
            "    float _e8 = sat(metal::dot(dir_1, _e5.xyz));\n"
            "    float disc_2 = ((0.454 * metal::pow(_e8, 23.0)) + (0.81 * metal::pow(_e8, 162.0))) + (1.02 * metal::pow(_e8, 920.0));\n"
            "    metal::float3 _e25 = sky_from(p_40, dir_1, g, noise_tex, repeat_samp, twilight_map);\n"
            "    metal::float3 _e26 = sunColor(g);\n"
            "    float _e28 = sat(exposure);\n"
            "    return metal::max(metal::float3(0.0), _e25 - ((_e26 * disc_2) * (1.0 - _e28)));\n}\n")
    if not ws.endswith(want):
        raise ValueError("MA217: window_sky body changed")
    fg = (ws.split(") {\n", 1)[0].replace("metal::float3 window_sky(", "metal::float3 window_sky_fg(", 1)
          + ") {\n    " + MARK + "\n"
          "    metal::float4 _e5 = g.sun;\n"
          "    float _e8 = sat(metal::dot(dir_1, _e5.xyz));\n"
          "    float fg_p23 = metal::pow(_e8, 23.0);\n"
          "    float fg_p162 = metal::pow(_e8, 162.0);\n"
          "    float fg_p920 = metal::pow(_e8, 920.0);\n"
          "    float disc_2 = ((0.454 * fg_p23) + (0.81 * fg_p162)) + (1.02 * fg_p920);\n"
          "    metal::float3 _e25 = sky_from_fgcore(p_40, dir_1, g, noise_tex, repeat_samp, twilight_map, true, fg_p23, fg_p162, fg_p920);\n"
          "    metal::float3 _e26 = sunColor(g);\n"
          "    float _e28 = sat(exposure);\n"
          "    return metal::max(metal::float3(0.0), _e25 - ((_e26 * disc_2) * (1.0 - _e28)));\n}\n")
    return src[:e] + "\n" + fg + src[e:]


# --------------------------------------------------------------- ridge ----

def _bed_helper(src):
    s, e = _func(src, "float", "bed")
    text = src[s:e]
    line = ("    float edge = static_cast<float>(metal::uint2(height_tex.get_width(0), "
            "height_tex.get_height(0)).x - 1u);\n")
    if text.count(line) != 1:
        raise ValueError("MA217: bed layout changed")
    fg = (text.replace("float bed(\n", "float bed_fg(\n", 1)
          .replace("    metal::texture2d<float, metal::access::sample> height_tex\n",
                   "    metal::texture2d<float, metal::access::sample> height_tex,\n    float edge\n", 1)
          .replace(") {\n", ") {\n    " + MARK + "\n", 1)
          .replace(line, ""))
    return src[:e] + "\n" + fg + src[e:]


# -------------------------------------------------------- facade_glass ----

def _tokens(body):
    c = _one(body, r"^        float _e\d+ = (.+);\n        float _e\d+ = (.+);\n        environment = metal::mix\(_e\d+, metal::float3\(0\.69")
    b = _one(body, r"^    float _e\d+ = (.+);\n    metal::float3 back = ")
    f = _one(body, r"^        float (_e\d+) = (.+);\n        float _e\d+ = sq\(1\.0 - \1\);")
    return c[1], c[2], b[1], f[2]


ORIGINAL_SHAPE = [  # every original statement we re-express must still be there
    r"metal::float3 eyeRay = metal::normalize\(\(p_41 - _e8\.xyz\) - _e13\.xyz\);",
    r"metal::float3 ray_9 = metal::reflect\(eyeRay, n_11\);",
    r"float exposure_2 = _e18 \? 0\.0 : \(light \* _e24\);",
    r"window_sky\(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map\);",
    r"wind_coord\(p_41 \+ \(ray_9 \* metal::max\(1\.0, \(2450\.0 - p_41\.y\) / ray_9\.y\)\), g\);",
    r"metal::float3\(0\.69, 0\.74, 0\.79\) \* \(0\.44 \+ \(0\.56 \* _e62\)\), 0\.64 \* metal::smoothstep\(0\.43, 0\.68, _e53 \+ \(0\.035 \* _e73\)\)\);",
    r"float blend_1 = metal::smoothstep\(-0\.04, 0\.06, ray_9\.y\);",
    r"if \(\(_e88 >= 0\.0\) && \(\(_e94 < 0\.5\) \|\| \(_e100 > 0\.5\)\)\) \{",
    r"float d_10 = metal::float3\(420\.0, 2250\.0, 6380\.0\)\[_e116\];",
    r"bed\(p_41\.xz \+ \(metal::normalize\(ray_9\.xz \+ metal::float2\(0\.00001\)\) \* d_10\), height_tex\);",
    r"ridge = metal::max\(_e118, \(metal::max\(_e127, 0\.0\) - p_41\.y\) / d_10\);",
    r"float slope_3 = ray_9\.y / metal::max\(metal::length\(ray_9\.xz\), 0\.001\);",
    r"environment = metal::mix\(metal::float3\(0\.073, 0\.112, 0\.12\), _e147, metal::smoothstep\(_e148 - 0\.017, _e151 \+ 0\.017, slope_3\)\);",
    r"environment = metal::mix\(metal::float3\(0\.042, 0\.097, 0\.105\), _e163, blend_1\);",
    r"city_reflection\(p_41, n_11, ray_9, fp_5, _e165, g, " + re.escape(RES) + r"\);",
    r"float fresnel = 0\.055 \+ \(0\.945 \* metal::pow\(1\.0 - _e169, 5\.0\)\);",
    r"float gloss_1 = _e18 \? 0\.0 : metal::pow\(_e183, 1650\.0 / \(1\.0 \+ \(metal::min\(fp_5, 3\.0\) \* 2\.0\)\)\);",
    r"metal::float3 back = \(tint_3 \* \(0\.28 \+ \(0\.23 \* _e198\)\)\) \+ metal::float3\(0\.009, 0\.016, 0\.021\);",
    r"float clear_3 = 1\.0 - metal::smoothstep\(0\.049, 0\.084, tint_3\.x\);",
    r"float faceWeight = \(_e226 > 0\.5\) \? \(0\.25 \+ \(0\.39 \* clear_3\)\) : \(0\.15 \+ \(0\.18 \* clear_3\)\);",
    r"metal::float3 glass_2 = metal::mix\(back \* \(0\.5 \+ \(0\.71 \* exposure_2\)\), _e166 \* \(1\.0 - \(_e235 \* \(0\.43 - \(0\.52 \* metal::smoothstep\(0\.0, 0\.46, exposure_2\)\)\)\)\), metal::mix\(faceWeight, 0\.965, fresnel\)\) \+ \(\(\(\(\(_e250 \* gloss_1\) \* light\) \* metal::smoothstep\(0\.0, 0\.07, metal::dot\(n_11, _e257\.xyz\)\)\) \* \(0\.69 \+ \(1\.6 \* fresnel\)\)\) \* blend_1\);",
    r"float occupied = metal::smoothstep\(0\.103, 0\.131, tint_3\.x\) \* _e279;",
    r"return glass_2 \+ \(\(metal::float3\(0\.63, 0\.34, 0\.14\) \* occupied\) \* \(1\.0 - fresnel\)\);",
    r"metal::float2 cells = metal::float2\(\(metal::abs\(n_11\.x\) > metal::abs\(n_11\.z\)\) \? p_41\.z : p_41\.x, p_41\.y\) / metal::float2\(2\.55, 3\.35\);",
    r"float mullion = metal::max\(_e313, _e318\);",
    r"return metal::mix\(glass_2, metal::float3\(0\.024, 0\.036, 0\.051\), \(0\.67 \* mullion\) \* \(1\.0 - metal::smoothstep\(0\.15, 0\.56, fp_5\)\)\);",
]

CITY_SHAPE = (
    "    float dist_15 = metal::length((p_30 - _e7.xyz) - _e12.xyz);\n"
    "    float _e19 = g.optics.x;\n"
    "    float _e25 = g.origin.w;\n"
    "    if (((_e19 < 0.5) || (_e25 > 0.5)) || (dist_15 >= 3200.0)) {\n"
    "        return background;\n    }\n"
    "    metal::float3 o_3 = p_30 + (((metal::dot(n_8, ray_6) > 0.0) ? n_8 : -(n_8)) * 0.11);\n"
    "    Bounce _e41 = scene_ray(o_3, ray_6, fp_2, dist_15, false, g, " + RES + ");\n"
    "    return metal::mix(background, _e41.rgb, _e41.weight * (1.0 - metal::smoothstep(2350.0, 3200.0, dist_15)));\n}\n")


def _facade(src, keys):
    s, e = _func(src, "metal::float3", "facade_glass")
    text = src[s:e]
    head, body = text.split(") {\n", 1)
    if head + ") {\n" != "metal::float3 facade_glass(\n" + FG_PARAMS + ") {\n":
        raise ValueError("MA217: facade_glass signature/ABI changed")
    for pat in ORIGINAL_SHAPE:
        _one(body, pat)
    cs, ce = _func(src, "metal::float3", "city_reflection")
    if not src[cs:ce].endswith(CITY_SHAPE):
        raise ValueError("MA217: city_reflection body changed")
    t62, t73, t198, t276 = _tokens(body)
    view, sky, ridge = "view" in keys, "sky" in keys, "ridge" in keys

    o = ["    " + MARK]
    if view:
        o += ["    metal::float4 _e8 = g.origin;",
              "    metal::float4 _e13 = g.eye;",
              "    metal::float3 fg_view = (p_41 - _e8.xyz) - _e13.xyz;",
              "    metal::float3 eyeRay = metal::normalize(fg_view);"]
    else:
        o += ["    metal::float4 _e8 = g.origin;",
              "    metal::float4 _e13 = g.eye;",
              "    metal::float3 eyeRay = metal::normalize((p_41 - _e8.xyz) - _e13.xyz);"]
    o += ["    metal::float3 ray_9 = metal::reflect(eyeRay, n_11);",
          "    bool _e18 = no_direct_sun(g);",
          "    metal::float4 _e21 = g.sun;"]
    if view:
        o += ["    float fg_ndl = metal::dot(n_11, _e21.xyz);",
              "    float exposure_2 = _e18 ? 0.0 : (light * sat(fg_ndl));"]
    else:
        o += ["    float _e24 = sat(metal::dot(n_11, _e21.xyz));",
              "    float exposure_2 = _e18 ? 0.0 : (light * _e24);"]
    o += ["    metal::float3 environment = %s(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);"
          % ("window_sky_fg" if sky else "window_sky"),
          "    if (((g.optics.x > 0.5) && (ray_9.y > 0.025)) && !(afterglow(g))) {",
          "        float _e53 = mass(wind_coord(p_41 + (ray_9 * metal::max(1.0, (2450.0 - p_41.y) / ray_9.y)), g), noise_tex, repeat_samp);",
          "        float _e62 = %s;" % t62,
          "        float _e73 = %s;" % t73,
          "        environment = metal::mix(environment, metal::float3(0.69, 0.74, 0.79) * (0.44 + (0.56 * _e62)), 0.64 * metal::smoothstep(0.43, 0.68, _e53 + (0.035 * _e73)));",
          "    }",
          "    float blend_1 = metal::smoothstep(-0.04, 0.06, ray_9.y);",
          "    float _e88 = g.optics.x;",
          "    float _e100 = g.origin.w;",
          "    if ((_e88 >= 0.0) && ((_e88 < 0.5) || (_e100 > 0.5))) {",
          "        float ridge = -2.0;"]
    if ridge:
        o += ["        metal::float2 fg_dir = metal::normalize(ray_9.xz + metal::float2(0.00001));",
              "        float fg_edge = static_cast<float>(metal::uint2(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);"]
        for d in ("420.0", "2250.0", "6380.0"):
            o.append("        ridge = metal::max(ridge, (metal::max(bed_fg(p_41.xz + (fg_dir * %s), height_tex, fg_edge), 0.0) - p_41.y) / %s);" % (d, d))
    else:
        o += ["        for (int i_11 = 0; i_11 < 3; i_11++) {",
              "            float d_10 = metal::float3(420.0, 2250.0, 6380.0)[i_11];",
              "            ridge = metal::max(ridge, (metal::max(bed(p_41.xz + (metal::normalize(ray_9.xz + metal::float2(0.00001)) * d_10), height_tex), 0.0) - p_41.y) / d_10);",
              "        }"]
    o += ["        float slope_3 = ray_9.y / metal::max(metal::length(ray_9.xz), 0.001);",
          "        environment = metal::mix(metal::float3(0.073, 0.112, 0.12), environment, metal::smoothstep(ridge - 0.017, ridge + 0.017, slope_3));",
          "    } else {",
          "        if (ray_9.y < 0.0) {",
          "            environment = metal::mix(metal::float3(0.042, 0.097, 0.105), environment, blend_1);",
          "        }",
          "    }"]
    if view:
        o += ["    metal::float3 _e166 = environment;",
              "    float dist_15 = metal::length(fg_view);",
              "    if (!(((g.optics.x < 0.5) || (g.origin.w > 0.5)) || (dist_15 >= 3200.0))) {",
              "        metal::float3 o_3 = p_41 + (((metal::dot(n_11, ray_9) > 0.0) ? n_11 : -(n_11)) * 0.11);",
              "        Bounce _e41 = scene_ray(o_3, ray_9, fp_5, dist_15, false, g, %s);" % RES,
              "        _e166 = metal::mix(environment, _e41.rgb, _e41.weight * (1.0 - metal::smoothstep(2350.0, 3200.0, dist_15)));",
              "    }"]
    else:
        o += ["    metal::float3 _e166 = city_reflection(p_41, n_11, ray_9, fp_5, environment, g, %s);" % RES]
    o += ["    float _e169 = sat(metal::abs(metal::dot(eyeRay, n_11)));",
          "    float fresnel = 0.055 + (0.945 * metal::pow(1.0 - _e169, 5.0));",
          "    metal::float4 _e180 = g.sun;",
          "    float _e183 = sat(metal::dot(ray_9, _e180.xyz));",
          "    float gloss_1 = _e18 ? 0.0 : metal::pow(_e183, 1650.0 / (1.0 + (metal::min(fp_5, 3.0) * 2.0)));",
          "    float _e198 = %s;" % t198,
          "    metal::float3 back = (tint_3 * (0.28 + (0.23 * _e198))) + metal::float3(0.009, 0.016, 0.021);",
          "    float clear_3 = 1.0 - metal::smoothstep(0.049, 0.084, tint_3.x);",
          "    float _e226 = g.optics.x;",
          "    float faceWeight = (_e226 > 0.5) ? (0.25 + (0.39 * clear_3)) : (0.15 + (0.18 * clear_3));",
          "    float _e235 = twilight(g);",
          "    metal::float3 _e250 = sunColor(g);",
          "    float fg_horizon = %s;" % ("fg_ndl" if view else "metal::dot(n_11, _e21.xyz)"),
          "    metal::float3 glass_2 = metal::mix(back * (0.5 + (0.71 * exposure_2)), _e166 * (1.0 - (_e235 * (0.43 - (0.52 * metal::smoothstep(0.0, 0.46, exposure_2))))), metal::mix(faceWeight, 0.965, fresnel)) + (((((_e250 * gloss_1) * light) * metal::smoothstep(0.0, 0.07, fg_horizon)) * (0.69 + (1.6 * fresnel))) * blend_1);",
          "    if (framed) {",
          "        float _e276 = %s;" % t276,
          "        float _e279 = sq(1.0 - _e276);",
          "        float occupied = metal::smoothstep(0.103, 0.131, tint_3.x) * _e279;",
          "        return glass_2 + ((metal::float3(0.63, 0.34, 0.14) * occupied) * (1.0 - fresnel));",
          "    }",
          "    metal::float2 cells = metal::float2((metal::abs(n_11.x) > metal::abs(n_11.z)) ? p_41.z : p_41.x, p_41.y) / metal::float2(2.55, 3.35);",
          "    metal::float2 joint = metal::abs(metal::fract(cells) - metal::float2(0.5));",
          "    float _e313 = curb_line(joint.x, 0.009, fp_5 / 2.55);",
          "    float _e318 = curb_line(joint.y, 0.009, fp_5 / 3.35);",
          "    float mullion = metal::max(_e313, _e318);",
          "    return metal::mix(glass_2, metal::float3(0.024, 0.036, 0.051), (0.67 * mullion) * (1.0 - metal::smoothstep(0.15, 0.56, fp_5)));",
          "}"]
    return src[:s] + head + ") {\n" + "\n".join(o) + "\n" + src[e:]


def _pane_sky(src):
    for ret, fn, call in (("metal::float3", "district_paving", "window_sky(p_42, dir_2, exposure_3, g, noise_tex, repeat_samp, twilight_map)"),
                          ("metal::float4", "landscape", "window_sky(p_77, paneRay, ")):
        s, e = _func(src, ret, fn)
        text = src[s:e]
        if text.count("window_sky(") != 1 or text.count(call) != 1:
            raise ValueError("MA217: %s window_sky call changed" % fn)
        src = src[:s] + text.replace("window_sky(", "window_sky_fg(", 1) + src[e:]
    return src


def apply(src: str, keys=None) -> str:
    """Return the handwritten-module variant of one pristine B translation."""
    if keys is None:
        keys = KEYS
    elif isinstance(keys, str):
        keys = (keys,)
    keys = tuple(keys)
    if not keys or any(k not in KEYS for k in keys) or len(set(keys)) != len(keys):
        raise ValueError("MA217: keys must be a non-empty subset of " + repr(KEYS))
    if MARK in src or "_fg(" in src or "fg_" in src:
        raise ValueError("MA217: already applied (stacking refused)")
    digest = hashlib.sha256(src.encode("utf-8")).hexdigest()
    if digest not in PRISTINE:
        raise ValueError("MA217: input is not a pristine B translation: " + digest)
    if "metal::raytracing::primitive_acceleration_structure nativeScene" not in src:
        raise ValueError("MA217: hardware RT MSL expected")
    before = [src.count(t) for t in CLEAR_TOKENS]
    out = src
    if "sky" in keys or "pane_sky" in keys:
        out = _sky_helpers(out)
    if "ridge" in keys:
        out = _bed_helper(out)
    if any(k in keys for k in ("view", "sky", "ridge")):
        out = _facade(out, keys)
    if "pane_sky" in keys:
        out = _pane_sky(out)
    after = [out.count(t) for t in CLEAR_TOKENS]
    if before != after:
        raise ValueError("MA217: clear-read counts changed %r -> %r" % (before, after))
    return out
