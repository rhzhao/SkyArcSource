"""S01 solid-wall (masonry) zero-weight texture skip, Sprint217 experiment only.

apply(root: pathlib.Path, key="masonry_zero_clarity") -> dict
  root = an independent copy of D/proof/M03stable/src (contains graphics/shaders).
  Edits only root/graphics/shaders/district.wgsl, inside fn wall_finish, the
  masonry tail (k = 38/39/40/41 and the 64->39 alias; 42-45 untouched).
  Returns {relative_path: (sha256_before, sha256_after)}.

Change: compute the original `clarity` (same expression, same operands) before the
cell/seam work. If it is exactly 0.0 the original result reduces to
colour*(1.+.12*(wear-.5)) (joint*0, (vein,grain terms)*0 vanish for finite inputs;
curb_line is finite since radius>=.012, noise is an explicit-LOD texture fetch).
NaN clarity falls through to the original path. fwidth stays in the caller
(scene.wgsl landscape, before material dispatch). No geometry, RT rays, samples,
lighting (land_radiance), g.sun.w / g.climate.x / g.atmosphere.x reads touched.
No second land_radiance exists on the masonry path in B, so the F2 "ribs==0"
lighting skip has no target here (see D/jobs/S01/report.md).
"""
import hashlib
import pathlib

KEYS = ("masonry_zero_clarity",)
TAG = "// S01 masonry_zero_clarity"
REL = "graphics/shaders/district.wgsl"
# B (M03stable) and A (frozen 216) share this district.wgsl byte-for-byte.
SHA_IN = {"60cd3366c65ef02021a84c095485d145943e42f0175b4487a4ee4c4e15253b0f"}

OLD = (
    " let y=q.y/span.y;\n"
    " let stagger=select(0.,.5*fract(floor(y)*.5)*2.,k==38.||k==40.);\n"
    " let cell=vec2f(q.x/span.x+stagger,y);\n"
    " let local=abs(fract(cell)-.5);\n"
    " let seam=min((.5-local.x)*span.x,(.5-local.y)*span.y);\n"
    " let clarity=1.-smoothstep(.23,.98,fp/span.y);\n"
    " let joint=curb_line(seam,select(.019,.008,k==40.),fp)*clarity;\n"
)
NEW = (
    " " + TAG + "\n"
    " let clarity=1.-smoothstep(.23,.98,fp/span.y);\n"
    " if clarity==0. {\n"
    "    let wearFar=noise(vec2f(horizontal*1.31,q.y*.078));\n"
    "    return colour*(1.+.12*(wearFar-.5));\n"
    " }\n"
    " let y=q.y/span.y;\n"
    " let stagger=select(0.,.5*fract(floor(y)*.5)*2.,k==38.||k==40.);\n"
    " let cell=vec2f(q.x/span.x+stagger,y);\n"
    " let local=abs(fract(cell)-.5);\n"
    " let seam=min((.5-local.x)*span.x,(.5-local.y)*span.y);\n"
    " let joint=curb_line(seam,select(.019,.008,k==40.),fp)*clarity;\n"
)


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def transform(text, key="masonry_zero_clarity"):
    if key not in KEYS:
        raise ValueError("unknown key " + repr(key))
    if TAG in text:
        raise ValueError("S01 already applied")
    if text.count("fn wall_finish(") != 1:
        raise ValueError("wall_finish anchor not unique")
    if text.count(OLD) != 1:
        raise ValueError("S01 anchor not unique / drifted")
    start = text.index("fn wall_finish(")
    end = text.index("\n}\n", start)
    at = text.index(OLD)
    if not (start < at < end):
        raise ValueError("S01 anchor outside wall_finish")
    out = text.replace(OLD, NEW, 1)
    for f in ("g.sun.w", "g.climate.x", "g.atmosphere.x", "fwidth", "dpdx", "dpdy"):
        if out.count(f) != text.count(f):
            raise ValueError("protected token count changed: " + f)
    return out


def apply(root, key="masonry_zero_clarity"):
    path = pathlib.Path(root) / REL
    raw = path.read_bytes()
    before = _sha(raw)
    text = raw.decode("utf-8")
    if TAG in text:
        raise ValueError("S01 already applied")
    if before not in SHA_IN:
        raise ValueError("district.wgsl sha mismatch: " + before)
    out = transform(text, key).encode("utf-8")
    path.write_bytes(out)
    return {REL: (before, _sha(out))}
