"""F5 R6. Pure independent single-library transforms. No automatic wiring."""
from hashlib import sha256
from pathlib import Path
import json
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
_TRIVIA = re.compile(r"""//(?:[^\n\\]|\\.)*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""",re.S)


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


def _function(src,name,masked=None):
    if masked is None:
        masked = _mask(src)
    m = _one(masked, r'^(?:__attribute__\(\((?:noinline|always_inline)\)\) )?(?:inline )?\w+(?:::\w+)? ' +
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
    name = _one(_mask(fn),r'^    bool (\w+) = no_direct_sun\(g\);[ \t]*$')[1]
    if len(re.findall(r'\b'+name+r'\s*=(?!=)', _mask(fn)))!=1:
        raise ValueError('F5 ambiguous solar input')
    return name


def _project(body,name,solar):
    fields = {'a_8.y':'wallY'} if name=='f5_river' else {
        's_22.p':'localPosition','s_22.n':'normalIn','s_22.paint':'paint',solar:'noSun'}
    for src,dst in fields.items():
        matches = list(re.finditer(r'\b'+re.escape(src)+r'\b', _mask(body)))
        if not matches:
            raise ValueError('F5 missing field '+src)
        for m in reversed(matches):
            body=body[:m.start()]+dst+body[m.end():]
    return body


def _hash(text):
    return sha256(text.encode()).hexdigest()


# Keep a complete dependency profile per library. A mixture of individually
# legitimate daylight and dusk functions must not qualify as a valid profile.
DEPENDENCIES = """water_radiance scene_ray reflectedHit reliefHit city_query
air_intersection flying material vehiclePaint surface_hit airHit city_ray vehicleBox
shore_wash at_night period_has no_direct_sun terrainReturn building_light
bed packet gradient sunset twilight water_light sunColor horizon fog tonemap
sat rotate noise noise3_ fbm sun_visibility wind_coord mass afterglow wash_phase
sky_from marine_drift moon_water room_light street_lux district_normal detail_sun
town_sun crown_sun flight_sun district_shadow architectural_surface building_eclipse
nativeAny nativeHit city_reflection""".split()
BEGIN = '// ==== M3 R2 shared reflected-scene hit record · begin ===='
END = '// ==== M3 R2 shared reflected-scene hit record · end ===='

# Canonicalize only declared temporaries, retaining lexical scopes and use edges.
# A height temp may legitimately shadow or be shadowed by an inner spray temp.
def _land_key(text,solar):
    scopes=[{}]
    token=re.compile(r'[{}]|\b(?:_e[0-9]+|'+re.escape(solar)+r')\b')
    decl=re.compile(r'\b(?:bool|int|uint|float|metal::float[234](?:x[234])?)\s+$')
    count=0
    def rename(m):
        nonlocal count
        name=m[0]
        if name=='{':
            scopes.append({})
        elif name=='}':
            scopes.pop()
        elif decl.search(text[max(0,m.start()-40):m.start()]):
            if name in scopes[-1]:
                raise ValueError('F5 duplicate temporary')
            count+=1
            scopes[-1][name]='$temp'+str(count)
            return scopes[-1][name]
        else:
            for scope in reversed(scopes):
                if name in scope:
                    return scope[name]
            raise ValueError('F5 unbound temporary '+name)
        return name
    return _hash(' '.join(token.sub(rename,text).split()))


def _bed_decl(mask):
    return _one(mask,r'^[ \t]*float\s+(\w+)\s*=\s*(bed)\(p_72\.xz, height_tex\);')


def _pass_key(src):
    # Ignore comments only, retaining string literals and preprocessor line boundaries.
    clean=_TRIVIA.sub(lambda m:' ' if m[0].startswith('/') else m[0],src)
    return _hash('\n'.join(x.rstrip() for x in clean.splitlines() if x.strip()))


def _key(src):
    return _hash(' '.join(_mask(src).split()))


def _anchors(src, masked):
    # Work on a single position-preserving lexical view of the library.
    get = lambda name: _function(src,name,masked)
    land = get('landscape')
    solar = _nosun(land)
    river = get('district_paving')
    result = {'river':_key(_project(_body(river,BRANCHES[0][2]),'f5_river',solar))}
    sea = _one(masked,r'^struct sea_vsInput \{')
    result['sea-suffix']=_key(src[sea.start():])
    for name in DEPENDENCIES:
        result[name]=_key(get(name))
    for name in ('landscape','district_paving','night_scene'):
        result['signature-'+name]=_key(get(name).split(') {')[0])
    result['night-water']=_key(_body(get('night_scene'),
        'if ((s_20.part == 7.0) || ((s_20.part == 3.5) && (k_8 == 31.0))) {'))
    land_mask = _mask(land)
    _one(land_mask,re.escape(LOCALS))
    gate = _one(land_mask,re.escape(BRANCHES[1][2]))
    end = _end(land_mask,gate.end()-1)
    result['lake-and-prelude']=_land_key(land_mask[:end+1],solar)
    _bed_decl(land_mask[gate.end():end])
    _one(land_mask,r'metal::fwidth\(s_22\.local\)')
    _one(_mask(river),r'float k_6 = metal::rint\(a_8\.w\);')
    if len(re.findall(r'\bdistrict_paving\s*\(',masked))!=2 or not re.search(r'\bdistrict_paving\s*\(',land_mask):
        raise ValueError('F5 district dispatch drift')
    return result


def _m3(src, masked):
    # Only the exact, unused M3 comparison block immediately after scene_ray.
    symbols = r'\b(?:M3SceneHit|m3_\w*)\b'
    if BEGIN not in src and END not in src:
        if re.search(symbols,masked):
            raise ValueError('F5 unowned M3 symbol')
        return None
    if src.count(BEGIN)!=1 or src.count(END)!=1:
        raise ValueError('F5 partial or duplicate M3 block')
    start = src.index(BEGIN)
    end = src.index(END)+len(END)
    scene = _function(src,'scene_ray',masked)
    if (src.index(scene)+len(scene)+2 != start or src[start-2:start]!='\n\n'
            or re.search(symbols,masked[:start]+masked[end:])):
        raise ValueError('F5 foreign or rewired M3 block')
    return _hash(src[start:end])


def _active(src,mode):
    if mode not in ('off','split','on'):
        raise ValueError('F5 unknown mode')
    masked = _mask(src)
    if re.search(r'\b(?:f5_\w*|F5Air)\b',masked) or re.search(r'//[ \t]*duo219\b',src):
        raise ValueError('F5 double injection or dirty off input')
    expected = json.loads(Path(__file__).with_name('anchors.json').read_text())
    if _pass_key(src) in expected['pass']:
        return False
    if 'metal::raytracing::primitive_acceleration_structure' not in masked:
        raise ValueError('F5 unknown library')
    m3 = _m3(src,masked)
    actual = _anchors(src,masked)
    if not any(actual==row['dependencies'] and m3 in (None,row['m3'])
               for row in expected['profiles'].values()):
        raise ValueError('F5 dependency profile or M3 mismatch')
    return mode!='off'


def _text(filename):
    data = Path(__file__).with_name(filename).read_text()
    hashes = json.loads(Path(__file__).with_name('anchors.json').read_text())['templates']
    if _hash(data)!=hashes[filename]:
        raise ValueError('F5 template drift '+filename)
    return data


def transform(src: str, mode='on') -> str:
    if not _active(src,mode):
        return src
    hand = _text('inland.metal')
    out = src
    solar = _nosun(_function(src,'landscape'))
    inputs = {'noSun':solar, 'normalIn':'s_22.n','localPosition':'s_22.p',
              'paint':'s_22.paint','wallY':'a_8.y'}
    for owner,name,gate in BRANCHES:
        fn = _function(src,owner)
        body = _body(fn,gate)
        helper = _function(hand,name)
        args = []
        prefix = _mask(fn).split(gate,1)[0]
        for decl in _params(helper):
            arg = decl.split()[-1]
            if arg not in inputs and decl not in _params(fn) and decl+' =' not in prefix:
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
    at = _one(_mask(out),r'^inline metal::float3 f5_river\(').start()
    return out[:at]+'// duo219 F5 R6 material '+mode+'\n'+out[at:]


def _insert(src,land,helper,target,tag):
    return _replace(src,land,'// duo219 F5 R6 '+tag+'\n'+helper.strip()+'\n\n'+target)


def _height(src,mode,prefetch):
    if not _active(src,mode):
        return src
    land=_function(src,'landscape')
    body=_body(land,BRANCHES[1][2])
    decl=_bed_decl(_mask(body))
    # Change only the callee, preserving anonymous producer name and all comments.
    line=body[decl.start():decl.start(2)]+'f5_bed'+body[decl.end(2):decl.end()]
    helper='inline '+_replace(_function(src,'bed'),'float bed(','float f5_bed(')
    if prefetch and mode=='on':
        end=body.index('\n',decl.end())
        # Never cut a block comment, continued line or literal in half.
        # A comment can start on the previous line and close before float.
        if (any(t.start()<edge<t.end() for t in _TRIVIA.finditer(body)
                for edge in (decl.start(),end)) or
            re.search(r'\\[ \t]*\r?\n',body[:end+1])):
            raise ValueError('F5 unsafe height line boundary')
        if _mask(body)[decl.end():end].strip():
            raise ValueError('F5 extra height statement')
        new='\n'+line+body[decl.end():end]+body[:decl.start()]+body[end+1:]
    else:
        new=body[:decl.start()]+line+body[decl.end():]
        if mode=='on':
            helper=_text('height.metal')
    tag='prefetch' if prefetch else 'height'
    return _insert(src,land,helper,_replace(land,body,new),tag+' '+mode)


def transform_height(src: str, mode='on') -> str:
    return _height(src,mode,False)


def transform_prefetch(src: str, mode='on') -> str:
    return _height(src,mode,True)


ARMS = {'material':transform,'height':transform_height,'prefetch':transform_prefetch}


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


def apply(root: Path, baseline_dir=None, *, batch_dir=None, mode='on', arm='material'):
    """Validate the disposable clone and return in-memory sources, never write a key."""
    root = Path(root).resolve(strict=True)
    if arm not in ARMS:
        raise ValueError('F5 unknown arm')
    supplied = batch_dir if batch_dir is not None else os.environ.get('D')
    if supplied:
        batch = Path(supplied).resolve(strict=True)
    else:
        work = next((p for p in root.parents if p.name=='work'),None)
        if work is None:
            raise ValueError('F5 missing work ancestor')
        batch = work.parent
    work = batch/'work'
    if work.is_symlink() or work not in root.parents:
        raise ValueError('F5 requires clone under batch/work')
    if not (root/'graphics/src/apple/pipeline.rs').is_file():
        raise ValueError('F5 missing Apple clone')
    base = Path(baseline_dir) if baseline_dir is not None else batch/'baseline/A1'
    manifest = batch/'baseline/218.sha256'
    if sha256(manifest.read_bytes()).hexdigest()!='82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6':
        raise ValueError('F5 wrong clone manifest')
    records = {line.split('  ',1)[1]:line[:64] for line in manifest.read_text().splitlines()}
    for file in ('native_shaders.rs','shaders/scene.wgsl','shaders/district.wgsl','shaders/radiance.wgsl',
                 'src/apple/lighting.wgsl','src/apple/intersection.metal','src/apple/reflected_hit.metal'):
        path = 'graphics/'+file
        if sha256((root/path).read_bytes()).hexdigest()!=records[path]:
            raise ValueError('F5 clone input drift: '+file)
    inputs = frozen(base)
    render = ARMS[arm]
    return {lib+'.metal':render(inputs[lib],mode) for lib in LIBS}
