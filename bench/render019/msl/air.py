"""0.10.19 · 02 · hand-written MSL swaps for the frozen 188 Metal source.

vapour(src) replaces condensate() + mist_volume() (transonic condensation march)
with msl/vapour.metal. sky(src) replaces cloud_density() + density_color() +
volume() (sky cloud volume and its scattering) with msl/sky.metal. Each takes a
complete MSL source and returns the complete replaced source; the two touch
disjoint spans, so they compose in either order.

Every swap asserts the exact base span (sha256), the callers that must survive,
and that bindings and hardware intersection calls are untouched.
Base: /Volumes/SkyArcStorage/Diagnostics/0.10.15/solar/A.metal
      sha256 b6f14ba3f7ea4031f0105e4effb0d6147a1d8a5ce89a16ca53ce36e4390baecc
"""
from pathlib import Path
import hashlib
import re
import sys

HERE = Path(__file__).resolve().parent

VAPOUR_SPAN = ('float condensate(\n', 'MistPixel shock_pixel(\n',
               'b59ef640fad2ca3860f8735986f418229b86a967ee4d5d8ea2ab85b7eeeb1296')
SKY_SPAN = ('float cloud_density(\n', 'metal::float4 sky_lookup(\n',
            '1a36516e5958da93630a858e019d296b1e02afa8cee89728f9922493be0442b6')


def _sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def _bindings(s):
    """Every attribute-bound parameter and entry point, to prove nothing moved."""
    return sorted(re.findall(r'\[\[(?:buffer|texture|sampler)\(\d+\)\]\]|^(?:vertex|fragment|kernel) .*$', s, re.M))


def _swap(src, span, body, keep):
    start, end, digest = span
    assert src.count(start) == 1, f'expected one {start!r}, got {src.count(start)}'
    assert src.count(end) == 1, f'expected one {end!r}, got {src.count(end)}'
    i = src.index(start)
    j = src.index(end, i)
    old = src[i:j]
    assert _sha(old) == digest, f'base span {start.strip()} changed: {_sha(old)}'
    out = src[:i] + body.rstrip('\n') + '\n\n' + src[j:]
    assert out != src
    assert _bindings(out) == _bindings(src), 'bindings or entry points changed'
    assert out.count('tracer.intersect(') == src.count('tracer.intersect(')
    for token, count in keep.items():
        assert out.count(token) == count, f'{token!r}: {out.count(token)} != {count}'
    return out


def vapour(src: str) -> str:
    body = (HERE / 'vapour.metal').read_text()
    calls = src.count('mist_volume(')
    assert calls == 5, calls
    return _swap(src, VAPOUR_SPAN, body, {
        'MistPixel mist_volume(\n': 1,
        'mist_volume(': calls,
        'condensate(': 0,
        'vapour_density(': 2,
        'VapourK vapour_k(\n': 1,
    })


def sky(src: str) -> str:
    body = (HERE / 'sky.metal').read_text()
    assert src.count('cloud_density(') == 3 and src.count('density_color(') == 2
    return _swap(src, SKY_SPAN, body, {
        'float cloud_density(\n': 1,
        'cloud_density(': 3,
        'metal::float4 volume(\n': 1,
        ' volume(p_': 2,
        ' volume(eye_2,': 1,
        'density_color(': 0,
        'cloud_shade(': 2,
        'CloudK cloud_k(\n': 1,
    })


def main():
    if len(sys.argv) != 3:
        sys.exit('usage: air.py BASE.metal OUT_DIR  (writes V.metal, S.metal, VS.metal)')
    base, out = Path(sys.argv[1]), Path(sys.argv[2])
    src = base.read_text()
    v = vapour(src)
    s = sky(src)
    vs = sky(v)
    assert vs == vapour(s)
    out.mkdir(parents=True, exist_ok=True)
    print(_sha(src), base.name, sep='  ')
    for name, text in [('V', v), ('S', s), ('VS', vs)]:
        (out / (name + '.metal')).write_text(text)
        print(_sha(text), name + '.metal', sep='  ')


if __name__ == '__main__':
    main()
