"""F6 R7. Standalone assembly from a validated aircraft slice. No file writes."""
from hashlib import sha256
import json
from pathlib import Path
import re

ENTRIES = ('air_fs', 'skin_fs', 'canopy_fs', 'rotor_fs', 'deck_fs', 'glass_fs', 'windscreen_fs')
LIBS = ('hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night')
SHADOW = ('shadow_vs', 'solar_depth', 'fuselage_sun', 'sun_visibility', 'town_sun', 'district_shadow')
FIXED = ('graphics/shaders/air.wgsl', 'graphics/shaders/deck.wgsl',
         'graphics/external_aircraft.rs', 'graphics/native_shaders.rs',
         'graphics/src/apple/frame.rs', 'graphics/src/apple/inputs.rs', 'graphics/src/apple/trace.rs')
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
    data = {n: block(src, n, masked) for n in ENTRIES + SHADOW + ('brdf', 'at_night', 'no_direct_sun', 'air_vs', 'articulate')}
    for n in ('Surface','air_vsInput','air_vsOutput') + tuple(e + t for e in ENTRIES + SHADOW[:2] for t in ('Input', 'Output')):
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
    if name == 'air_fs':
        # The helper can discard. Keep the original unconditional position
        # derivatives in the stage and pass their results by value.
        for axis in ('x','y'):
            intrinsic=f'metal::dfd{axis}('
            expr=intrinsic+('s' if mode=='on' else arg)+'.p)'
            _require(body.count(intrinsic)==body.count(expr)==1, 'derivative drift')
            ident='f6_d'+axis
            init+=f'\n    const metal::float3 {ident} = {intrinsic}{arg}.p);'
            params.append('const metal::float3 '+ident)
            args.append(ident)
            body=body.replace(expr,ident)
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
        _require(len(re.findall(r'\bbrdf\s*\(', _mask(src))) == 3, 'unexpected BRDF consumer')
        _require(src.count(data['brdf']) == 1, 'ambiguous BRDF')
        src = src.replace(data['brdf'], _source('brdf'), 1)
    for name in ENTRIES:
        original = data[name]
        _require(src.count(original) == 1, 'ambiguous block: ' + name)
        src = src.replace(original, _entry(original, name, variant, mode), 1)
    anchor = '// language: metal2.4\n'
    _require(src.count(anchor) == 1, 'language marker drift')
    return src.replace(anchor, anchor + marker(src, mode))


def marker(src, mode):
    tags = re.findall(r'^// duo219 .*$', src, re.M)
    _require(len(tags) <= 1 and '// F6 R7 ' not in src, 'ambiguous module marker')
    return ('// F6 R7 ' if tags else '// duo219 F6 ') + mode + '\n'


def _shader_string(inner):
    return '"'+inner+'"' if re.fullmatch(r'\w+_(?:vs|fs)|solar_depth|', inner) else '"~"'


def _compact(rust, shader_tokens=False):
    """Strip Rust whitespace/comments outside literals. Preserve string contents."""
    # Keep lifetimes distinct from character literals. Raw strings end only at
    # a double quote followed by their full hash delimiter.
    tokens = re.compile(r'\s+|//[^\n]*|/\*|(?:br|cr|r)(#*)"|(?:b|c)?"(?:\\.|[^"\\])*"|'
                        r"""b?'(?:\\(?:u\{[0-9a-fA-F_]+\}|x[0-9a-fA-F]{2}|.)|[^'\\\n])'|.""", re.S)
    out = []
    pos = 0
    while pos < len(rust):
        token = tokens.match(rust, pos)
        value, pos = token[0], token.end()
        if value.isspace() or value.startswith('//'):
            continue
        if value == '/*':
            depth = 1
            for delimiter in re.finditer(r'/\*|\*/', rust[pos:]):
                depth += 1 if delimiter[0] == '/*' else -1
                if depth == 0:
                    pos += delimiter.end()
                    break
            _require(not depth, 'unterminated Rust comment')
        elif token[1] is not None:
            end = '"' + token[1]
            close = rust.find(end, pos)
            _require(close >= pos, 'unterminated raw string')
            pos = close + len(end)
            text = rust[token.start():pos]
            if shader_tokens:
                inner = rust[token.end():close]
                text = _shader_string(inner)
            out.append(text)
        else:
            _require(value != '"', 'unterminated string')
            if shader_tokens and value.startswith(('"','b"','c"')):
                value = _shader_string(value[value.index('"')+1:-1])
            out.append(value)
    return ''.join(out)


def _balanced(code, opening, left, right):
    depth = 0
    for i in range(opening, len(code)):
        depth += (code[i] == left) - (code[i] == right)
        if depth == 0:
            return i+1
    raise ValueError('F6 unclosed Rust '+left)


def _function(pipes, name):
    match = _one('fn'+name+r'\([^{};]*\{', pipes, name)
    i = match.end()-1
    return pipes[i:_balanced(pipes,i,'{','}')]


def _pipeline_pairs(pipes):
    # Shader string payloads cannot contain delimiters at this point.
    pipes = re.sub(r"""b?'(?:\\(?:u\{[\da-fA-F_]+\}|x[\da-fA-F]{2}|.)|[^'\\\n])'""", "'~'", pipes)
    pairs = {'air': 'air', 'skin': 'air', 'canopy': 'air', 'rotor': 'air',
             'deck': 'deck', 'glass': 'glass', 'windscreen': 'windscreen',
             'shadow':'shadow', 'solar':'sky'}
    compile_body = _function(pipes,'compile')
    for style,flag in [('pipe','false'),('alpha','true')]:
        _require(compile_body.count(f'let{style}=|vs,fs|make(d,&shader,vs,fs,{flag});')==1,
                 'blend constructor drift: '+style)
    # A Programs literal cannot silently swap an opaque field for an alias.
    # Limit Self to the actual Programs impl, so unrelated impls are ignored.
    owners = [(m.end(), _balanced(pipes,m.end()-1,'{','}'))
              for m in re.finditer(r'implPrograms\{',pipes)]
    literals = []
    for m in re.finditer(r'(Programs|Self)\{',pipes):
        if pipes[:m.start()].endswith(('impl','struct')):
            continue
        if m[1]=='Self' and not any(a<=m.start()<b for a,b in owners):
            continue
        literals.append((m.end()-1,_balanced(pipes,m.end()-1,'{','}')))
    for fs, vs in pairs.items():
        blend = fs in ('canopy','rotor','glass','windscreen')
        style = 'alpha' if blend else 'pipe'
        frag = {'shadow':'','solar':'solar_depth'}.get(fs,fs+'_fs')
        pair = f'"{vs}_vs","{frag}"'
        default = f'{style}({pair})'
        if fs=='solar':
            default = 'rt.then(||'+default+').transpose()'
        _require(compile_body.count(f'{fs}:{default}?')==1, 'pipeline drift: '+fs)
        # Check both assignments and struct fields, without claiming that
        # every unrelated field named "air" is a pipeline. Calls must expose
        # the actual VS/FS pair and a literal blend argument or known closure.
        for m in re.finditer(r'(?:\.'+fs+r'=(?!=)|[,{]'+fs+r':(?!:))',pipes):
            tail=pipes[m.end():]
            call=re.match(r'(?:(?:rt\.then\(\|\||Some\())?([\w:]+)\(',tail)
            literal = any(a<=m.start()<b for a,b in literals)
            if not call:
                _require(not literal, 'unresolved Programs field: '+fs)
                continue
            i=call.end()-1
            args=tail[i+1:_balanced(tail,i,'(',')')-1]
            if not literal and not re.search(r'"\w+_(?:vs|fs)"|"solar_depth"',args) and not re.search(r'(?:make\w*|pipe|alpha)$',call[1]):
                continue
            _require(args.count(pair)==1, 'alternate entry drift: '+fs)
            if call[1] in ('alpha','pipe'):
                _require(call[1]==style and args==pair,'alternate blend: '+fs)
            else:
                flag=re.match(r',(true|false)(?:,|$)',args.split(pair)[1])
                _require(flag and (flag[1]=='true')==blend,'alternate alpha: '+fs)
    for vs, fs in re.findall(r'"(\w+)_vs","(\w+)_fs"', pipes):
        if fs in pairs:
            _require(pairs[fs] == vs, 'vertex mismatch: ' + fs)
    region = _function(pipes,'night_town')
    if 'Self::night_pair219(' in region:
        region += _function(pipes,'night_pair219')
    towns = re.findall(r'"(\w+_vs)","(\w+_fs)",(true|false)', region)
    _require(towns and len(towns)==region.count('"settlement_vs"') and
             all(t==('settlement_vs','land_fs','false') for t in towns)
             and not any(f'"{n}"' in region for n in ENTRIES), 'night_town drift')


def _protected_slots(code):
    # Only direct integer arguments. Do not evaluate aliases, macros or casts.
    literal = (r'(0x[0-9a-fA-F_]+|0o[0-7_]+|0b[01_]+|[0-9][0-9_]*)'
               r'(?:[ui](?:8|16|32|64|128|size))?')
    counts = {5: 0, 12: 0}
    for arg in re.findall(r'set_fragment_texture\(([^,]*),', code):
        while arg.startswith('(') and arg.endswith(')'):
            arg = arg[1:-1]
        match = re.fullmatch(literal, arg)
        if match:
            value = match[1].replace('_', '')
            slot = int(value, 0 if value.startswith(('0x', '0b', '0o')) else 10)
            if slot in counts:
                counts[slot] += 1
        elif arg.endswith('::PAINT_49') or arg == 'PAINT_49':
            counts[12] += 1
    return counts


def dispatch(scene, pipeline, reference):
    """Check every dispatch copy, including the V1 split encoder."""
    src, ref = map(_compact, (scene, reference))
    pipes = _compact(pipeline, shader_tokens=True)
    start = 'letaircraft=!map&&!(quad&&v.camera==0)'
    draw = ref[ref.index(start):ref.index('letdetail=ifv.preview', ref.index(start))]
    copies = src.count('plane.mid.draw(')
    _require(copies > 0 and all(src.count(p) == copies for p in
             (start, draw, '&pipes.skin', 'letshock_visible=', 'plane.outfit.draw(')),
             'cabin/ordinary/shock dispatch drift')
    # V1 may copy the main draw, but the caster and bind definitions are
    # shared. Reject extra readers/writers outside the validated spans.
    for token in ('pass("Articulated aircraft sunlight"', 'jet_depth(', 'landing_depth',
                  'self.shadow', 'pipes.shadow', 'pipes.solar', 'fnjet_depth('):
        _require(src.count(token)==ref.count(token), 'extra shadow path: '+token)
    _require(_protected_slots(src) == _protected_slots(ref), 'depth or paint slot drift')
    for pat in (r'set_fragment_texture\(slot,', r'\(5,self\.jet_depth\('):
        _require(len(re.findall(pat,src))==len(re.findall(pat,ref)), 'shadow slot drift')
    _require(_function(src,'send') == _function(ref,'send'), 'Globals upload drift')
    for start, stop in [('fnjet_depth(', 'fnbind_rays('),
                        ('if!map&&direct{lete=pass("Articulated aircraft sunlight"', 'letcell=([(focus.x'),
                        ('fnbind_rays(', '#[allow(clippy::too_many_arguments)]fntraffic('),
                        ('letquad=session.is_some_and(Session::is_quad);', 'self.effects.prepare('),
                        ('letproxy=ifquad{', 'letmist=if'),
                        ('ifaircraft&&!cabin{', 'self.effects.eddies(')]:
        first = ref.index(start)
        expected = ref[first:ref.index(stop, first)]
        _require(src.count(expected) == 1, 'scene dispatch drift: ' + start)
    for token in ('shadow:texture(d,[512;2],DEPTH,false).ok_or("jet depth")?',
                  'landing_depth:texture(d,[512,1536],DEPTH,false)',
                  'letrev=u.mirror();', 'self.bind(e,&rev,t);',
                  'if!map&&(hardware.is_none()||night)&&sides.iter().all(|p|p.w>=-15.){e.set_render_pipeline_state(&pipes.air);proxy.draw(e,0..end);}',
                  'triangle(e,&pipes.windscreen,6*56*20);triangle(e,&pipes.glass,6);',
                  'world::skin_finish(v.paint[3])<9.75'):
        _require(src.count(token) == 1, 'mirror, overlay or skin drift: ' + token)
    _pipeline_pairs(pipes)
    _require('ifmatches!(fs,"plume_fs"|"glass_fs"|"windscreen_fs"){One}else{SourceAlpha}' in pipes,
             'premultiplied overlay drift')
    return copies


def assemble(root: Path, edit):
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
        if name == 'graphics/src/apple/trace.rs':
            # Also allow the reviewed GP probe (only adds CRC metadata).
            # Reject any other byte change including mismatched RT selectors.
            ref = checked(base/'src218', name)
            trace = (root/name).read_bytes()
            _require(trace == ref or sha256(trace).hexdigest() ==
                     'c7db0568fb63dec36ff4aafef9e298753610b6181ab48bed4b933813fdea83e8',
                     'unreviewed trace source')
            region = ref[ref.index(b'    fn vehicle('):ref.index(b'impl TraceBuilder {', ref.index(b'    fn vehicle('))]
            _require(trace.count(region) == 1, 'RT vehicle/bind/size drift')
        else:
            checked(root, name)
    scene = 'graphics/src/apple/scene.rs'
    pipeline = 'graphics/src/apple/pipeline.rs'
    dispatch((root/scene).read_text(), (root/pipeline).read_text(), checked(base/'src218', scene).decode())
    sources = {f: checked(base/'A1', f, 'A1').decode() for f in (n+'.metal' for n in LIBS)}
    return {m: {n: t if n=="night.metal" else edit(t,m) for n,t in sources.items()} for m in ('split', 'on')}


def apply(root: Path):
    return assemble(root, transform)
