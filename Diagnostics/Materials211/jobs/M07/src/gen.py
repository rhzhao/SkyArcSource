import sys,pathlib
F=pathlib.Path('/Volumes/SkyArcStorage/Diagnostics/Materials211/frozen/graphics')
H=pathlib.Path(__file__).parent
v=(F/'shaders/vapour.wgsl').read_text()
i=v.index('struct MistPixel'); j=v.index('fn mist_volume('); k=v.index('@fragment fn mist_fs(')
old_cond=v[:i]; old_mist=v[j:k]
assert old_cond.endswith('}\n') and old_mist.endswith('}\n')
R=lambda n:(H/n).read_text()
src=f'''#!/usr/bin/env python3
"""M07 · Materials 211 · transonic condensation (vapour.wgsl + apple/condensation.wgsl).

apply(root): root is the temporary copy's repository root. Rewrites, in place,
  root/graphics/shaders/vapour.wgsl            condensate() + mist_volume()
  root/graphics/src/apple/condensation.wgsl    shock_pixel() depth stop
Nothing else is touched. Every anchor must occur exactly once; an already
patched tree is refused. Entry points (mist_fs, eddy_vs/fs, shock_fs), the
mist_fs anchor used by native_shaders.rs and mist_volume's signature stay.

Env M07_ANGLE=atan2 keeps the original atan2/cos/sin lobe evaluation
(bit-exact source path) so the angle identity can be A/B'd on its own.
Usage: python3 -B patch.py ROOT
"""
import os, sys, pathlib

MARK = "M07: everything that depends only on the frame uniforms"
OLD_COND = {old_cond!r}
OLD_MIST = {old_mist!r}
NEW_COND = {R("new_condensate.wgsl")!r}
NEW_MIST = {R("new_mist.wgsl")!r}
ANGLE_IDENTITY = {R("angle_identity.wgsl")!r}
ANGLE_ATAN = {R("angle_atan.wgsl")!r}
SIX_IDENTITY = "(s6*cos(z)+c6*sin(z))"
SIX_ATAN = "sin(6.*theta+z)"
OLD_SHOCK = {R("old_shock.txt")!r}
NEW_SHOCK = {R("new_shock.txt")!r}


def _once(text, needle, what):
    n = text.count(needle)
    if n != 1:
        raise SystemExit(f"M07: anchor {{what}} found {{n}} times (expected 1)")


def apply(root):
    root = pathlib.Path(root)
    vap = root / "graphics" / "shaders" / "vapour.wgsl"
    cnd = root / "graphics" / "src" / "apple" / "condensation.wgsl"
    v = vap.read_text()
    c = cnd.read_text()
    if MARK in v or "M07: the extended box" in c:
        raise SystemExit("M07: tree already patched")
    _once(v, OLD_COND, "condensate()")
    _once(v, OLD_MIST, "mist_volume()")
    _once(v, "@fragment fn mist_fs(input:Quad)->MistPixel{{", "mist_fs entry")
    _once(c, OLD_SHOCK, "shock_pixel depth stop")
    atan = os.environ.get("M07_ANGLE", "identity") == "atan2"
    cond = NEW_COND.replace("/*M07_ANGLE*/\\n", ANGLE_ATAN if atan else ANGLE_IDENTITY)
    cond = cond.replace("/*M07_SIX*/", SIX_ATAN if atan else SIX_IDENTITY)
    assert "/*M07_" not in cond
    v2 = v.replace(OLD_COND, cond).replace(OLD_MIST, NEW_MIST)
    c2 = c.replace(OLD_SHOCK, NEW_SHOCK)
    assert v2.count(MARK) == 1 and v2.count("fn mist_volume(rd:vec3f,stop:f32,px:vec2f)->MistPixel{{") == 1
    vap.write_text(v2)
    cnd.write_text(c2)
    print(f"M07 applied ({{'atan2' if atan else 'identity'}} lobe): {{vap}}, {{cnd}}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 -B patch.py ROOT")
    apply(sys.argv[1])
'''
out=pathlib.Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render025/M07/patch.py')
out.write_text(src); print(len(src))
