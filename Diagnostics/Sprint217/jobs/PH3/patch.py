"""Sprint 217 PH3. Single-switch, deliberately non-equivalent MSL diagnostics.

Pass an unmodified A or B hardware-family library to apply(src, key). No I/O.
The mirror reuses some ordinary fragment functions. Every insertion therefore
keeps the original expression or control flow for g.origin.w != 0.
"""
import re

KEYS = (
    "sun_rt", "terrain_light", "tree_shadow", "all_shadow", "city_shadow",
    "city_rt", "city_retry", "detail_rt", "relief_rt", "ridge_shadow",
    "air_shadow", "cloud_shadow", "terrain_unlit", "ground_fill",
)
_MAIN = "g.origin.w == 0.0f"
_TAG = "// PH3 DIAGNOSTIC ONLY "
# Each first-hit consumer tests only .y for a miss; a normalized sun gives
# .y - 2 <= -1. Keeping this a uniform expression instead of a literal lets
# the compiler see both outcomes of the prefilter, even in clear_dusk.
_MISS = "metal::float2(0.0f, g.sun.y - 2.0f)"


def _one(s, regex, replacement, expected=1):
    out, n = re.subn(regex, replacement, s, flags=re.M)
    if n != expected:
        raise ValueError(f"PH3 expected {expected} matches, found {n} for {regex!r}")
    return out


def _body(src, name):
    # Naga emits each closing function brace alone in column zero. Restrict
    # editing to the named body. A changed signature or layout fails closed.
    start = f" {name}(\n"
    if src.count(start) != 1:
        raise ValueError(f"PH3 missing or ambiguous function {name}")
    signature = src.index(start)
    body = src.index("\n) {\n", signature) + len("\n) {\n")
    if "constant Globals& g" not in src[signature:body] or "\n}" in src[signature:body]:
        raise ValueError(f"PH3 unexpected signature {name}")
    return body, src.index("\n}", body)


def _choose(expr, condition=_MAIN):
    # Use only at the RHS of an assignment or inside existing parentheses.
    return f"({condition}) ? {expr} : "


def _rays(body, fn, key):
    if fn == "city_query":
        shadow, mark, reflected = body.partition("    metal::float2 _e39 = reflectedHit(")
        if not mark or "    if (shadow) {" not in shadow or "if (_e16.y < 0.0)" not in shadow:
            raise ValueError("PH3 changed city shadow/reflection split")
        if key != "city_retry":
            shadow = _one(shadow, r"(?<=_e16 = )(?=nativeAny\()", _choose(_MISS))
        # The second traversal is normally unreachable after a miss. Guard it
        # explicitly too. For retry-only tests keep the first actual hit.
        alt = "_e16" if key == "city_retry" else "metal::float2(limit_2, -1.0f)"
        shadow = _one(shadow, r"(?<=_e31 = )(?=nativeHit\()", _choose(alt))
        return shadow + mark + reflected
    call = "nativeAny" if fn == "detail_sun" else "reliefAny"
    return _one(body, rf"(?<== )(?={call}\()", _choose(_MISS))


def _terrain(body, fn, unlit):
    if fn == "ground_radiance":
        if "if (part_1 == 0.0)" not in body or "sat(n_3.y)" not in body:
            raise ValueError("PH3 changed terrain receiver")
        # Keep normal detail, shadow visibility, landing contact and the
        # vertex bounce live in terrain_light. terrain_unlit brackets the
        # broader dependency chain including potentially dead upstream work.
        result = "albedo" if unlit else (
            "albedo * ((transfer + metal::float3(0.25f)) * contact + "
            "metal::float3(0.75f * sat(metal::dot(n_3, g.sun.xyz)) * sunlit * jet))"
        )
        return f"    if ({_MAIN} && part_1 == 0.0f) return {result};\n" + body
    result = "rock" if unlit else (
        "(rock * (1.0f - (s_21.paint.w * 0.2f))) * (0.25f + 0.75f * direct_1 * cloud)"
    )
    return _one(body, r"(?<=metal::float3 lit_8 = )(?=\(_e\d+ \* \(1\.0 - \(s_21\.paint\.w \* 0\.2\)\))",
                _choose(result))


def _cloud(body, fn, all_shadows):
    active = _MAIN + " && !no_direct_sun(g)"
    if fn in ("air_fs", "skin_fs", "tree_fs", "landscape"):
        body = _one(body, r"(?<== )(?=sun_visibility\()", _choose("1.0f", active))
    if fn in ("hills", "terra_hills"):
        # A zero noise sample gives a cloud multiplier of exactly one.
        body = _one(body, r"(?<== )(?=noise\(.+0\.0005, noise_tex, repeat_samp\);$)", _choose("0.0f"))
    if fn == "sea_fs":
        # Do not change sun_visibility in sea_vs. Replace only its interpolated
        # visibility at this fragment consumer, keeping no-sun periods intact.
        body = _one(body, r"(float direct_\d+ = _e\d+ \* )(s_\d+\.occlusion\.y);",
                    lambda m: m[1] + "(" + _choose("1.0f", active) + m[2] + ");")
    if not all_shadows:
        return body
    if fn == "landscape":
        body = _one(body, r"(?<== )(?=fbm\(p_\d+\.xz \* 0\.00073, noise_tex, repeat_samp\);$)",
                    _choose("1.0f"))
        body = _one(body, r"(?<=\()(?=0\.97 \* s_\d+\.occlusion\.x\))", _choose("0.0f"))
        body = _one(body, r"(?<=\()(?=0\.97 \* s_\d+\.paint\.w\))", _choose("0.0f"), 2)
        body = _one(body, r"(?<=\()(?=0\.2 \* s_\d+\.paint\.w\))", _choose("0.0f"))
    elif fn in ("hills", "terra_hills"):
        body = _one(body, r"(?<=\()(?=0\.97 \* s_\d+\.paint\.w\))", _choose("0.0f"))
        body = _one(body, r"(?<=\()(?=s_\d+\.paint\.w \* 0\.2\))", _choose("0.0f"))
    elif fn == "tree_fs":
        body = _one(body, r"(?<=\()(?=0\.96 \* s\.paint\.w\))", _choose("0.0f"))
    elif fn in ("air_fs", "skin_fs"):
        body = _one(body, r"(?<== )(?=g\.atmosphere\.z;)", _choose("0.0f"))
    elif fn == "sea_fs":
        body = _one(body, r"(?<=\()(?=0\.97 \* s_\d+\.occlusion\.x\))", _choose("0.0f"))
    return body


def apply(src: str, key: str) -> str:
    """Return one diagnostic on raw source. Never combine or patch in place."""
    if key not in KEYS or _TAG in src or "nativeScene" not in src:
        raise ValueError(f"PH3 requires one valid key and fresh hardware MSL: {key!r}")
    hills = "terra_hills" if " terra_hills(\n" in src else "hills"
    edits = {}

    def change(fn, transform):
        start, stop = _body(src, fn)
        body = src[start:stop]
        if start in edits:
            raise ValueError(f"PH3 overlapping edit in {fn}")
        edits[start] = stop, transform(body, fn)

    for fn, scope in (("city_query", ("city_rt", "city_retry")),
                      ("detail_sun", ("detail_rt",)),
                      ("building_eclipse", ("relief_rt",))):
        if key == "sun_rt" or key in scope:
            change(fn, lambda b, name: _rays(b, name, key))

    for variant, functions in (
        ("city_shadow", ("town_sun", "district_shadow")),
        ("tree_shadow", ("canopy_visibility",)),
        ("air_shadow", ("flight_sun", "fuselage_sun")),
        ("ridge_shadow", ("building_eclipse",)),
        ("all_shadow", ("detail_sun",)),
    ):
        if key == "all_shadow" or key == variant:
            for fn in functions:
                value = "0.0f" if fn == "building_eclipse" else "1.0f"
                change(fn, lambda b, _: f"    if ({_MAIN}) return {value};\n" + b)

    if key in ("terrain_light", "terrain_unlit"):
        for fn in ("ground_radiance", hills):
            change(fn, lambda b, name: _terrain(b, name, key == "terrain_unlit"))
    if key == "ground_fill":
        # Wall/foundation bounce and AO live in the non-terrain arm.
        change("ground_radiance", lambda b, _: _one(
            b, r"(?<=\} else )(?=\{\n        float _e\d+ = g\.optics\.x;)",
            "if (!(g.origin.w == 0.0f)) "))
    if key in ("all_shadow", "cloud_shadow"):
        for fn in ("landscape", hills, "tree_fs", "air_fs", "skin_fs", "sea_fs"):
            change(fn, lambda b, name: _cloud(b, name, key == "all_shadow"))

    if not edits:
        raise ValueError(f"PH3 did not patch anything for {key!r}")
    for start, (stop, replacement) in sorted(edits.items(), reverse=True):
        src = src[:start] + replacement + src[stop:]
    return src + f"\n{_TAG}{key}\n"
