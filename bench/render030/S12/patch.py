"""S12 volumetric cloud: lossless early-out for empty samples. Sprint217 experiment only.

apply(root: pathlib.Path, key="pair") -> dict
  root = an independent copy of D/proof/M03stable/src (contains graphics/shaders).
  Edits only root/graphics/shaders/common.wgsl, inside fn cloud_density.
  Returns {relative_path: (sha256_before, sha256_after)}.

Original: bulk = mass(q) - sel - P + W, with mass = .59*n1 + .26*n2 + .125*n3
(three explicit-LOD noise3 fetches), then `if bulk < -.174 {return 0.;}`.
Change: compute the octaves one by one and return 0 early when an upper bound of
bulk, obtained by replacing the unread octaves with their maximum 1 (RG8Unorm
noise, bilinear + mix stays in [0,1]), is already below -.1745. Same operand order
as the original sum, so with IEEE monotone rounding bound >= bulk; the extra 5e-4
margin covers fast-math reassociation. When the bound does not fire, bulk is
computed bit-for-bit in the original order and the original -.174 test and the
whole remainder of cloud_density run unchanged. Result can only differ from the
original if a culled sample had bulk >= -.174, which the bound excludes.

Kept: volume() loop, count, step positions, jitter, b-a band limits, den>.0005,
trans<.009 break, density_color, sun_visibility and mass() (shared, untouched),
S11 fog, S13 vapour/condensation. No derivatives involved (noise3 is
textureSampleLevel). g.sun.w / g.climate.x / g.atmosphere.x token counts unchanged
(one g.climate.x read, moved into a let; at_night()/afterglow() call counts same).

KEYS (each generated from the original alone, never stacked):
  first  - one check after octave 1, then octaves 2+3 fetched together.
  pair   - octaves 1+2 fetched together, one check, then octave 3.   (default)
  staged - check after octave 1 and again after octave 2 (most serial).
"""
import hashlib
import pathlib

KEYS = ("first", "pair", "staged")
TAG = "// S12 empty_sample_cull"
REL = "graphics/shaders/common.wgsl"
# B (M03stable) and A (frozen 216) share common.wgsl byte-for-byte.
SHA_IN = {"a391b9cc0ece34daf1cdd63d831981fe96d2d816bf30a8158b864f5d95d21efb"}

OLD = (
    " let bulk=mass(q)-select(.576,.536,at_night())-.285*sq((pos.y-2660.)/958.)+.052*g.climate.x;\n"
)
HEAD = (
    " " + TAG + "\n"
    " let floorBias=select(.576,.536,at_night());\n"
    " let profile=.285*sq((pos.y-2660.)/958.);\n"
    " let wetBias=.052*g.climate.x;\n"
)
BODY = {
    "first": (
        " let o1=.59*noise3(q);\n"
        " if ((o1+.26)+.125)-floorBias-profile+wetBias< -.1745{return 0.;}\n"
        " let bulk=((o1+.26*noise3(q*2.16))+.125*noise3(q*4.48))-floorBias-profile+wetBias;\n"
    ),
    "pair": (
        " let o12=.59*noise3(q)+.26*noise3(q*2.16);\n"
        " if (o12+.125)-floorBias-profile+wetBias< -.1745{return 0.;}\n"
        " let bulk=(o12+.125*noise3(q*4.48))-floorBias-profile+wetBias;\n"
    ),
    "staged": (
        " let o1=.59*noise3(q);\n"
        " if ((o1+.26)+.125)-floorBias-profile+wetBias< -.1745{return 0.;}\n"
        " let o12=o1+.26*noise3(q*2.16);\n"
        " if (o12+.125)-floorBias-profile+wetBias< -.1745{return 0.;}\n"
        " let bulk=(o12+.125*noise3(q*4.48))-floorBias-profile+wetBias;\n"
    ),
}
PROTECTED = ("g.sun.w", "g.climate.x", "g.atmosphere.x", "at_night()", "afterglow()",
             "fwidth", "dpdx", "dpdy", "fn mass(", "fn sun_visibility(", "fn volume(",
             "fn density_color(", "if bulk< -.174{return 0.;}")


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _fn_span(text, name):
    start = text.index("fn " + name + "(")
    return start, text.index("\n}\n", start)


def transform(text, key="pair"):
    if key not in KEYS:
        raise ValueError("unknown key " + repr(key))
    if TAG in text:
        raise ValueError("S12 already applied")
    if text.count("fn cloud_density(") != 1:
        raise ValueError("cloud_density anchor not unique")
    if text.count(OLD) != 1:
        raise ValueError("S12 anchor not unique / drifted")
    start, end = _fn_span(text, "cloud_density")
    at = text.index(OLD)
    if not (start < at < end):
        raise ValueError("S12 anchor outside cloud_density")
    out = text.replace(OLD, HEAD + BODY[key], 1)
    for f in PROTECTED:
        if out.count(f) != text.count(f):
            raise ValueError("protected token count changed: " + f)
    # Only cloud_density may differ.
    s2, e2 = _fn_span(out, "cloud_density")
    if text[:start] != out[:s2] or text[end:] != out[e2:]:
        raise ValueError("change escaped cloud_density")
    return out


def apply(root, key="pair"):
    path = pathlib.Path(root) / REL
    raw = path.read_bytes()
    before = _sha(raw)
    text = raw.decode("utf-8")
    if TAG in text:
        raise ValueError("S12 already applied")
    if before not in SHA_IN:
        raise ValueError("common.wgsl sha mismatch: " + before)
    out = transform(text, key).encode("utf-8")
    path.write_bytes(out)
    return {REL: (before, _sha(out))}
