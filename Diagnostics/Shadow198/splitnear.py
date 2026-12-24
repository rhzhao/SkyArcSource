from pathlib import Path
import os
d=Path(os.environ['D'])
m=(d/'short.metal').read_text()
m=m[:m.index('    intersector<')] + m[m.index('    intersection_params'):]
m=m.replace('float closest = hit.distance;', 'float closest = r.max_distance;').replace('uint index = hit.primitive_id;', 'uint index = 0xffffffffu;').replace('float(index)', 'index == 0xffffffffu ? -1.0f : float(index)').replace('metal::max(rayBound, rayBias + 0.001f)', 'rayBound')
Path('graphics/src/apple/reflected_hit.metal').write_text(m)
s=(d/'orig/lighting.wgsl').read_text().replace('let h=nativeHit(p,ray,limit,.11);','var h=nativeHit(p,ray,limit,.11);').replace('let tint=material(h.y);','''// Recheck only the immediate neighbourhood of a real hit. The band
 // limits traversal, not which distances are considered equal.
 let other=reflectedHit(p,ray,min(max(limit,.111),h.x+.002),max(.11,h.x-.002));
 if other.y>=0. && (other.x<h.x || (other.x==h.x && other.y<h.y)) {h=other;}
 let tint=material(h.y);''')
Path('graphics/src/apple/lighting.wgsl').write_text(s)
