"""Build 218 A1 F6. Pure per-library splice, no file writes or driver state."""
from hashlib import sha256
from pathlib import Path
import re

# Source hashes, not path names. Both nighttime libraries specialize the
# predicate, but only one removes its Globals parameter.
_SOURCES = {
    '20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9': 'generic',
    '390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d': 'daylight',
    'ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877': 'clear_dusk',
    '89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896': 'nocturnal',
    '231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6': 'night',
}
ENTRIES = ('air_fs', 'skin_fs', 'canopy_fs', 'rotor_fs', 'deck_fs', 'glass_fs', 'windscreen_fs')


def _source(name):
    return Path(__file__).with_name(name + '.msl').read_text(encoding='utf-8').rstrip()


def _entry(src, name, variant, mode):
    head = f'fragment {name}Output {name}(\n'
    if src.count(head) != 1:
        raise ValueError(f'F6 entry drift: {name}')
    start = src.index(head)
    end = src.index('\n}', start) + 2
    original = src[start:end]
    signature, lines = original.split(') {\n', 1)
    init, body = lines[:-2].split('\n', 1)
    surface = re.fullmatch(r'    const Surface (s_\d+) = \{ .+ \};', init)
    if not surface:
        raise ValueError(f'F6 varying drift: {name}')
    arg = surface[1]
    # Pass the original interpolated Surface by value. Resources and address
    # spaces come directly from this entry, omitting only stage attributes.
    params = ['const Surface ' + arg]
    args = [arg]
    for line in signature.splitlines()[3:]:
        decl, mark, _ = line.removeprefix(', ').partition(' [[')
        if not mark:
            raise ValueError(f'F6 binding drift: {name}')
        params.append(decl)
        args.append(decl.split()[-1])
    if mode == 'on':
        code = _source('air_fs' if name == 'skin_fs' else name)
        if name == 'air_fs':
            cut = _source('discard')
        else:
            cut = ''
        body = code.replace('@DISCARD@', cut).replace('@OUT@', name + 'Output')
        body = re.sub(r'\bs\b', arg, body)
        if variant == 'clear_dusk':
            body = body.replace('g.sun.w', '0.24f').replace('g.climate.x', '0.0f')
        if variant == 'night':
            body = body.replace('at_night(g)', 'at_night()')
        if '@' in body:
            raise ValueError(f'F6 unresolved template: {name}')
    params_text = ',\n    '.join(params)
    helper = (f'inline {name}Output f6_{name}(\n    {params_text}\n) {{\n'
              f'{body}\n}}\n\n')
    entry = signature + ') {\n' + init + '\n    return f6_' + name + '(' + ', '.join(args) + ');\n}'
    return src[:start] + helper + entry + src[end:]


def transform(src: str, mode='on') -> str:
    if mode == 'off':
        return src
    if mode not in ('split', 'on'):
        raise ValueError('F6 expects off, split or on')
    if 'f6_air_fs(' in src:
        raise ValueError('F6 already applied')
    digest = sha256(src.encode('utf-8')).hexdigest()
    if digest in ('37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd',
                  '799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9'):
        return src
    variant = _SOURCES.get(digest)
    if variant is None:
        raise ValueError('F6 requires an intact Build 218 A1 hardware library')
    if mode == 'on':
        if src.count('brdf(') != 3:
            raise ValueError('F6 unexpected BRDF consumer')
        start = src.index('metal::float3 brdf(\n')
        end = src.index('\n}', start) + 2
        src = src[:start] + _source('brdf') + src[end:]
    for name in ENTRIES:
        src = _entry(src, name, variant, mode)
    anchor = '// language: metal2.4\n'
    if src.count(anchor) != 1:
        raise ValueError('F6 language marker drift')
    return src.replace(anchor, anchor + '// duo219 F6 ' + mode + '\n')


def apply(root: Path):
    """Read-only assembly for the integrator. F6 has no reserved arm."""
    batch = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
    work = (batch / 'work').resolve(strict=True)
    root = Path(root).resolve(strict=True)
    if work not in root.parents:
        raise ValueError('F6 requires a clone below R02/work')
    baseline = batch / 'baseline'
    frozen = (baseline / '218.sha256').read_bytes()
    if sha256(frozen).hexdigest() != '82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6':
        raise ValueError('F6 source manifest drift')
    fingerprints = {name: digest for digest, name in
                    (line.split('  ', 1) for line in frozen.decode().splitlines())}
    for name in ('graphics/shaders/air.wgsl', 'graphics/shaders/deck.wgsl',
                 'graphics/external_aircraft.rs', 'graphics/native_shaders.rs',
                 'graphics/src/apple/frame.rs', 'graphics/src/apple/trace.rs'):
        if sha256((root / name).read_bytes()).hexdigest() != fingerprints[name]:
            raise ValueError('F6 clone drift: ' + name)
    out = {'split': {}, 'on': {}}
    for key, variant in _SOURCES.items():
        name = ('hardware' if variant == 'generic' else variant) + '.metal'
        data = (baseline / 'A1' / name).read_bytes()
        if sha256(data).hexdigest() != key:
            raise ValueError('F6 library drift: ' + name)
        for mode in out:
            out[mode][name] = transform(data.decode(), mode)
    return out
