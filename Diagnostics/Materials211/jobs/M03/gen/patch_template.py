#!/usr/bin/env python3
"""M03 · terrain materials (Materials 211, node 0.10.25).

apply(root) rewrites only root/graphics/shaders/scene.wgsl in a temporary
copy of the repository. Terrain path: crags (rock strata / fractures),
snowpack (snow), resort_sand + shore/tide (coast), ridge_color / hills /
night_rock (32 m ridge LOD) and the s.part<.5 branch of landscape(). Full
FP32, same equations; building, water and aircraft branches are untouched.

  python3 -B patch.py ROOT              # candidate (guards + in-fragment reuse)
  python3 -B patch.py ROOT --no-share   # guards only (attribution of reuse)
"""
import sys
from pathlib import Path

MARK = 'M03 terrain.'
# native_shaders.rs replacement anchors and frozen-count fields: must be
# unchanged in number by this patch.
KEEP = ['vis*=1.-.97*ridge_eclipse(p);', 'arrayLength(&blocks)',
        'select(v.c.y,v.c.x,g.sun.w>.5)', 'g.sun.w', 'g.climate.x',
        'g.atmosphere.x', 'fn water_shadow(', '// Short crests',
        'fwidth(', 'dpdx(', 'dpdy(', 'textureSampleCompareLevel', 'discard']
EDITS = None


def apply(root, share=True):
    path = Path(root) / 'graphics' / 'shaders' / 'scene.wgsl'
    src = path.read_text()
    if MARK in src or 'fn crag_core(' in src or 'struct TerraShare' in src:
        raise SystemExit(f'M03: already applied to {path}')
    before = {k: src.count(k) for k in KEEP}
    for name, old, new in EDITS:
        n = src.count(old)
        if n != 1:
            raise SystemExit(f'M03: anchor {name} found {n} times, expected 1')
    out = src
    for name, old, new in EDITS:
        if name == 'terrain' and not share:
            assert new.count('terra_hills(s,share)') == 1
            new = new.replace('terra_hills(s,share)', 'terra_hills(s,terra_none())')
        out = out.replace(old, new, 1)
    after = {k: out.count(k) for k in KEEP}
    for k in KEEP:
        # The ridge keeps its own fwidth; the blend branch adds none.
        if before[k] != after[k]:
            raise SystemExit(f'M03: {k!r} count {before[k]} -> {after[k]}')
    for fn in ['fn hills(s:Surface)->vec4f', 'fn ridge_color(p:vec3f,n:vec3f)->vec3f',
               'fn night_rock(p:vec3f,n:vec3f,eye:vec3f)->vec3f', 'fn resort_sand(',
               'fn snow_coverage(', 'fn rock_face(', 'fn city_floor(', 'fn runway(',
               '@fragment fn ridge_fs(', '@fragment fn mirror_ridge_fs(',
               '@fragment fn land_fs(', '@fragment fn mirror_land_fs(']:
        if out.count(fn) != 1:
            raise SystemExit(f'M03: signature {fn} lost')
    path.write_text(out)
    return path


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(args) != 1:
        raise SystemExit('usage: python3 -B patch.py ROOT [--no-share]')
    print(apply(Path(args[0]), share='--no-share' not in sys.argv))
