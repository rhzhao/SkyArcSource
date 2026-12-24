import re
from hashlib import sha256
from pathlib import Path
from patch import apply, BASE, _function

root = Path(__file__).resolve().parents[2] / 'proof' / 'M03stable'
products = {}
for lib, digest in BASE.items():
    path = root / (lib + '.metal')
    a = path.read_bytes().decode()
    b = products[lib] = apply(a)
    assert b == apply(a)
    for bad in (b, a + ' ', a.replace('23.0', '23.1', 1)):
        try:
            apply(bad)
        except ValueError:
            continue
        raise AssertionError(lib)
    def outside(src, marker):
        return (src[:src.index(marker)], src[src.index('metal::float3 skyBase('):src.index('metal::float3 window_sky(')],
                src[src.index('float water_light('):])
    assert outside(a, 'metal::float3 sky_from(') == outside(b, 'inline bool h08_indirect_sky(')
    for name in ('sky_from','window_sky'):
        assert _function(a,name).split(') {')[0] == _function(b,name).split(') {')[0]
    direct = _function(b, 'h08_direct_sky')
    win = _function(b, 'window_sky')
    old = _function(a, 'sky_from')
    assert 'sky_from(' not in win and 'h08_direct_sky(' in win
    assert win.count('metal::pow(')==3 and direct.count('metal::pow(')==2
    assert '?' not in win + direct and 'select(' not in win + direct
    for n in (23,162,920):
        assert win.count(f'metal::pow(x, {n}.0)') == 1
        direct = direct.replace('lobe'+str(n), f'metal::pow(_e20, {n}.0)')
        win = win.replace('lobe'+str(n), f'metal::pow(_e8, {n}.0)')
    assert _function(a,'window_sky').split('float disc_2 = ')[1].split(';')[0] == win.split('float disc_2 = ')[1].split(';')[0]
    assert direct.split('float y_3 = ')[1].split('bool _e68')[0] == old.split('float y_3 = ')[1].split('bool _e56')[0]
    assert direct.split('bool _e68')[1].replace('= solar;', '= sunColor(g);') == old.split('bool _e68')[1]
    early = b.split('inline bool h08_indirect_sky(')[1].split('inline metal::float3 h08_direct_sky(')[0]
    early = re.sub(r'\n +return true;', '', early).replace('result = ', 'return ')
    assert early[early.index('    bool _e2'):early.index('    return false;')] == old[old.index('    bool _e2'):old.index('    metal::float4 _e17')] + old[old.index('    bool _e56'):old.index('    bool _e68')]
    tokens = ('g.sun.w','g.climate.x','g.atmosphere.x','.sample(','.read(','dfdx(','dfdy(','fwidth(','.intersect(', 'scene_ray(')
    counts = [a.count(t) for t in tokens]
    assert counts == [b.count(t) for t in tokens]
    print(lib,digest,sha256(b.encode()).hexdigest(),counts)
assert products['clear_dusk'] == products['daylight'].replace('g.sun.w','0.24f').replace('g.climate.x','0.0f').replace('g.atmosphere.x','0.0f')
assert len(set(products.values()))==5
print('PASS static only')
