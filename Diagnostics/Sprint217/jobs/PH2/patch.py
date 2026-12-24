"""Sprint 217 PH2. Main-pass cost probes only. One key per pristine MSL string."""
import re
from textwrap import indent

KEYS = ("pane", "glass", "indirect", "fog")


def _one(text, pattern):
    matches = list(re.finditer(pattern, text, re.MULTILINE))
    if len(matches) != 1:
        raise ValueError("Expected one anchor, found %s for %s" % (len(matches), pattern))
    return matches[0]


def _helper(src, name, edit):
    m = _one(src, rf"^metal::float[34] {name}\(\n(?P<args>(?:    .*\n)+)\) {{\n(?P<body>(?: [^\n]*\n)+)^}}$")
    if "constant Globals& g" not in m["args"]:
        raise ValueError("Missing Globals for " + name)
    return src[:m.start("body")] + edit(m["body"], m["args"]) + src[m.end("body"):]


def _branch(old, main):
    # The mirror pass can issue the SAME pipeline as the main pass for dry meshes.
    # Treat every value except exact main-camera zero as the original path.
    pad = old[:len(old) - len(old.lstrip(" "))]
    return (pad + "/*PH2*/if (g.origin.w == 0.0f) {\n" + indent(main, "    ") +
            pad + "} else { /*PH2_ORIGINAL*/\n" + old + pad + "} /*PH2_END*/\n")


def _swap(body, old, main):
    if not old or body.count(old) != 1:
        raise ValueError("Ambiguous PH2 region")
    return body.replace(old, _branch(old, main))


def _zero_rgb(body, expr):
    if body.count(expr) != 1:
        raise ValueError("Ambiguous reflection sample")
    return body.replace(expr, "/*PH2_RGB*/(g.origin.w == 0.0f ? metal::float3(0.0f) : " +
                        expr + ")/*PH2_RGB_END*/")


def _fog(body, args):
    colour = _one(args, r"^    metal::float3 (c(?:_\d+)?),$")[1]
    return _branch(body, f"    return {colour};\n")


def _indirect(body, args):
    # Only the fragment side. Leave the terrain vertex integration in land_vs.
    part = _one(body, r"^    if \(part(?:_\d+)? == 0\.0\) \{\n[\s\S]*?^    }\n")[0]
    if not all(x in part for x in (" + transfer", "bed(", "pigment", "1550.0", "g.origin.w")):
        raise ValueError("Ground transfer / bounce layout changed")
    return _swap(body, part, "")


def _district(body, args):
    # k=1..5 facades. Keep masonry, wall lighting and height fade.
    region = _one(body, r"^        metal::float2 tangent\w* = .*\n[\s\S]*?^        return \(frontage.*\n")[0]
    masonry = _one(region, r"^        metal::float3 masonry.*\n.*\n.*metal::mix\(.*masonry.*\n")[0]
    wall = _one(region, r"^        metal::float4 \w+ = g.origin;\n.*g.eye;\n.*metal::length.*\n.*\n"
                        r"        metal::float3 (\w+) = land_radiance\(.*\n")
    fade = _one(region, r"return \(frontage \* (\(0\.88 .*?)\) \+ ")[1]
    return _swap(body, region, masonry + wall[0] + f"        return {wall[1]} * {fade};\n")


def _kovik(body, args):
    # Preserve material 60 roof, 59 reflective sheet and 54..58 plaster grain.
    region = body[_one(body, r"^    if \(k\w* == 59\.0\) \{$").start():]
    reflect = _one(region, r"= (facade_glass\(.*\));$")[1]
    grain = _one(region, r"^    float \w+ = noise\(metal::float2\(u\w*, .*\) \* 0\.28, .*\);\n")[0]
    plaster = _one(region, r"= (\(albedo\w* \* \(0\.92 .*?\)) \* \(1\.0 - \(\(0\.24 \* lintel")[1]
    rest = _one(region, r"= land_radiance\(metal::mix\(.*casing\)(, .*\));$")[1]
    main = (region.splitlines(True)[0] + f"        return {reflect};\n    }}\n" +
            grain + f"    return land_radiance({plaster}{rest};\n")
    return _swap(body, region, main)


def _mullions(body, args):
    glass = _one(body, r"^    metal::float3 (\w+) = metal::mix\(back .*")[1]
    region = body[_one(body, r"^    metal::float2 cells\w* = .*").start():]
    return _swap(body, region, f"    return {glass};\n")


def _panes(body, args):
    # Ordinary walls: retain stripe, height adjustment and colour tint.
    k = _one(body, r"^ +float k\w* = \w+\.paint\.w;\n")
    mix = _one(body, r"^ +\w+ = \(metal::mix\((\w+), paneColor, \w+\) .*\n")
    stripe = _one(body, r"^ +float stripe\w* = 1\.0 - metal::smoothstep\(0\.19, 0\.22, .*\n")
    region = body[k.end():mix.end()]
    if "paneRay" not in region or "city_reflection(" not in region:
        raise ValueError("Ordinary wall branch changed")
    main = re.sub(r"metal::mix\((\w+), paneColor, \w+\)", r"\1", body[stripe.start():mix.end()])
    body = _swap(body, region, main)
    # Terminal part 8: keep the reflected sheet, omit trim, blinds and rooms.
    start = _one(body, r"^ +metal::float2 plane = .*\n")
    last = _one(body, r"^( +)(\w+) = metal::mix\(.*?, trim\);\n")
    region = body[start.start():last.end()]
    sheet = _one(region, r"^ +metal::float3 \w+ = n\w*;\n.*\n.*\n +metal::float3 (\w+) = facade_glass\(.*\n")
    return _swap(body, region, sheet[0] + f"{last[1]}{last[2]} = {sheet[1]};\n")


def _glass(body, args):
    # Exclude environment, scene trace and gloss. Keep exposure, base tint,
    # occupied-room term (including Fresnel) and procedural mullions.
    region = body[_one(body, r"^    metal::float3 \w+ = window_sky\(.*").start():]
    fresnel = _one(region, r"^    float \w+ = sat\(metal::abs\(metal::dot\(eyeRay.*\n    float fresnel .*\n")[0]
    back = _one(region, r"^    float \w+ = .*\n    metal::float3 back = .*\n")[0]
    base = _one(region, r"^    metal::float3 (\w+) = metal::mix\((back \* [^,]+),")
    tail = region[_one(region, r"^    if \(framed\) \{$").start():]
    return _swap(body, region, fresnel + back + f"    metal::float3 {base[1]} = {base[2]};\n" + tail)


def _district_sky(body, args):
    return _zero_rgb(body, _one(body, r"= (window_sky\(.*\));$")[1])


def _other_glass(body, args):
    # Ordinary window has a zero-initialised reflectedSky accumulator.
    _one(body, r"^    metal::float3 reflectedSky = metal::float3\(0\.0\);$")
    ordinary = _one(body, r"^( +)if \(window\w* > 0\.0\) \{\n[\s\S]*?^\1}\n")[0]
    if not all(token in ordinary for token in ("window_sky(", "city_reflection(", "reflectedSky = ")):
        raise ValueError("Ordinary glass branch changed")
    body = _swap(body, ordinary, "")
    # Material 49 has an independent soft sky term outside facade_glass.
    sky = _one(body, r"= (sky_from\(.*\));\n +metal::float3 soft = \(\w+ \* 0\.092\)")[1]
    return _zero_rgb(body, sky)


_EDITS = {
    "pane": {"district_paving": _district, "kovik_surface": _kovik,
             "facade_glass": _mullions, "landscape": _panes},
    "glass": {"facade_glass": _glass, "district_paving": _district_sky,
              "landscape": _other_glass},
    "indirect": {"ground_radiance": _indirect},
    "fog": {"fog": _fog},
}


def apply(src: str, key: str) -> str:
    """Return one non-shipping probe. Fails closed on drift or stacked probes."""
    if key not in KEYS or "/*PH2" in src:
        raise ValueError("Use a pristine shader with one key from " + repr(KEYS))
    if "metal::raytracing::primitive_acceleration_structure nativeScene" not in src:
        raise ValueError("Expected hardware RT scene MSL")
    for name, edit in _EDITS[key].items():
        src = _helper(src, name, edit)
    return src
