#!/usr/bin/env python3
"""MA · hand-written MSL · module P · Materials 211 (language group).

Input  : one whole A1 MSL library text (hardware / clear_dusk / daylight /
         night / nocturnal; apple.metal also matches).
Output : the same text with exactly two regions replaced:
  P1  kovik_pane(k)  whole function -> branchless select chain on one packed
      float4 (pitch.xy, halfPane.zw). Bit-exact (pure selects of the same
      constants; NaN / non-listed k fall through to the default as before).
  P2  kovik_rooms tail, from `float level` to the return. Same algorithm, FP32:
      smoothstep edges folded into fma+saturate, the shade mix delta
      (B-A)*{0.94,0.26} pre-multiplied into two constant vectors, and the
      scalar factors (level, 1-blur, mask, mix(1.04,0.21,blur)) folded before
      the single vec3 combine. Not bit-exact; error ~1e-6 abs (see selftest).
Untouched: signatures, the two noise() samples and everything before them
(uv, pane derivative/aa, cover, mean, blur), kovik_surface, bindings, ray
intersection, call sites, time-of-day specialisation. FP32 only (no half).

apply(src) -> str ; raises on missing/duplicate anchors or re-injection.
CLI: python3 -B patch.py IN.metal OUT.metal
"""
import re
import sys

MARK = "// MA-P"

_ID = r"[A-Za-z_]\w*"


def _template(text, names):
    """Escape text, turn {name} into a named group (first) / backref (rest)."""
    out, seen, pos = [], set(), 0
    for m in re.finditer(r"\{(\w+)\}", text):
        out.append(re.escape(text[pos:m.start()]))
        n = m.group(1)
        assert n in names
        out.append(f"(?P={n})" if n in seen else f"(?P<{n}>{_ID})")
        seen.add(n)
        pos = m.end()
    out.append(re.escape(text[pos:]))
    return re.compile("".join(out))


PANE_OLD = """metal::float4 kovik_pane(
    float {k}
) {
    metal::float2 pitch = metal::float2(2.39, 3.36);
    metal::float2 halfPane = metal::float2(0.285, 0.295);
    if ({k} == 54.0) {
        pitch = metal::float2(2.08, 3.32);
        halfPane = metal::float2(0.282, 0.325);
    }
    if ({k} == 55.0) {
        pitch = metal::float2(2.66, 3.32);
        halfPane = metal::float2(0.226, 0.283);
    }
    if ({k} == 57.0) {
        pitch.x = 3.64;
        halfPane = metal::float2(0.385, 0.31);
    }
    if ({k} == 58.0) {
        pitch = metal::float2(3.24, 4.48);
        halfPane = metal::float2(0.377, 0.35);
    }
    if ({k} == 59.0) {
        pitch = metal::float2(1.62, 4.06);
        halfPane = metal::float2(0.455, 0.363);
    }
    metal::float2 {e48} = pitch;
    metal::float2 {e49} = halfPane;
    return metal::float4({e48}, {e49});
}
"""

PANE_NEW = """metal::float4 kovik_pane(
    float {k}
) {
    // MA-P1 kovik_pane: branchless, packed float4(pitch.xy, halfPane.zw), bit-exact.
    metal::float4 ma_r = metal::float4(2.39, 3.36, 0.285, 0.295);
    ma_r = ({k} == 54.0) ? metal::float4(2.08, 3.32, 0.282, 0.325) : ma_r;
    ma_r = ({k} == 55.0) ? metal::float4(2.66, 3.32, 0.226, 0.283) : ma_r;
    ma_r = ({k} == 57.0) ? metal::float4(3.64, 3.36, 0.385, 0.31) : ma_r;
    ma_r = ({k} == 58.0) ? metal::float4(3.24, 4.48, 0.377, 0.35) : ma_r;
    ma_r = ({k} == 59.0) ? metal::float4(1.62, 4.06, 0.455, 0.363) : ma_r;
    return ma_r;
}
"""

TAIL_OLD = """    float level = metal::smoothstep(0.46, 0.69, (0.71 * {a}) + (0.29 * {b}));
    metal::float3 {shade} = metal::mix(metal::float3(1.0, 0.512, 0.213), metal::float3(0.52, 0.72, 1.0), metal::smoothstep(0.48, 0.86, {b}) * (({k} >= 57.0) ? 0.94 : 0.26));
    float {mask} = metal::mix({cover}.x * {cover}.y, {mean}, {blur});
    return (metal::mix({shade} * level, metal::float3(0.34, 0.227, 0.163), {blur}) * {mask}) * metal::mix(1.04, 0.21, {blur});
}
"""

# level  = smoothstep(.46,.69,.71a+.29b)      t = sat(a*.71/.23 + b*.29/.23 - 2)
# s      = smoothstep(.48,.86,b)              t = sat(b/.38 - .48/.38)
# shade  = A + (B-A)*w*s, w = k>=57 ? .94 : .26  -> D = (B-A)*w constant
# out    = mix(shade*level, C, blur)*mask*(1.04-.83 blur)
#        = A*(level*(1-blur)*W) + D*(s*level*(1-blur)*W) + C*(blur*W), W = mask*(1.04-.83 blur)
TAIL_NEW = """    // MA-P2 kovik_rooms tail: FP32, same algorithm, folded constants and scalar factors.
    float ma_lt = metal::saturate(metal::fma({a}, 3.0869565f, metal::fma({b}, 1.2608696f, -2.0f)));
    float level = (ma_lt * ma_lt) * metal::fma(-2.0f, ma_lt, 3.0f);
    float ma_st = metal::saturate(metal::fma({b}, 2.6315789f, -1.2631579f));
    float ma_s = (ma_st * ma_st) * metal::fma(-2.0f, ma_st, 3.0f);
    metal::float3 ma_d = ({k} >= 57.0f) ? metal::float3(-0.4512f, 0.19552f, 0.73978f) : metal::float3(-0.1248f, 0.05408f, 0.20462f);
    float {mask} = metal::mix({cover}.x * {cover}.y, {mean}, {blur});
    float ma_w = {mask} * metal::fma({blur}, -0.83f, 1.04f);
    float ma_a = (level * (1.0f - {blur})) * ma_w;
    return metal::fma(ma_d, metal::float3(ma_s * ma_a), metal::fma(metal::float3(1.0f, 0.512f, 0.213f), metal::float3(ma_a), metal::float3(0.34f, 0.227f, 0.163f) * ({blur} * ma_w)));
}
"""

ROOMS_HEAD = re.compile(r"^metal::float3 kovik_rooms\(\n    float (" + _ID + r"),\n", re.M)
NOISE = re.compile(r"^    float (" + _ID + r") = noise\(", re.M)


def _fill(text, vals):
    return re.sub(r"\{(\w+)\}", lambda m: vals[m.group(1)], text)


def _one(rx, text, what):
    ms = list(rx.finditer(text))
    if len(ms) != 1:
        raise ValueError(f"MA-P: anchor {what} found {len(ms)}x (expected 1)")
    return ms[0]


def apply(src: str) -> str:
    if MARK in src:
        raise ValueError("MA-P: already applied (marker present)")
    # P1
    m = _one(_template(PANE_OLD, {"k", "e48", "e49"}), src, "kovik_pane")
    src = src[:m.start()] + _fill(PANE_NEW, {"k": m.group("k")}) + src[m.end():]
    # P2 — must sit inside kovik_rooms, use its k, and the last two noise() results
    head = _one(ROOMS_HEAD, src, "kovik_rooms head")
    end = src.index("\n}\n", head.end()) + 3
    body = src[head.end():end]
    names = {"a", "b", "shade", "k", "mask", "cover", "mean", "blur"}
    t = _one(_template(TAIL_OLD, names), body, "kovik_rooms tail")
    if t.end() != len(body):
        raise ValueError("MA-P: tail is not the end of kovik_rooms")
    if t.group("k") != head.group(1):
        raise ValueError("MA-P: tail k differs from kovik_rooms parameter")
    noises = [n.group(1) for n in NOISE.finditer(body[:t.start()])]
    if noises[-2:] != [t.group("a"), t.group("b")]:
        raise ValueError(f"MA-P: level inputs are not the last two noise() {noises[-2:]}")
    new = _fill(TAIL_NEW, {n: t.group(n) for n in names})
    s = head.end() + t.start()
    return src[:s] + new + src[head.end() + t.end():]


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python3 -B patch.py IN.metal OUT.metal")
    with open(sys.argv[1]) as f:
        out = apply(f.read())
    with open(sys.argv[2], "w") as f:
        f.write(out)
