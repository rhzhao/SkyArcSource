"""PH1 diagnostic RGB substitution, valid only for the frozen Sprint217 libraries.
Call apply(source_text, one_key) on a fresh copy of A or B. No I/O, no compiler.
"""
import hashlib
import re
from textwrap import indent

KEYS = ("building", "vegetation", "aircraft", "terrain", "water")

# Naga temporary IDs are local to the frozen translation. Reject drift, reapplication
# and compound variants rather than moving an alpha test to a different shader.
_SHA256 = {
    "367b5f913f8654938b5677161b3617a81c3b6f221dd2f57b26b38702b9e9f698": "apple.metal",  # A
    "ed4ff94992441004721b5b80ce08256fc3e2dbfd322ba5035c64becb4c5e6777": "clear_dusk.metal",  # A
    "0d1b4bd286bfcf318a37f4cc5a9fa4479f897f887e6508e3709f6f6b21da1e76": "daylight.metal",  # A
    "59409cc46dd3db1ba3a0ac27b9ce96ac2ed3bc902ce6f4e5b469d8844b4730f6": "hardware.metal",  # A
    "6141bcf6aa485e406f43ca5984aedfa5bd216ff71a17277b79bc809ba657b797": "night.metal",  # A
    "b3ff7230d52a82eb586eb0172770faa726a029e3d8ac460d8a3b48d82761783d": "nocturnal.metal",  # A
    "799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9": "post.metal",  # A
    "2aaa5e54a8e004628d6269d2a0f41709c309a7b935335838a539bfd063013494": "apple.metal",  # B
    "6dcaa77721ff839609842e60b3ad0039d881b34b07dd3eb41ec740c8c50d4c34": "clear_dusk.metal",  # B
    "e312480f2438e47838093572b08475987f0b3e21530d366dbc619f364737894a": "daylight.metal",  # B
    "909b0d731ccdcc2eb97f24c457deef017dc63df2db8660d8afba75bb1ca1361a": "hardware.metal",  # B
    "f537edea2d1c3a2d2b9d2cb1a18ffdd06d520094f8b82ec4af7e7431fd0a647a": "night.metal",  # B
    "01fbe86d9bfd5b4b7a94444bb51f62463270cc5dcce93a6c62286518aaa74931": "nocturnal.metal",  # B
}
_GRAY = "metal::float4(0.5, 0.5, 0.5, 1.0)"
_MAIN = "g.origin.w == 0.0"


def _once(body, pattern):
    found = list(re.finditer(pattern, body, re.M))
    if len(found) != 1:
        raise ValueError("Unexpected PH1 anchor: " + pattern)
    return found[0]


def _add(body, at, block, key):
    tagged = "// PH1 " + key + "\n" + block + "\n// PH1 end\n"
    return body[:at] + indent(tagged, "    ") + body[at:]


def _shared(body, key):
    # Keep district_normal and fwidth before any material-dependent diversion.
    s = _once(body, r"^    Surface (s_\d+),$")[1]
    at = _once(body, r"^    float footprint_1 = metal::max\(0.01, metal::length\(_e54\)\);\n").end()
    cond = {
        "building": """p == 1.0 || p == 8.0 || p == 9.0 ||
            (p == 3.5 && ((k >= 1.0 && k <= 5.0) || (k >= 32.0 && k <= 35.0) ||
                          (k >= 37.0 && k <= 45.0) || k == 49.0 ||
                          (k >= 54.0 && k <= 61.0) || k == 63.0 || k == 64.0))""",
        "terrain": "p < 0.5 || p == 86.0 || (p == 3.5 && k == 50.0)",
        "water": "p == 7.0 || (p == 3.5 && (k == 31.0 || k == 51.0 || k == 52.0))",
    }[key]
    block = f"""if ({_MAIN}) {{
    const float p = {s}.part;
    const float k = metal::rint({s}.paint.w);
    if ({cond}) {{
        return {_GRAY};
    }}
}}"""
    return _add(body, at, block, key)


def _air(body, key):
    # The two original quadcopter returns precede the navigation and cockpit
    # cutouts. Keep their exemption. Copy both predicates from the input verbatim.
    at = _once(body, r"^    const Surface s_2 = .*;\n").end()
    xz = _once(body, r"^    float x_8 = .*;\n    float z_3 = .*;\n")[0]
    glass = _once(body, r"^    bool glass_5 = s_2.part == 2\.0;\n")[0]
    clip = body[body.index("    bool _e1673 = at_night("):body.index("    metal::float3 _e1714 = color;")]
    block = f"""if ({_MAIN}) {{
    if (s_2.part >= 20.0) {{
        return air_fsOutput {{ {_GRAY} }};
    }}
{xz}{glass}{clip}    return air_fsOutput {{ {_GRAY} }};
}}"""
    return _add(body, at, block, key)


def _canopy(body, key):
    # At night highlight (including reflection) affects alpha, so keep the
    # full original computation through highlight. Day needs just the sheen.
    night = _once(body, r"^        return canopy_fsOutput .*;$")[0]
    at = body.index("        metal::float4 _e73 = tonemap(")
    night = night.strip().replace("_e73.xyz", "metal::float3(0.5)")
    body = _add(body, at, f"    if ({_MAIN}) {{ {night} }}", key)
    at = body.index("    metal::float3 land = ")
    terms = body[body.index("    metal::float4 _e95 = g.sun;"):body.index("    float haze_6 = ")]
    for name in ("edge_14", "sheen_2", "_e218"):
        terms += _once(body, rf"^    float {name} = .*;\n")[0]
    block = f"""if ({_MAIN}) {{
{terms}    return canopy_fsOutput {{ metal::float4(metal::float3(0.5), _e218) }};
}}"""
    return _add(body, at, block, key)


def apply(src: str, key: str) -> str:
    """Return an insertion-only diagnostic copy. post.metal passes through."""
    if key not in KEYS:
        raise ValueError("Expected one PH1 material: " + ", ".join(KEYS))
    library = _SHA256.get(hashlib.sha256(src.encode("utf-8")).hexdigest())
    if library is None:
        raise ValueError("PH1 requires unmodified Sprint217 baseline or M03stable MSL")
    if library == "post.metal":
        return src

    def patch(name, transform=None):
        nonlocal src
        signature = "metal::float4 landscape(" if name == "landscape" else f"fragment {name}Output {name}("
        start = src.index(signature)
        end = src.index("\n}", start) + 2
        body = src[start:end]
        if transform:
            changed = transform(body, key)
        elif name == "rotor_fs":
            at = _once(body, r"^    float alpha_5 = .*;\n").end()
            block = f"if ({_MAIN}) {{ return rotor_fsOutput {{ metal::float4(metal::float3(0.5), alpha_5) }}; }}"
            changed = _add(body, at, block, key)
        else:
            at = body.index("    metal::float4 _e69 = leaf;") if name == "tree_fs" else body.index(") {\n") + 4
            block = f"if ({_MAIN}) {{ return {name}Output {{ {_GRAY} }}; }}"
            changed = _add(body, at, block, key)
        src = src[:start] + changed + src[end:]

    if key in ("building", "terrain", "water"):
        patch("landscape", _shared)
        if key == "terrain":
            patch("ridge_fs")
        elif key == "water":
            patch("sea_fs")
    elif key == "vegetation":
        patch("tree_fs")
    else:
        patch("air_fs", _air)
        patch("skin_fs")
        patch("canopy_fs", _canopy)
        patch("rotor_fs")
    return src
