"""S09 vegetation: skip only exact-zero-weight work in tree_fs (217 experiment).

1. leafDepth: canopy_visibility() result is finite in [0.18,1]; when the
   accumulated sun mask is already exactly 0 the product stays 0, so the
   compare sample is skipped. d<620 gate, .415 discard, bias, 360-620 fade
   and canopy_visibility() body are untouched.
2. dapple: only multiplies `key`; when key==0 exactly the product is 0
   (dapple finite in ~[.76,1.22]), so the noise texture fetch is skipped.
   Back-light term sat(-incidence)*.095, rim, fill, fog untouched.
No new uniform reads; g.sun.w / g.climate.x / g.atmosphere.x token counts
in WGSL are asserted unchanged. Explicit-LOD samples only (no derivatives).
"""
import hashlib, pathlib

REL = "graphics/shaders/grove.wgsl"
EDITS = [
    ("    if d<620. {mask*=canopy_visibility(pos,d,s.local);}\n",
     "    if d<620. && mask!=0. {mask*=canopy_visibility(pos,d,s.local);}\n"),
    ("    let dapple=.76+.46*noise(pos.xz*.69+vec2f(.24*pos.y));\n",
     "    var dapple=1.;\n    if key!=0. {dapple=.76+.46*noise(pos.xz*.69+vec2f(.24*pos.y));}\n"),
]
MARK = "mask!=0. {mask*=canopy_visibility"
CLEAR = ("g.sun.w", "g.climate.x", "g.atmosphere.x")


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def transform(text: str) -> str:
    if MARK in text or "if key!=0. {dapple=" in text:
        raise RuntimeError("S09 already applied")
    fs = text.index("@fragment fn tree_fs(")
    end = text.index("\n}", fs)
    body = text[fs:end]
    for old, new in EDITS:
        if text.count(old) != 1 or body.count(old) != 1:
            raise RuntimeError(f"S09 anchor not unique in tree_fs: {old.strip()}")
        body = body.replace(old, new)
    # key must be defined before the gated dapple; mask before the gated compare.
    assert body.index("let key=") < body.index("if key!=0. {dapple=")
    assert body.index("var mask=") < body.index(MARK)
    out = text[:fs] + body + text[end:]
    for f in CLEAR:
        assert out.count(f) == text.count(f), f
    return out


def apply(root: pathlib.Path) -> dict:
    p = pathlib.Path(root) / REL
    before = p.read_bytes()
    after = transform(before.decode()).encode()
    p.write_bytes(after)
    return {REL: (_sha(before), _sha(after))}
