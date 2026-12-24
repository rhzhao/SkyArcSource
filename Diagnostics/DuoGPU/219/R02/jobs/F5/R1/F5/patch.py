"""F5 R1. Transform one frozen 218 A1 library at a time, without selecting an arm."""
from hashlib import sha256
from pathlib import Path
import re

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
LIBS = {
    'hardware': '20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9',
    'daylight': '390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d',
    'clear_dusk': 'ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877',
    'nocturnal': '89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896',
    'night': '231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6',
}
EXCLUDED = (
    '37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd',
    '799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9',
)
LOCALS = """    float foam_1 = {};
    metal::float3 froth_color = metal::float3(0.62, 0.75, 0.76);
    metal::float3 surface = {};
"""
BRANCHES = (
    ('district_paving', 'f5_river', '    if (k_6 == 31.0) {'),
    ('night_scene', 'f5_night', '    if ((s_20.part == 7.0) || ((s_20.part == 3.5) && (k_8 == 31.0))) {'),
    ('landscape', 'f5_lake', '    if (s_22.part == 7.0) {'),
)


def _replace(src, before, after):
    if not before or src.count(before) != 1:
        raise ValueError('F5 missing or ambiguous anchor: ' + before[:72])
    return src.replace(before, after, 1)


def _function(src, name):
    pattern = r'^(?:metal::float[34]|float) ' + re.escape(name) + r'\(\n.*?^\}'
    matches = re.findall(pattern, src, re.M | re.S)
    if len(matches) != 1:
        raise ValueError('F5 expected one definition of ' + name)
    return matches[0]


def _params(fn):
    params = fn.split('(\n', 1)[1].split('\n) {', 1)[0]
    return [line.strip().rstrip(',') for line in params.splitlines()]


def _branch(fn, gate):
    if fn.count(gate + '\n') != 1:
        raise ValueError('F5 missing or repeated guard: ' + gate)
    start = fn.index(gate) + len(gate) + 1
    return fn[start:fn.index('\n    }', start) + 1]


def transform(src: str, mode='on') -> str:
    if mode not in ('off', 'split', 'on'):
        raise ValueError('unknown F5 mode')
    if mode == 'off':
        return src
    digest = sha256(src.encode('utf-8')).hexdigest()
    if digest in EXCLUDED:
        return src
    if digest not in LIBS.values() or 'f5_' in src:
        raise ValueError('F5 requires the untouched Build 218 A1 library')
    hand = Path(__file__).with_name('inland.metal').read_text(encoding='utf-8')
    out = src
    if mode == 'on':
        ref = _function(src, 'water_radiance')
        radiance = _function(hand, 'water_radiance')
        if _params(ref) != _params(radiance):
            raise ValueError('F5 radiance signature changed')
        out = _replace(out, ref, radiance)

    for owner, name, gate in BRANCHES:
        fn = _function(src, owner)
        body = _branch(fn, gate)
        helper = _function(hand, name)
        params = _params(helper)
        # Pass original values by their original names. No additional resource bindings.
        local_params = {'metal::float3 p_72', 'float dist_16', 'float footprint_1',
                        'float light_5', 'float vis_3', 'bool _e90'} if name == 'f5_lake' else set()
        if set(params) - set(_params(fn)) != local_params:
            raise ValueError('F5 parameter drift: ' + name)
        args = ', '.join(param.split()[-1] for param in params)
        caller = _replace(fn, body, '        return ' + name + '(' + args + ');\n')
        locals_ = LOCALS if name == 'f5_lake' else ''
        if locals_:
            caller = _replace(caller, locals_, '')
        if mode == 'split':
            # Byte-for-byte copy of the original arm, including all sample and return sites.
            helper = helper[:helper.index(') {\n') + 4] + locals_ + body + '}'
        elif name == 'f5_lake':
            helper = _function(hand, 'f5_lake_wash') + '\n\n' + helper
        out = _replace(out, fn, helper + '\n\n' + caller)
    first = 'metal::float3 f5_river('
    return _replace(out, first, '// duo219 F5 R1 ' + mode + '\n' + first)


def apply(root: Path):
    """Optional staging for a disposable work clone. No changes to selected arms."""
    root = Path(root).resolve(strict=True)
    if (D / 'work').resolve(strict=True) not in root.parents:
        raise ValueError('F5 requires a D/work/ clone')
    apple = root / 'graphics/src/apple'
    target = apple / 'bench219'
    if target.resolve() != target or not (apple / 'pipeline.rs').is_file():
        raise ValueError('F5 requires a local clone of graphics/src/apple')
    outputs = {}
    for arm, mode in [('F5S', 'split'), ('F5', 'on')]:
        folder = target / arm
        if folder.is_symlink() or folder.exists():
            raise FileExistsError(folder)
        for lib, expected in LIBS.items():
            file = lib + '.metal'
            data = (D / 'baseline/A1' / file).read_bytes()
            if sha256(data).hexdigest() != expected:
                raise ValueError('F5 frozen input drift: ' + file)
            outputs[folder / file] = transform(data.decode(), mode)
    for path, text in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('x', encoding='utf-8') as out:
            out.write(text)
