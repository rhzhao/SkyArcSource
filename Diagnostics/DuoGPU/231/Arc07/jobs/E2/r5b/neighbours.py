"""How many glass-touching quads spanning several triangles near the changed ones did NOT change (obs4-W 558 and 565 rep3)."""
import json
import numpy as np
from collections import Counter
src = open('repeat.py').read(); exec(src[:src.index('# 190 pairs')]); R = json.load(open(V/'repeat.json')); out = {}
for s in (558, 565):
    a = img(N, s, 0, 'a')[..., 0][:1080].reshape(540, 2, 768, 2).transpose(0, 2, 1, 3).reshape(540, 768, 4); mix = ((a & 0x7fffffff) != (a[..., :1] & 0x7fffffff)).any(2) & (a >> 31 == 1).any(2); same = ((a & 0x7fffffff) == (a[..., :1] & 0x7fffffff)).all(2) & (a[..., 0] >> 31 == 1)
    E = next(e for e in R['events'] if e['serial'] == s); q = {tuple(p['quad']) for p in E['points']}; xs = [x for x, _ in q]; ys = [y for _, y in q]; box = (slice(min(ys), max(ys)+1), slice(min(xs), max(xs)+1)); out[s] = dict(changed=len(q), changed_mixed=sum(bool(mix[y, x]) for x, y in q), box_px=[2*min(xs), 2*min(ys), 2*max(xs)+1, 2*max(ys)+1], box_mixed=int(mix[box].sum()), box_single_triangle=int(same[box].sum()), frame_mixed=int(mix.sum()), frame_single_triangle=int(same.sum()))
(V/'neighbours.json').write_text(json.dumps(out, indent=1)); print(out)
