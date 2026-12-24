"""F6 R2. Standalone assembly from a validated aircraft slice. No file writes."""
from hashlib import sha256
import json
from pathlib import Path
import re

ENTRIES = ('air_fs', 'skin_fs', 'canopy_fs', 'rotor_fs', 'deck_fs', 'glass_fs', 'windscreen_fs')
LIBS = ('hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night')
FIXED = ('graphics/shaders/air.wgsl', 'graphics/shaders/deck.wgsl',
         'graphics/external_aircraft.rs', 'graphics/native_shaders.rs',
         'graphics/src/apple/frame.rs', 'graphics/src/apple/trace.rs')
FROZEN = ('37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd',
          '799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9')
_SPECIAL = (('g.sun.w', '0.24f'), ('g.climate.x', '0.0f'), ('g.atmosphere.x', '0.0f'))
_TRIVIA = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"', re.S)


def _require(ok, msg):
    if not ok:
        raise ValueError('F6 ' + msg)


def _mask(src):
    return _TRIVIA.sub(lambda m: re.sub(r'[^\n]', ' ', m[0]), src)


def _one(pattern, code, label):
    hits = list(re.finditer(pattern, code, re.M))
    _require(len(hits) == 1, f'{label} count {len(hits)}')
    return hits[0]


def _end(code, opening):
    depth = 0
    for token in re.finditer(r'[{}]', code[opening:]):
        depth += 1 if token[0] == '{' else -1
        if depth == 0:
            return opening + token.end()
    raise ValueError('F6 unclosed block')


def block(src, name, masked=None, struct=False):
    """Find one top-level Naga declaration and balance braces outside comments."""
    code = _mask(src) if masked is None else masked
    typ = r'struct ' if struct else r'(?:fragment |inline |vertex )?[\w:]+[ \t]+'
    suffix = r'\s*\{' if struct else r'\s*\([^;{}]*\)\s*\{'
    match = _one('^' + typ + re.escape(name) + suffix, code, name)
    return src[match.start():_end(code, match.end()-1)]


def aircraft(src):
    masked = _mask(src)
    data = {n: block(src, n, masked) for n in ENTRIES + ('brdf', 'at_night', 'no_direct_sun', 'air_vs', 'articulate')}
    for n in ('Surface','air_vsInput','air_vsOutput') + tuple(e + t for e in ENTRIES for t in ('Input', 'Output')):
        data[n] = block(src, n, masked, True)
    return data


def variant_of(data):
    night = data['at_night']
    air = data['air_fs']
    if re.search(r'at_night\(\s*\)', night):
        return 'night'
    if 'return true;' in night:
        return 'nocturnal'
    if 'return false;' in night:
        clear = ('float _e148 = 0.24f;' in air, 'float _e96 = 0.0f;' in air)
        _require(clear[0] == clear[1], 'inconsistent dusk constants')
        return 'clear_dusk' if clear[0] else 'daylight'
    return 'hardware'


def validate(src):
    _require('#include <metal_raytracing>' in src, 'hardware library required')
    _require('f6_air_fs(' not in src and '// duo219 F6 ' not in src, 'already applied')
    data = aircraft(src)
    variant = variant_of(data)
    manifest = json.loads(Path(__file__).with_name('anchors.json').read_text())
    expected = {**manifest['common'], **manifest[variant]}
    for name, code in data.items():
        _require(sha256(code.encode()).hexdigest() == expected[name], 'anchor drift: ' + name)
    _require(len(re.findall(r'\bbrdf\s*\(', _mask(src))) == 3, 'unexpected BRDF consumer')
    return data, variant


def _source(name):
    return Path(__file__).with_name(name + '.msl').read_text(encoding='utf-8').rstrip()


def parameters(signature):
    # End each parameter at its attribute. Commas inside texture2d<...>
    # do not delimit function arguments.
    tail = signature.split('(', 1)[1].strip()
    parsed = []
    while tail:
        m = re.match(r'([^\[\]]+?)\s+([A-Za-z_]\w*)\s*\[\[(stage_in|position|(?:texture|buffer|sampler)\(\d+\))\]\]\s*(,|$)', tail)
        _require(m, 'unrecognised stage parameter')
        parsed.append((m[1].strip(), m[2], m[3]))
        tail = tail[m.end():].lstrip()
        _require(bool(tail) == bool(m[4]), 'bad parameter separator')
    attrs = [a for _, _, a in parsed]
    _require(len(attrs) == len(set(attrs)) and {'stage_in', 'position'} <= set(attrs),
             'missing or duplicate stage attribute')
    return parsed


def _entry(original, name, variant, mode):
    signature, lines = original.split(') {\n', 1)
    init, body = lines[:-2].split('\n', 1)
    surface = re.fullmatch(r'    const Surface (s_\d+) = \{ .+ \};', init)
    _require(surface, 'surface drift: ' + name)
    arg = surface[1]
    params = ['const Surface ' + (arg if mode == 'split' else 's')]
    args = [arg]
    for typ, param, attr in parameters(signature):
        if attr in ('stage_in', 'position'):
            _require(re.search(r'\b' + param + r'\b', init), 'unused varying: ' + param)
            continue
        params.append(typ + ' ' + param)
        args.append(param)
    if mode == 'split':
        # Leave all computations and return expressions unchanged.
        count = len(re.findall(r'\breturn\b', _mask(body)))
        body, found = re.subn(r'\breturn ' + name + r'Output \{ ([^;{}]+) \};', r'return \1;', body)
        _require(count == found and count > 0, 'split return drift: ' + name)
    else:
        body = _source('air_fs' if name == 'skin_fs' else name)
        if name in ('skin_fs', 'air_fs'):
            _require(body.count('@DISCARD@') == 1, 'cutout template drift')
            body = body.replace('@DISCARD@', _source('discard') if name == 'air_fs' else '')
        if variant == 'clear_dusk':
            for old, new in _SPECIAL:
                body = body.replace(old, new)
        if variant == 'night':
            body = body.replace('at_night(g)', 'at_night()')
    _require(not re.search(r'@|\b\w+_fsOutput\b|\[\[|\.local\s*\.', _mask(body)),
             'helper type or packed access: ' + name)
    _require(body.count('metal::discard_fragment(') == {'air_fs': 2, 'canopy_fs': 1}.get(name, 0),
             'unexpected discard count: ' + name)
    declaration = ',\n    '.join(params)
    helper = f'inline metal::float4 f6_{name}(\n    {declaration}\n) {{\n{body}\n}}'
    call = f'f6_{name}(' + ', '.join(args) + ')'
    entry = signature + ') {\n' + init + f'\n    return {name}Output {{ {call} }};\n}}'
    return helper + '\n\n' + entry


def transform(src: str, mode='on') -> str:
    if mode == 'off':
        return src
    _require(mode in ('split', 'on'), 'expects off, split or on')
    if sha256(src.encode()).hexdigest() in FROZEN:
        return src
    data, variant = validate(src)
    if mode == 'on':
        _require(src.count(data['brdf']) == 1, 'ambiguous BRDF')
        src = src.replace(data['brdf'], _source('brdf'), 1)
    for name in ENTRIES:
        original = data[name]
        _require(src.count(original) == 1, 'ambiguous block: ' + name)
        src = src.replace(original, _entry(original, name, variant, mode), 1)
    anchor = '// language: metal2.4\n'
    _require(src.count(anchor) == 1, 'language marker drift')
    # Keep the single M1 unit marker when another, disjoint module owns it.
    marker = '// F6 R2 ' if '// duo219 ' in src else '// duo219 F6 '
    return src.replace(anchor, anchor + marker + mode + '\n')


def _compact(rust):
    return re.sub(r'\s+', '', re.sub(r'//[^\n]*|/\*.*?\*/', '', rust, flags=re.S))


def dispatch(scene, pipeline, reference):
    """Check every dispatch copy, including the V1 split encoder."""
    src, pipes, ref = map(_compact, (scene, pipeline, reference))
    start = 'letaircraft=!map&&!(quad&&v.camera==0)'
    draw = ref[ref.index(start):ref.index('letdetail=ifv.preview', ref.index(start))]
    copies = src.count('plane.mid.draw(')
    _require(copies > 0 and all(src.count(p) == copies for p in
             (start, draw, '&pipes.skin', 'letshock_visible=', 'plane.outfit.draw(')),
             'cabin/ordinary/shock dispatch drift')
    for start, stop in [('fnbind_rays(', '#[allow(clippy::too_many_arguments)]fntraffic('),
                        ('letquad=session.is_some_and(Session::is_quad);', 'self.effects.prepare('),
                        ('letproxy=ifquad{', 'letmist=if'),
                        ('ifaircraft&&!cabin{', 'self.effects.eddies(')]:
        first = ref.index(start)
        expected = ref[first:ref.index(stop, first)]
        _require(src.count(expected) == 1, 'scene dispatch drift: ' + start)
    for token in ('letrev=u.mirror();', 'self.bind(e,&rev,t);',
                  'if!map&&(hardware.is_none()||night)&&sides.iter().all(|p|p.w>=-15.){e.set_render_pipeline_state(&pipes.air);proxy.draw(e,0..end);}',
                  'triangle(e,&pipes.windscreen,6*56*20);triangle(e,&pipes.glass,6);',
                  'world::skin_finish(v.paint[3])<9.75'):
        _require(src.count(token) == 1, 'mirror, overlay or skin drift: ' + token)
    pairs = {'air': 'air', 'skin': 'air', 'canopy': 'air', 'rotor': 'air',
             'deck': 'deck', 'glass': 'glass', 'windscreen': 'windscreen'}
    for fs, vs in pairs.items():
        style = 'pipe' if fs in ('air', 'skin', 'deck') else 'alpha'
        binding = f'{fs}:{style}("{vs}_vs","{fs}_fs")?'
        _require(pipes.count(binding) == 1, 'pipeline drift: ' + fs)
        for rhs in re.findall(r'raw\.' + fs + r'=([^;]+);', pipes):
            _require(rhs == f'make219(d,&shader,"{vs}_vs","{fs}_fs",false,true)?'
                     and style == 'pipe', 'alternate pipeline: ' + fs)
    _require('ifmatches!(fs,"plume_fs"|"glass_fs"|"windscreen_fs"){One}else{SourceAlpha}' in pipes,
             'premultiplied overlay drift')
    region = pipes.partition('fnnight_town(')[2].partition('fncompile(')[0]
    _require(region.count('make(d,&shader,"settlement_vs","land_fs",false)') == 1
             and not any(f'"{n}"' in region for n in ENTRIES), 'night_town drift')
    return copies


def apply(root: Path):
    """No I/O beyond reads. Assemble from this work clone's frozen sibling."""
    root = Path(root).resolve(strict=True)
    work = next((p for p in root.parents if p.name == 'work' and (p.parent/'baseline').is_dir()), None)
    _require(work is not None, 'expected clone below work/')
    base = work.parent / 'baseline'
    hashes = {}
    for file, digest in [('218', '82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6'),
                         ('A1', '03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513')]:
        raw = (base / (file+'.sha256')).read_bytes()
        _require(sha256(raw).hexdigest() == digest, 'frozen manifest drift')
        hashes[file] = {n:h for h,n in (line.split('  ', 1) for line in raw.decode().splitlines())}

    def checked(directory, name, group='218'):
        data = (directory / name).read_bytes()
        _require(sha256(data).hexdigest() == hashes[group][name], 'input drift: ' + name)
        return data

    for name in FIXED:
        checked(root, name)
    scene = 'graphics/src/apple/scene.rs'
    pipeline = 'graphics/src/apple/pipeline.rs'
    dispatch((root/scene).read_text(), (root/pipeline).read_text(), checked(base/'src218', scene).decode())
    sources = {f: checked(base/'A1', f, 'A1').decode() for f in (n+'.metal' for n in LIBS)}
    return {m: {n: transform(t,m) for n,t in sources.items()} for m in ('split', 'on')}
