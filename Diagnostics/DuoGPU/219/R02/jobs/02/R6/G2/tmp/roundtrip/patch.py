"""G2 R3 offline diagnostics. Never installs into the renderer."""
import hashlib
import pathlib
import json

BASE = pathlib.Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
SOURCES = {
    'ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877',
    '390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d',
    '20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9',
    '231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6',
    '89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896',
}


def _read(name):
    return pathlib.Path(__file__).with_name(name).read_text(encoding='utf-8')


def _once(s, old, new):
    if s.count(old) != 1:
        raise ValueError(f'G2 anchor mismatch: {old[:70]!r}')
    return s.replace(old, new)


PASS = {
    '37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd',
    '799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9',
}


def transform(src: str, mode='on') -> str:
    """All seven rendering libraries stay byte-identical, including on."""
    if mode not in ('off', 'split', 'on') or hashlib.sha256(src.encode()).hexdigest() not in SOURCES | PASS:
        raise ValueError('expected pristine A1 input and off/split/on')
    return src


PARENT = '244ebc1551522a3136ca22cacf8943d95eff6b64f26b58982bccb13f86188f93'


def _parent():
    blob = pathlib.Path(__file__).with_name('parent.json').read_bytes()
    if hashlib.sha256(blob).hexdigest() != PARENT:
        raise ValueError('GC3 intake drift')
    return json.loads(blob)


def glass_source(src: str) -> str:
    """Rebuild the pinned glass parent for offline comparison only."""
    manifest = _parent()
    rec = manifest['targets'].get(hashlib.sha256(src.encode()).hexdigest())
    if rec is None:
        raise ValueError('expected frozen A1 ray library')
    result = _once(src, rec['old'], manifest['insert'][rec['block']])
    if hashlib.sha256(result.encode()).hexdigest() != rec['sha']:
        raise ValueError('unexpected GC3 output')
    return result


def replay_source(src: str, mode='on') -> str:
    """Isolated compute program. No change to the production reflectedHit ABI."""
    targets = {item['sha'] for item in _parent()['targets'].values()}
    if mode not in ('on', 'off') or hashlib.sha256(src.encode()).hexdigest() not in SOURCES | targets:
        raise ValueError('expected A1 or GC3 ray library for replay')
    f = src[src.index('__attribute__((noinline)) metal::float2 reflectedHit('):
            src.index('metal::float4 material(')]
    args = 'r.originBound.xyz, r.directionBias.xyz, r.originBound.w, r.directionBias.w, nativeScene'
    call = 'reflectedHit(' + args + ')'
    if mode == 'on':
        f = _once(f, 'metal::float2 reflectedHit(', 'metal::float2 gb219ReflectedHit(')
        f = _once(f, 'nativeScene\n) {    // A closest', '''nativeScene,
    device metal::uint4 const* gbMask, metal::uint4 gbSizes, thread metal::uint4& gbAudit
) {    // A closest''')
        f = _once(f, '    auto hit = opaque.intersect(r, nativeScene);', '''    gbAudit = metal::uint4(0xffffffffu, 0u, 0xffffffffu, 0u);
    auto hit = opaque.intersect(r, nativeScene);''')
        f = _read('gb219.metal') + '\n' + f
        call = 'gb219ReflectedHit(' + args + ', mask, metal::uint4(sizes.x, proof.x, sizes.z, sizes.w), audit)'
        f = _once(f, '    intersection_params params;', '''    gbAudit.x = hit.primitive_id;
    gbAudit.y = as_type<uint>(hit.distance);
    gbAudit.w = gb219Proposal(gbMask, gbSizes, hit.primitive_id, hit.distance,
                               hit.triangle_barycentric_coord, r.origin, r.direction,
                               r.min_distance, r.max_distance);
    intersection_params params;''')
        f = _once(f, '        uint candidate = query.get_candidate_primitive_id();',
                  '''        uint candidate = query.get_candidate_primitive_id();
        if (candidate != hit.primitive_id) gbAudit.z = metal::min(gbAudit.z, candidate);''')
        f = _once(f, '    return metal::float2(closest, float(index));',
                  '''    if (index != gbAudit.x) gbAudit.w |= 8u;
    if (as_type<uint>(closest) != gbAudit.y) gbAudit.w |= 16u;
    return metal::float2(closest, float(index));''')
    kernel = _once(_read('replay.metal'), '// QUERY', 'metal::float2 winner = ' + call + ';')
    return ('#include <metal_raytracing>\n#include <metal_stdlib>\nusing metal::uint;\n'
            + f + kernel)


def apply(root: pathlib.Path):
    """No host changes, no lab slot, no filesystem access."""
    return []
