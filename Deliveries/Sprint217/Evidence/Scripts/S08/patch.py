"""S08 lake/river (part 7) far-distance micro-wavelet early-out. Sprint217 experiment only.

apply(root: pathlib.Path, key="micro_far") -> dict
  root = an independent copy of D/proof/M03stable/src (contains graphics/shaders).
  Edits only root/graphics/shaders/scene.wgsl, inside fn landscape, the
  `if s.part==7.` branch: the `micro`/`ripples` lines. Returns
  {relative_path: (sha256_before, sha256_after)}.

Change: original  ripples=(micro*m+current*(stream-.5)*.055)*(1.-smoothstep(95.,675.,dist)).
For dist>=675 smoothstep clamps t to exactly 1 -> 1*1*(3-2*1)=1 -> factor exactly 0.
micro is two gradient() calls = 8 explicit-LOD noise fetches (textureSampleLevel, legal in
non-uniform control flow, same pattern already in sea_fs `if dist<760.{rough=gradient(..)}`),
all finite, so the product is 0 (sign-of-zero only, see report). The guard is
`!(dist>=675.)` so NaN dist keeps the full original path. stream, current, packet,
fwidth/footprint, shadows, RT reflection (water_radiance), foam, contact AO and the two
native_shaders.rs lake anchors (shade_lake / shore) are untouched; the g.sun.w,
g.climate.x, g.atmosphere.x read counts are unchanged.
"""
import hashlib
import pathlib

KEYS = ("micro_far",)
TAG = "// S08 micro_far"
REL = "graphics/shaders/scene.wgsl"
SHA_IN = {
    "e3359ea7e0888b3d487fff602872d89513f1bbf8da777a2e697fc83ae82abfdc",  # B: proof/M03stable
    "d2dbe24f5cb619be96ebd0b6208405f20aa6c7073dae9d78dda37cf3d8e82d07",  # A: frozen 216 (same anchor)
}

OLD = (
    "    let micro=gradient((p.xz+vec2f(-.31,.24)*g.eye.w)/298.)*.14+\n"
    "              gradient((rotate(p.xz,1.6)+vec2f(.27,-.11)*g.eye.w)/95.)*.052;\n"
    "    let ripples=(micro*mix(.44,1.,flow)+current*(stream-.5)*.055)*(1.-smoothstep(95.,675.,dist));\n"
)
NEW = (
    "    " + TAG + ": 1.-smoothstep(95.,675.,dist) is exactly 0 for dist>=675; NaN keeps full path.\n"
    "    var ripples=vec2f(0.);\n"
    "    if !(dist>=675.) {\n"
    "       let micro=gradient((p.xz+vec2f(-.31,.24)*g.eye.w)/298.)*.14+\n"
    "                 gradient((rotate(p.xz,1.6)+vec2f(.27,-.11)*g.eye.w)/95.)*.052;\n"
    "       ripples=(micro*mix(.44,1.,flow)+current*(stream-.5)*.055)*(1.-smoothstep(95.,675.,dist));\n"
    "    }\n"
)
# Strings native_shaders.rs / host asserts or replaces that live in scene.wgsl, plus
# derivative and clear-dusk frozen uniform tokens: their counts must not change.
PROTECTED = (
    "let shade_lake=mix(select(.26,.115,period_has(PERIOD_LIT_WATER)),1.,light*vis);",
    "let shore=water_radiance(p,mirror_ray,dist)*exposure;",
    "vis*=1.-.97*ridge_eclipse(p);",
    "fn water_shadow(", "// Short crests",
    "fn at_night()->bool {return g.sun.w==0.&&!sunset();}",
    "fn landscape(", "@fragment fn sea_fs(",
    "g.sun.w", "g.climate.x", "g.atmosphere.x",
    "fwidth", "dpdx", "dpdy", "textureSample(", "discard",
)


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def transform(text, key="micro_far"):
    if key not in KEYS:
        raise ValueError("unknown key " + repr(key))
    if TAG in text:
        raise ValueError("S08 already applied")
    if text.count(OLD) != 1:
        raise ValueError("S08 anchor not unique / drifted")
    start = text.index("fn landscape(")
    lake = text.index("if s.part==7.{", start)
    at = text.index(OLD)
    end = text.index("let lake=mix(", lake)
    if not (start < lake < at < end):
        raise ValueError("S08 anchor outside landscape part 7")
    out = text.replace(OLD, NEW, 1)
    for f in PROTECTED:
        if out.count(f) != text.count(f):
            raise ValueError("protected token count changed: " + f)
    if out.count("gradient(") != text.count("gradient("):
        raise ValueError("gradient call count changed")
    return out


def apply(root, key="micro_far"):
    path = pathlib.Path(root) / REL
    raw = path.read_bytes()
    before = _sha(raw)
    text = raw.decode("utf-8")
    if TAG in text:
        raise ValueError("S08 already applied")
    if before not in SHA_IN:
        raise ValueError("scene.wgsl sha mismatch: " + before)
    out = transform(text, key).encode("utf-8")
    path.write_bytes(out)
    return {REL: (before, _sha(out))}
