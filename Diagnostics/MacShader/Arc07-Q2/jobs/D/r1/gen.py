#!/usr/bin/env python3
"""Q2-D r1. Skip the town_sun hardware shadow query on back-lit glass, where its weight is exactly zero.

Only the call site inside f1_landscape changes (facade_fs is its sole caller).
Glass tags 32/37/63 (facade_glass) and 59 (kovik_surface -> facade_glass) consume vis_3 only through
  exposure_2 = light * sat(n.sun)      and      gloss * light * smoothstep(0, .07, n.sun)
so n.sun < 0 makes both terms 0 for every finite visibility. The -1e-5 margin keeps a sign
disagreement between two roundings of the same dot product from ever skipping a ray that matters.
Origin: 228/A2 cut_sun, narrowed to the ray query (fbm / sun_visibility stay untouched).
Usage: python3 -B gen.py   (writes daylight, clear_dusk, control/daylight and diffs next to this file)
"""
import difflib, hashlib, re, sys
from pathlib import Path
H = Path(__file__).resolve().parent
SRC = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/work/lab5-fc/graphics/src/apple/bench219/F')
BASE = {'daylight': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
        'clear_dusk': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc'}
CALL = '''            if (_e173 < 0.5) {
                float _e176 = town_sun(p_72, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
                float _e177 = vis_3;
                vis_3 = _e177 * _e176;
            }
'''
NEW = '''            if (_e173 < 0.5) {
                // Q2-D: back-lit glass multiplies visibility by zero. Leave its shadow ray out.
                float q2d_tag = metal::rint(s_22.paint.w);
                bool q2d_glass = (s_22.part == 3.5) && ((q2d_tag == 32.0) || (q2d_tag == 37.0) || (q2d_tag == 59.0) || (q2d_tag == 63.0));
                bool q2d_idle = q2d_glass && (metal::dot(n_27, g.sun.xyz) < LIMIT);
                if (!q2d_idle) {
                    float _e176 = town_sun(p_72, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
                    float _e177 = vis_3;
                    vis_3 = _e177 * _e176;
                }
            }
'''
def need(ok, why):
    if not ok: raise ValueError('Q2-D: ' + why)
def transform(src, lib, limit='-1.0e-5'):
    need(lib in BASE, 'library ' + repr(lib))
    need(hashlib.sha256(src.encode()).hexdigest() == BASE[lib], 'input is not frozen F')
    at = [m.start() for m in re.finditer(r'(?m)^inline metal::float4 f1_landscape\(', src)]
    need(len(at) == 1, 'f1_landscape'); a = at[0]; b = src.index('\n}\n', a) + 3
    need(src.count('f1_landscape(') == 2, 'f1_landscape callers')
    f = src[a:b]; need(f.count(CALL) == 1, 'town_sun call site')
    return src[:a] + f.replace(CALL, NEW.replace('LIMIT', limit)) + src[b:]
def main():
    # control: identical code shape, but unit vectors never reach -2, so every ray of F is kept.
    for out, lib, lim in (('daylight', 'daylight', '-1.0e-5'), ('clear_dusk', 'clear_dusk', '-1.0e-5'), ('control/daylight', 'daylight', '-2.0')):
        s = (SRC / (lib + '.metal')).read_text(); t = transform(s, lib, lim); p = H / (out + '.metal')
        p.parent.mkdir(exist_ok=True); p.write_text(t)
        p.with_suffix('.diff').write_text(''.join(difflib.unified_diff(s.splitlines(1), t.splitlines(1), 'F/' + lib, 'D-r1/' + out)))
        print(hashlib.sha256(t.encode()).hexdigest(), out)
if __name__ == '__main__': main()
