"""Derive the R1 resolve library from the frozen X2 library. Text in, text out, no GPU."""
import hashlib
if not __debug__: raise RuntimeError('assertions required')
BASE = '67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7'
TAIL = '\n// F opaque fragments with every attachment written\n'
def sha(b): return hashlib.sha256(b).hexdigest()
def once(s, old, new):
    assert s.count(old) == 1, (s.count(old), old[:90])
    return s.replace(old, new)
COMPARES = [
    ('district_depth.sample_compare(shadow_sampler, uv_6, v_24.z - 0.00049)',
     'district_depth.sample_compare(shadow_sampler, uv_6, v_24.z - 0.00049, metal::level(0.0))'),
    ('shadow_tex.sample_compare(shadow_sampler, uv_13, z)',
     'shadow_tex.sample_compare(shadow_sampler, uv_13, z, metal::level(0.0))'),
    ('shadow_tex.sample_compare(shadow_sampler, tap, z)',
     'shadow_tex.sample_compare(shadow_sampler, tap, z, metal::level(0.0))'),
    ('leafDepth.sample_compare(shadow_sampler, uv_14, _e26.z - (bias / 4096.0))',
     'leafDepth.sample_compare(shadow_sampler, uv_14, _e26.z - (bias / 4096.0), metal::level(0.0))'),
]
def derive(raw):
    assert sha(raw) == BASE, 'frozen X2 library changed'
    s = raw.decode()
    assert s.count(TAIL) == 1
    s = s[:s.index(TAIL)] + '\n'                       # only the resolve pipeline uses this library
    for a, b in COMPARES: s = once(s, a, b)            # the maps have one level, so this names what F reads
    s = once(s, 'inline metal::float4 x2_landscape(\n',
             '__attribute__((always_inline)) inline metal::float4 x2_landscape(\n')
    s = once(s, 'fragment facade_fsOutput x2_resolve60(', 'fragment facade_fsOutput x2_resolve60_r1(')
    return s.encode()
