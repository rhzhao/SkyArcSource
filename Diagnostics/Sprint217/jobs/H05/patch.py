"""H05, single-library source transform. Only frozen Sprint217 M03stable."""
from hashlib import sha256

KEYS = ("low_glare", "day_lamp", "wall_ray")
DIGEST = {
    "hardware": "909b0d731ccdcc2eb97f24c457deef017dc63df2db8660d8afba75bb1ca1361a",
    "daylight": "e312480f2438e47838093572b08475987f0b3e21530d366dbc619f364737894a",
    "clear_dusk": "6dcaa77721ff839609842e60b3ad0039d881b34b07dd3eb41ec740c8c50d4c34",
    "nocturnal": "01fbe86d9bfd5b4b7a94444bb51f62463270cc5dcce93a6c62286518aaa74931",
    "night": "f537edea2d1c3a2d2b9d2cb1a18ffdd06d520094f8b82ec4af7e7431fd0a647a",
}


def apply(src: str, keys=None) -> str:
    if sha256(src.encode()).hexdigest() not in DIGEST.values():
        raise ValueError("Expected unmodified Sprint217 M03stable")
    keys = KEYS if keys is None else ((keys,) if isinstance(keys, str) else tuple(keys))
    if len(keys) != len(set(keys)) or set(keys) - set(KEYS):
        raise ValueError(keys)
    lines = src.splitlines(True)

    def pos(prefix):
        hits = [i for i, line in enumerate(lines) if line.lstrip().startswith(prefix)]
        if len(hits) != 1:
            raise ValueError(prefix)
        return hits[0]

    def deeper(block):
        return ["    " + line for line in block]

    if "low_glare" in keys:
        start = pos("float horizonFade = metal::smoothstep(17.0, 102.0, p_42.y)")
        coat = pos("metal::float3 coating = metal::mix(metal::float3(0.025, 0.082, 0.113)")
        branch = pos("if ((a_8.w - k_9) > 0.3125)")
        nested = pos("float _e622 = g.optics.x")
        if (coat-start, branch-coat, nested-branch) != (6, 3, 4):
            raise ValueError("tower shape")
        # The low-glare arm overwrites glass before any use.
        normal = lines[start:coat] + lines[coat+1:branch]
        lines[start:nested] = [lines[coat]] + lines[branch:nested] + deeper(normal)

    if "day_lamp" in keys:
        a = pos("float lamps = metal::smoothstep(0.589, 0.78,")
        b = pos("metal::float3 shade_3 = metal::mix(")
        if b-a != 3:
            raise ValueError("lamp shape")
        lines[a:b+1] = [
            lines[a+1],
            "        metal::float3 h05Lamp = metal::float3(0.0f);\n",
            "        if (_e517 != 1.0f) {\n",
            *deeper([lines[a], lines[a+2], lines[b]]),
            "            h05Lamp = shade_3 * lit_5;\n",
            "        }\n",
        ]
        targets = [i for i, line in enumerate(lines) if "(shade_3 * lit_5)" in line]
        if len(targets) != 3:
            raise ValueError("lamp uses")
        for i in targets:
            lines[i] = lines[i].replace("(shade_3 * lit_5)", "h05Lamp")

    if "wall_ray" in keys:
        a = pos("metal::float3 view_2 = metal::normalize(s_23.p - _e2731.xyz)")
        b = pos("if (window_1 > 0.0)")
        if b-a != 3 or lines[a-1].strip() != "metal::float4 _e2731 = g.eye;":
            raise ValueError("ordinary pane shape")
        lines[a-1:b+1] = [lines[b]] + deeper(lines[a-1:b])
    return "".join(lines)
