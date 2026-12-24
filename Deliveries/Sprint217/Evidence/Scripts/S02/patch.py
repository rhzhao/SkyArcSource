"""S02 glass: zero-weight lossless early exits in building reflections. Sprint217 experiment only.

apply(root: pathlib.Path, key="glazing") -> {relpath: (sha_before, sha_after)}
  root = independent copy of D/proof/M03stable/src. Writes only inside root.
KEYS (independent; each generated from the original text; never stacked here):
  glazing : city_rays.wgsl building_light. When `filtered`==0 exactly, the
            original mix(result,glazing,filtered*w) returns result, so skip
            glazing = sky_from(...) . NaN filtered (!=0) keeps original path.
            Shared by every scene_ray consumer (facade glass, ordinary facades,
            water, Dev reflections.wgsl and Apple lighting.wgsl).
  mullion : district.wgsl facade_glass (non-framed tail, 32/63 and part 8).
            When 1-smoothstep(.15,.56,fp)==0 exactly, mix(glass,..,.67*m*0)
            returns glass; skip the two curb_line evaluations.
Not touched: intersection (city_ray/reflectedHit +-2 mm coplanar rule, tMin .11),
reach/fade/extinction, flying/terrain order, night/afterglow/off-screen,
Fresnel/gloss, fwidth (stays in caller), g.sun.w/g.climate.x/g.atmosphere.x text.
Masonry clarity+wear is S01's key (same anchor); deliberately not duplicated.
"""
import hashlib
import pathlib

KEYS = ("glazing", "mullion")
SHA_IN = {
    "graphics/shaders/city_rays.wgsl": "329f24e1ddcdd907c341b2de9c08be49c0e4ceeacaeeed6d30a51421b02e78de",
    "graphics/shaders/district.wgsl": "60cd3366c65ef02021a84c095485d145943e42f0175b4487a4ee4c4e15253b0f",
}
EDITS = {
    "glazing": (
        "graphics/shaders/city_rays.wgsl",
        "// S02 glazing",
        "    let filtered=mix(band.x*band.y,.35,smoothstep(.48,2.7,fp*(1.+hit.d/max(12.,dist))));\n"
        "    let glazing=vec3f(.022,.048,.072)+sky_from(q,reflect(ray,hit.face))*.19;\n"
        "    result=mix(result,glazing,filtered*select(.51,.91,hit.color.w>0.));\n",
        "    let filtered=mix(band.x*band.y,.35,smoothstep(.48,2.7,fp*(1.+hit.d/max(12.,dist))));\n"
        "    // S02 glazing: filtered==0 makes the mix below exactly `result`.\n"
        "    if filtered!=0. {\n"
        "    let glazing=vec3f(.022,.048,.072)+sky_from(q,reflect(ray,hit.face))*.19;\n"
        "    result=mix(result,glazing,filtered*select(.51,.91,hit.color.w>0.));\n"
        "    }\n",
    ),
    "mullion": (
        "graphics/shaders/district.wgsl",
        "// S02 mullion",
        " let cells=vec2f(select(p.x,p.z,abs(n.x)>abs(n.z)),p.y)/vec2f(2.55,3.35);\n"
        " let joint=abs(fract(cells)-.5);\n"
        " let mullion=max(curb_line(joint.x,.009,fp/2.55),curb_line(joint.y,.009,fp/3.35));\n"
        " return mix(glass,vec3f(.024,.036,.051),.67*mullion*(1.-smoothstep(.15,.56,fp)));\n",
        " // S02 mullion: a zero fade makes the final mix exactly `glass`.\n"
        " if 1.-smoothstep(.15,.56,fp)==0. {return glass;}\n"
        " let cells=vec2f(select(p.x,p.z,abs(n.x)>abs(n.z)),p.y)/vec2f(2.55,3.35);\n"
        " let joint=abs(fract(cells)-.5);\n"
        " let mullion=max(curb_line(joint.x,.009,fp/2.55),curb_line(joint.y,.009,fp/3.35));\n"
        " return mix(glass,vec3f(.024,.036,.051),.67*mullion*(1.-smoothstep(.15,.56,fp)));\n",
    ),
}
CLEAR_READS = ("g.sun.w", "g.climate.x", "g.atmosphere.x")


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def transform(text, key):
    if key not in KEYS:
        raise ValueError("unknown key %r" % key)
    _, tag, old, new = EDITS[key]
    if tag in text:
        raise RuntimeError("S02 %s already applied" % key)
    if text.count(old) != 1:
        raise RuntimeError("S02 %s anchor count %d != 1" % (key, text.count(old)))
    out = text.replace(old, new)
    for r in CLEAR_READS:
        if out.count(r) != text.count(r):
            raise RuntimeError("S02 %s changed %s read count" % (key, r))
    return out


def apply(root, key="glazing"):
    root = pathlib.Path(root).resolve()
    rel = EDITS.get(key, (None,))[0]
    if rel is None:
        raise ValueError("unknown key %r" % key)
    path = (root / rel).resolve()
    if root not in path.parents:
        raise RuntimeError("path escapes root")
    if "/Diagnostics/Sprint217/proof/" in str(path) + "/":
        raise RuntimeError("refusing to touch D/proof; pass a copy")
    before = path.read_bytes()
    text = before.decode("utf-8")
    if _sha(before) != SHA_IN[rel]:
        if EDITS[key][1] in text:
            raise RuntimeError("S02 %s already applied" % key)
        raise RuntimeError("input sha256 mismatch for %s" % rel)
    after = transform(text, key).encode("utf-8")
    path.write_bytes(after)
    return {rel: (_sha(before), _sha(after))}
