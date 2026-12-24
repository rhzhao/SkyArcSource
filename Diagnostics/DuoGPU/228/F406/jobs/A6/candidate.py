"""Duo228 A6. Arc07 forward panel relief, opt-in from the frozen R2 F only."""
from hashlib import sha256


def transform(src: str, lib: str) -> str:
    pins = {
        "daylight": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
        "clear_dusk": "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
    }
    if lib not in pins:
        return src
    if not isinstance(src, str) or sha256(src.encode("utf-8")).hexdigest() != pins[lib]:
        raise ValueError(f"A6 requires the pinned R2 F input for {lib}")

    for fn, panel, uv, aa, detail, color, bevel, seam, rivets in (
        ("air_fs", "panel", "uv_30", "aa_7", "detail_3", "c_1", "bevel_1", "seam_4", "rivets"),
        ("skin_fs", "panel_1", "uv_39", "aa_8", "detail_4", "c_7", "bevel_2", "seam_5", "rivets_1"),
    ):
        head = f"fragment {fn}Output {fn}(\n"
        if src.count(head) != 1:
            raise ValueError(f"A6 missing or duplicate {fn}")
        start = src.index(head)
        end = src.index("\n}\n", start)
        body = src[start:end]
        first = f"    float _e398 = band({uv}.x, 0.0027, {aa}.x);\n"
        grain = f"    float _e435 = noise(metal::floor({uv}) * 0.41, noise_tex, repeat_samp);\n"
        mask = f"(((0.156 * {bevel}) - (0.474 * {seam})) - (0.504 * {rivets}))"
        use = f"        {color} = _e615 * ((1.0 + (0.105 * (_e435 - 0.5))) + ({mask} * {detail}));\n"
        anchors = (first, grain, f"    if ({panel}) {{\n", use)
        if any(body.count(a) != 1 for a in anchors) or body.count(mask) != 1:
            raise ValueError(f"A6 ambiguous anchors in {fn}")
        i, j, k, m = (body.index(a) for a in anchors)
        bands = body[i:j]
        if not (i < j < k < m and bands.count("band(") == 6 and bands.count("\n") == 10
                and bands.endswith(f"    float {rivets} = _e425 * _e430;\n")):
            raise ValueError(f"A6 unexpected relief block in {fn}")

        # Only smoothstep/fract arithmetic moves under this guard. Keep fwidth,
        # both noise reads and the final multiply-add at their original sites.
        gated = (
            "    const bool a6Exterior = (_e235 == -3.51f) && (g.flap.w == 0.0)\n"
            "        && (g.seat.w == 0.0) && (g.origin.w == 0.0);\n"
            "    float a6Relief = 0.0;\n"
            f"    if (!a6Exterior || ({panel} && ({detail} != 0.0))) {{\n"
            + "".join("    " + line for line in bands.splitlines(keepends=True))
            + f"        a6Relief = {mask};\n"
            "    }\n"
        )
        changed = body[:i] + gated + body[j:].replace(mask, "a6Relief", 1)
        src = src[:start] + changed + src[end:]
    return src
