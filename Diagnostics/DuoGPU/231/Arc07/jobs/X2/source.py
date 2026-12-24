"""X2 shared: cut functions out of the frozen F library and make the one-point resolve edit."""
import hashlib, re
from pathlib import Path
F = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F')
SHA = {'daylight': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'}

def load(name='daylight'):
    b = (F / f'{name}.metal').read_bytes()
    h = hashlib.sha256(b).hexdigest()
    if name in SHA and h != SHA[name]:
        raise SystemExit(f'{name}: F changed ({h}), X2 stays off')
    return b.decode(), h

HEAD = re.compile(r'^(?:inline |__attribute__\(\(noinline\)\) )?[\w:]+ (\w+)\(\n', re.M)

def functions(src):
    out = {}
    for m in HEAD.finditer(src):
        end = src.index('\n}', m.start()) + 3
        assert m[1] not in out, m[1]
        out[m[1]] = (m.start(), src[m.start():end])
    return out

def closure(fns, roots):
    seen, todo = set(), list(roots)
    while todo:
        n = todo.pop()
        if n in seen: continue
        seen.add(n)
        todo += [w for w in set(re.findall(r'\b(\w+)\(', fns[n][1])) if w in fns and w != n]
    return sorted(seen, key=lambda n: fns[n][0])

def once(s, a, b):
    if s.count(a) != 1: raise SystemExit(f'anchor x{s.count(a)}: {a[:60]}')
    return s.replace(a, b)

def resolve_function(fns):
    """f1_landscape with its only two implicit-derivative inputs taken from the G-buffer."""
    s = fns['f1_landscape'][1]
    s = once(s, 'inline metal::float4 f1_landscape(\n    Surface s_22,\n',
             'inline metal::float4 x2_landscape(\n    Surface s_22,\n    metal::float3 x2_normal,\n    float x2_footprint,\n')
    s = once(s, 'district_normal(s_22.n, s_22.local, s_22.part == 3.5, g)', 'x2_normal')
    s = once(s, '    metal::float3 _e54 = metal::fwidth(s_22.local);\n', '')
    s = once(s, 'metal::max(0.01, metal::length(_e54))', 'x2_footprint')
    assert not re.search(r'metal::(dfdx|dfdy|fwidth)', s)
    return s
