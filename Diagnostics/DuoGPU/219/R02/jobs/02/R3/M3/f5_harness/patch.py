"""F5 R2. Pure independent single-library transforms. No automatic wiring."""
from hashlib import sha256
from pathlib import Path
import os
import re

LIBS = ('hardware','daylight','clear_dusk','nocturnal','night')
MANIFEST = '03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513'
LOCALS = """    float foam_1 = {};
    metal::float3 froth_color = metal::float3(0.62, 0.75, 0.76);
    metal::float3 surface = {};
"""
BRANCHES = (
    ('district_paving', 'f5_river', 'if (k_6 == 31.0) {'),
    ('landscape', 'f5_lake', 'if (s_22.part == 7.0) {'),
)
_TRIVIA = re.compile(r"""//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""",re.S)


def _mask(text):
    return _TRIVIA.sub(lambda m: re.sub(r'[^\n]',' ',m[0]),text)


def _one(text, pattern):
    matches = list(re.finditer(pattern, text, re.M))
    if len(matches)!=1:
        raise ValueError('F5 missing or duplicate anchor: '+pattern[:72])
    return matches[0]


def _replace(src, before, after):
    if not before or src.count(before)!=1:
        raise ValueError('F5 replacement drift: '+before[:72])
    return src.replace(before,after,1)


def _end(masked, start):
    depth = 0
    for m in re.finditer('[{}]',masked[start:]):
        depth += 1 if m[0]=='{' else -1
        if not depth:
            return start + m.start()
    raise ValueError('F5 unmatched brace')


def _function(src,name):
    masked = _mask(src)
    m = _one(masked, r'^(?:__attribute__\(\(noinline\)\) )?(?:inline )?\w+(?:::\w+)? ' +
             re.escape(name)+r'\([^{};]*\)\s*\{')
    return src[m.start():_end(masked,m.end()-1)+1]


def _body(fn,gate):
    masked = _mask(fn)
    m = _one(masked,re.escape(gate))
    return fn[m.end():_end(masked,m.end()-1)]


def _params(fn):
    return [s.strip().rstrip(',') for s in fn.split('(\n',1)[1].split('\n) {',1)[0].splitlines()]


def _nosun(fn):
    # Bind by producer, not by Naga's expression number.
    name = _one(_mask(fn),r'^    bool (\w+) = no_direct_sun\(g\);$')[1]
    if len(re.findall(r'\b'+name+r'\s*=(?!=)', _mask(fn)))!=1:
        raise ValueError('F5 ambiguous solar input')
    return name


def _project(body,name,solar):
    fields = {'a_8.y':'wallY'} if name=='f5_river' else {
        's_22.p':'localPosition','s_22.n':'normalIn','s_22.paint':'paint',solar:'noSun'}
    for src,dst in fields.items():
        body,n = re.subn(r'\b'+re.escape(src)+r'\b',dst,body)
        if not n:
            raise ValueError('F5 missing field '+src)
    return body


def _hash(text):
    return sha256(text.encode()).hexdigest()


def _anchors(src):
    # Hash only the edited branches and relevant frozen dependencies. Other
    # materials, unrelated comments and unconnected helper injections may coexist.
    land = _function(src,'landscape')
    solar = _nosun(land)
    result = {name:_hash(_project(_body(_function(src,owner),gate),name,solar))
              for owner,name,gate in BRANCHES}
    for name in ('water_radiance','scene_ray','reflectedHit','reliefHit','city_query',
                 'air_intersection','flying','material','vehiclePaint','surface_hit',
                 'airHit','city_ray','vehicleBox',
                 'shore_wash','at_night','period_has','no_direct_sun'):
        result[name]=_hash(_function(src,name))
    for name in ('landscape','district_paving','night_scene'):
        result['signature-'+name]=_hash(_function(src,name).split(') {')[0])
    _one(land,r'metal::fwidth\(s_22\.local\)')
    _one(_function(src,'district_paving'),r'float k_6 = metal::rint\(a_8\.w\);')
    result['night-water']=_hash(_body(_function(src,'night_scene'),
        'if ((s_20.part == 7.0) || ((s_20.part == 3.5) && (k_8 == 31.0))) {'))
    return result


def _active(src,mode):
    import json
    if mode not in ('off','split','on'):
        raise ValueError('F5 unknown mode')
    if 'f5_' in src or 'F5Air' in src or '// duo219 F5' in src:
        raise ValueError('F5 double injection or dirty off input')
    expected = json.loads(Path(__file__).with_name('anchors.json').read_text())
    if mode=='off':
        if _hash(src) not in expected['frozen'].values():
            raise ValueError('F5 off requires a pristine A1 input')
        return False
    if 'metal::raytracing::primitive_acceleration_structure' not in src:
        if (('fragment color_onlyOutput color_only(' in src or 'fragment sea_fsOutput sea_fs(' in src)
                and '#include <metal_raytracing>' not in src):
            return False
        raise ValueError('F5 unknown library')
    for name,actual in _anchors(src).items():
        if actual not in expected[name]:
            raise ValueError('F5 dependency drift: '+name)
    landscape = _function(src,'landscape')
    night = _function(src,'at_night')
    call = 'at_night(g)' if 'Globals& g' in night else 'at_night()'
    test = _one(landscape, r'^    bool (\w+) = '+re.escape(call)+r';$')
    guard = _body(landscape,'if ('+test[1]+') {')
    if ('night_scene(' not in guard or 'return ' not in guard or
            landscape.index(guard)>landscape.index(BRANCHES[1][2]) or
            src.count('district_paving(')!=2 or 'district_paving(' not in landscape):
        raise ValueError('F5 night dispatch drift')
    # Keep the five-library interface uniform. Night's existing early return
    # bypasses both arms; no night material or room_light is duplicated.
    return True


def transform(src: str, mode='on') -> str:
    if not _active(src,mode):
        return src
    hand = Path(__file__).with_name('inland.metal').read_text()
    out = src
    solar = _nosun(_function(src,'landscape'))
    inputs = {'noSun':solar, 'normalIn':'s_22.n','localPosition':'s_22.p',
              'paint':'s_22.paint','wallY':'a_8.y'}
    for owner,name,gate in BRANCHES:
        fn = _function(src,owner)
        body = _body(fn,gate)
        helper = _function(hand,name)
        args = []
        for decl in _params(helper):
            arg = decl.split()[-1]
            if arg not in inputs and decl not in _params(fn) and decl+' =' not in fn[:fn.index(gate)]:
                raise ValueError('F5 undefined argument: '+arg)
            args.append(inputs.get(arg,arg))
        call = '\n        return '+name+'('+', '.join(args)+');\n    '
        caller = _replace(fn,body,call)
        local = LOCALS if name=='f5_lake' else ''
        if local:
            caller = _replace(caller,local,'')
        if mode=='split':
            # Only project used fields and move the original local declarations.
            helper = helper[:helper.index(') {')+3]+'\n'+local+_project(body,name,solar).strip('\n')+'}'
        out = _replace(out,fn,'inline '+helper+'\n\n'+caller)
    return _replace(out,'inline metal::float3 f5_river(',
                    '// duo219 F5 R2 '+mode+'\ninline metal::float3 f5_river(')


def _deferred_block(src):
    # Extract both halves of the frozen aircraft path. This preserves original
    # matrix products, each part's bounds, acceptance on ties, and nozzle shading.
    air = _function(src,'air_intersection')
    fly = _function(src,'flying')
    scene = _function(src,'scene_ray')
    geometry = air[:air.index('    if (depthOnly) {')]
    # Preserve Bounce for the running distance and pass the chosen part out
    # by reference. A large by-value return changed FP contraction in CPU tests.
    def geometry_fn(text, old, new):
        text = _replace(text,'Bounce '+old+'(', '__attribute__((always_inline)) Bounce '+new+'(')
        return _replace(text, 'constant _mslBufferSizes& _buffer_sizes\n) {',
                        'constant _mslBufferSizes& _buffer_sizes,\n    thread F5Air& payload\n) {')
    geometry = geometry_fn(geometry,'air_intersection','f5_air_part')
    geometry = _replace(geometry,'    bool depthOnly,\n','')
    geometry = _replace(geometry,'    metal::float3 color_3 = {};\n','')
    fly = geometry_fn(fly,'flying','f5_flying')
    fly = _replace(fly,'air_intersection(', 'f5_air_part(')
    fly = _replace(fly,', false, g, vehicleColors, nativeVehicle, _buffer_sizes);',
                   ', g, vehicleColors, nativeVehicle, _buffer_sizes, payload);')
    shade = air[air.rindex('\n',0,air.index(' = vehiclePaint('))+1:]
    prim = _one(shade,r'vehiclePaint\((\w+\.y),')[1]
    geometry += '    payload = F5Air {d_9, '+prim+', id_1, o, r, sun_1};\n'
    geometry += '    return Bounce {d_9, {}, metal::float3(0.0), 1.0};\n}'
    shade = _replace(shade,prim,'air.primitive')
    template = Path(__file__).with_name('winner.metal').read_text()
    for key,value in {
        'GEOMETRY':geometry+'\n\n'+fly,
        'AIR_SHADE':shade,
        'SCENE_HEAD':scene[:scene.index(') {')+3].replace('scene_ray(', 'f5_water_scene('),
        'EXTINCTION':'\n'.join(scene.splitlines()[-9:]),
    }.items():
        template = _replace(template,'@'+key+'@',value)
    return template.strip()


def transform_deferred(src: str, mode='on') -> str:
    """JF5-01A alone. Never stacks on the material or another query rewrite."""
    if not _active(src,mode):
        return src
    water = _function(src,'water_radiance')
    if mode=='split':
        block = _replace(_function(src,'scene_ray'),'Bounce scene_ray(', 'Bounce f5_water_scene(')
    else:
        block = _deferred_block(src)
    caller = _replace(water,' = scene_ray(', ' = f5_water_scene(')
    return _replace(src,water,'// duo219 F5 R2 JF5-01A '+mode+'\n'+block+'\n\n'+caller)


def frozen(baseline_dir):
    base = Path(baseline_dir).resolve(strict=True)
    manifest = base.parent/'A1.sha256'
    if sha256(manifest.read_bytes()).hexdigest()!=MANIFEST:
        raise ValueError('F5 wrong A1 manifest')
    files = {}
    for line in manifest.read_text().splitlines():
        digest,name = line.split()
        data = (base/name).read_bytes()
        if sha256(data).hexdigest()!=digest:
            raise ValueError('F5 input drift: '+name)
        files[name[:-6]]=data.decode()
    return files


def apply(root: Path, baseline_dir=None, *, mode='on', deferred=False):
    """Validate the disposable clone and return in-memory sources, never write a key."""
    root = Path(root).resolve(strict=True)
    d = os.environ.get('D')
    if not d or (Path(d)/'work').resolve(strict=True) not in root.parents:
        raise ValueError('F5 requires a clone under $D/work')
    if not (root/'graphics/src/apple/pipeline.rs').is_file():
        raise ValueError('F5 missing Apple clone')
    work = (Path(d)/'work').resolve(strict=True)
    base = Path(baseline_dir) if baseline_dir is not None else work.parent/'baseline/A1'
    manifest = base.parent/'218.sha256'
    if sha256(manifest.read_bytes()).hexdigest()!='82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6':
        raise ValueError('F5 wrong clone manifest')
    records = {line.split('  ',1)[1]:line[:64] for line in manifest.read_text().splitlines()}
    for file in ('native_shaders.rs','shaders/scene.wgsl','shaders/district.wgsl','shaders/radiance.wgsl',
                 'src/apple/lighting.wgsl','src/apple/intersection.metal','src/apple/reflected_hit.metal'):
        path = 'graphics/'+file
        if sha256((root/path).read_bytes()).hexdigest()!=records[path]:
            raise ValueError('F5 clone input drift: '+file)
    inputs = frozen(base)
    render = transform_deferred if deferred else transform
    return {lib+'.metal':render(inputs[lib],mode) for lib in LIBS}
