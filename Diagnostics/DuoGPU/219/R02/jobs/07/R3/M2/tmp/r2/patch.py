"""07/M2 R2 aggregate patch (dev copy only). Binds the P1 two-level table
(DIR slot 8, POOL slot 9) and the host control block (slot 10) per
jobs/07/binding.md, adds separate day / dusk switches and keeps the original
hardware RT on every miss. Not for the public package.

No top-level side effects.
  transform(src, mode='on', s4=None) -> str  MSL only. Pure: no file names, no state.
      off: identity. split: slots + control only, lookup never runs.
      day / dusk: one period compiled in. both / on: runtime flags per period.
      Every mode except off/split needs s4 = text of S4 sun219.metal (sun219_checked).
  apply(root, s4=None, extra=True) -> list   host + MSL for a D/work clone of src218.
      Run LAST: C02 P1 S1 S2 S3 S4 S5 S6 P2 M2 (S6 hashes the original trace.rs).
      R2: one S6 ticket end to end, real split variants under bench219/S07/split/.
Any anchor drift raises before anything is written.
"""
from pathlib import Path
import hashlib
import re

HERE = Path(__file__).resolve().parent
D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
MODES = ('off', 'split', 'day', 'dusk', 'both', 'on')
# Library -> compile-time period specialisation. daylight serves Day and Dusk
# presets (use_daylight gain 1 / 0.24); clear_dusk is daylight with g.sun.w = 0.24f.
LIBS = {'hardware': 'both', 'daylight': 'both', 'clear_dusk': 'dusk',
        'nocturnal': 'off', 'night': 'off', 'apple': 'off', 'post': 'off'}
ORIG = ('    CityHit _e60 = city_query(p_24 + metal::float3(0.0, 0.12, 0.0), _e57.xyz, 1150.0, true, '
        'g, nativeScene, surfaceColors, _buffer_sizes);')
RET = ('    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d))) * '
       '(1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));')
SIZES = ', constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]'
ARGS = 'dir07, pool07, k07, '
DECL = 'device const uint* dir07,\n    device const uint* pool07,\n    constant M2Control07& k07,\n    '
ENTRY = (', device const uint* dir07 [[buffer(8)]]\n'
         ', device const uint* pool07 [[buffer(9)]]\n'
         ', constant M2Control07& k07 [[buffer(10)]]\n')
TAKEN = ('M2Control07', 'dir07', 'pool07', 'k07', 'm2_lookup07',
         '[[buffer(8)]]', '[[buffer(9)]]', '[[buffer(10)]]')
REQUIRED = ('layout.rs', 'upper.rs', 'lower.rs', 'index.rs', 'dirty.rs', 'upload.rs')
OPTIONAL = ('near_floor.rs',)
R2 = D / 'jobs/07/R2'
# Mandated order (task 03:52): each owner's apply, M2 last.
ORDER = ('C02', 'P1', 'S1', 'S2', 'S3', 'S4', 'S5', 'S6', 'P2')
# Owners without a patch.py yet: stage these files verbatim (exclusive create).
STAGE = {'P1': ('layout.rs', 'layout219.metal'), 'P2': ('upload.rs',)}


def taken(text, name):
    if name.startswith('[['):
        return name in text
    return re.search(r'(?<![\w])' + re.escape(name) + r'(?![\w])', text) is not None


def one(s, x, y):
    n = s.count(x)
    if n != 1:
        raise RuntimeError(f'anchor count {n}: {x[:100]!r}')
    return s.replace(x, y)


def functions(src):
    """Top-level MSL definitions written by naga: '<type> name(\\n ... \\n}\\n'."""
    out = {}
    for m in re.finditer(r'^(fragment |vertex |kernel )?[A-Za-z_][\w:<>, ]*? ([A-Za-z_]\w*)\(\n', src, re.M):
        end = src.find('\n}\n', m.end())
        if end < 0:
            raise RuntimeError('unterminated ' + m.group(2))
        if m.group(2) in out:
            raise RuntimeError('duplicate definition ' + m.group(2))
        out[m.group(2)] = (m.start(), end + 3, bool(m.group(1)))
    return out


def callers(src, fns, target):
    """target plus every definition reaching it through calls."""
    need, todo = {target}, [target]
    while todo:
        t = todo.pop()
        pat = re.compile(r'(?<![\w.])' + re.escape(t) + r'\(')
        for name, (a, b, _) in fns.items():
            if name not in need and pat.search(src[src.index('{', a):b]):
                need.add(name)
                todo.append(name)
    return need


def snippet(mode, s4):
    s = (HERE / 'm2_219.metal').read_text()
    s = one(s, '/*M2_PERIOD*/', {'day': 'if (!day) return -1;', 'dusk': 'if (day) return -1;'}.get(mode, ''))
    if mode == 'split':
        return one(s, '/*M2_READ*/', 'return -1;')
    if s4 is None or 'inline int sun219_checked(' not in s4 or 'inline int sun219(' not in s4:
        raise RuntimeError('mode needs S4 sun219.metal with sun219_checked')
    for bad in TAKEN:
        if taken(s4, bad):
            raise RuntimeError('S4 source collides with M2 name ' + bad)
    s = one(s, '/*M2_READ*/', 'return sun219_checked(dir07, pool07, o, ray, k07.frame);')
    return s4.rstrip('\n') + '\n' + s


def town_block():
    """Replacement for the single city_query line. LIT feeds the exact miss value
    (limit 1150.0), DARK the ray minimum 0.58 (< 966, smoothstep is exactly 0),
    into the UNCHANGED original return expression, so every path evaluates the
    same runtime arithmetic. o07 is the original argument expression, once."""
    return ('    metal::float3 o07 = p_24 + metal::float3(0.0, 0.12, 0.0);\n'
            '    const int c07 = m2_lookup07(dir07, pool07, k07, o07, _e57.xyz, g.optics.x);\n'
            '    CityHit _e60 = CityHit {1150.0, {}, metal::float3(0.0), metal::float4(0.0)};\n'
            '    if (c07 == 2) {\n        _e60.d = 0.58;\n    } else if (c07 != 1) {\n'
            '        _e60 = city_query(o07, _e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);\n'
            '    }')


def transform(src, mode='on', s4=None):
    if mode not in MODES:
        raise ValueError(mode)
    if mode == 'off':
        return src
    if mode == 'on':
        mode = 'both'
    for bad in TAKEN:
        if taken(src, bad):
            raise RuntimeError('already patched or slot taken: ' + bad)
    if src.count('float town_sun(\n') != 1 or src.count(ORIG) != 1 or src.count(RET) != 1:
        raise RuntimeError('town_sun anchors drifted')
    glue = snippet(mode, s4)
    fns = functions(src)
    need = callers(src, fns, 'town_sun')
    entries = [n for n in need if fns[n][2]]
    if not entries:
        raise RuntimeError('no entry point reaches town_sun')
    s = src
    for name in sorted(need, key=lambda n: -fns[n][0]):  # back to front, offsets stay valid
        a, b, entry = fns[name]
        text = s[a:b]
        cut = text.index('{')
        head, body = text[:cut], text[cut:]
        for callee in need - {name}:
            if not fns[callee][2]:
                body = re.sub(r'(?<![\w.])' + re.escape(callee) + r'\(', callee + '(' + ARGS, body)
        head = one(head, SIZES, ENTRY + SIZES) if entry else one(head, ' ' + name + '(\n    ', ' ' + name + '(\n    ' + DECL)
        if name == 'town_sun':
            body = one(body, ORIG, town_block())
        s = s[:a] + head + body + s[b:]
    first = min(fns[n][0] for n in need)
    s = s[:first] + glue + '\n' + s[first:]
    for slot in ('[[buffer(8)]]', '[[buffer(9)]]', '[[buffer(10)]]'):
        if s.count(slot) != len(entries):
            raise RuntimeError('binding count mismatch ' + slot)
    for key in ('tracer.intersect(', 'opaque.intersect(', 'intersection_query<triangle_data>',
                'accept_any_intersection(true)', 'city_query(', 'nativeHit(', 'town_sun('):
        if s.count(key) != src.count(key):
            raise RuntimeError('call count changed: ' + key)
    if s.count('m2_lookup07(dir07, pool07, k07, o07') != 1 or s.count(town_block()) != 1:
        raise RuntimeError('lookup not unique')
    return s


# ---------------------------------------------------------------------------
# Dev copy wiring. Only D/work/<clone>; never the shared tree or public package.

def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def a1_sources():
    """Frozen A1 MSL (byte-equal to iOS 218 OUT_DIR), checked against A1.sha256."""
    want = {}
    for line in (D / 'baseline/A1.sha256').read_text().splitlines():
        if line.strip():
            h, name = line.split(None, 1)
            want[Path(name.strip().lstrip('*')).name] = h
    out = {}
    for lib in LIBS:
        p = D / 'baseline/A1' / f'{lib}.metal'
        if want.get(p.name) != _sha(p):
            raise RuntimeError('A1 manifest mismatch ' + p.name)
        out[lib] = p.read_text()
    return out


def variants(s4, mode_override=None):
    src = a1_sources()
    return {lib: transform(src[lib], mode_override or m, s4) for lib, m in LIBS.items() if m != 'off'}


def split_variants():
    src = a1_sources()
    return {lib: transform(src[lib], 'split') for lib, m in LIBS.items() if m != 'off'}


def module_rs(solar, extra):
    for f in REQUIRED:
        if not (solar / f).is_file():
            raise RuntimeError('missing sibling module ' + f)
    lines = ['//! 07 solar219, dev copy only. Generated by 07/M2 patch.py from the files present.',
             '//! Not in the public package. Slots per jobs/07/binding.md: DIR 8, POOL 9, control 10.',
             '#![allow(dead_code)]']
    if (solar / 'light07.rs').is_file():
        lines.append('pub(crate) mod light07;')
    elif (solar.parent / 'solar07/light07.rs').is_file():
        lines.append('#[path = "../solar07/light07.rs"]\npub(crate) mod light07;')
    else:
        raise RuntimeError('missing C02 light07.rs')
    for f in REQUIRED + (tuple(x for x in OPTIONAL if (solar / x).is_file()) if extra else ()):
        lines.append(f'pub(crate) mod {f[:-3]};')
    lines += ['pub(crate) mod m2core;', 'pub(crate) mod m2;',
              'pub(crate) use m2::{compile_failed, init, pick, LoaderMask, Slot};',
              'pub(crate) use m2core::Lib;', '']
    return '\n'.join(lines)


def plan(root, extra=True, work=None):
    r = Path(root).resolve()
    work = Path(work or D / 'work').resolve()
    if work not in r.parents:
        raise RuntimeError('apply only to clones below D/work: ' + str(r))
    a = r / 'graphics/src/apple'
    solar = a / 'solar219'
    if solar.is_symlink() or not solar.is_dir():
        raise RuntimeError('solar219 missing; run assemble() or apply C02 P1 S1 S2 S3 S4 S5 S6 P2 first')
    for f in ('mod.rs', 'm2.rs', 'm2core.rs'):
        if (solar / f).exists():
            raise RuntimeError('already applied: solar219/' + f)
    if (a / 'bench219/S07').exists():
        raise RuntimeError('already applied: bench219/S07')
    files = {}
    t = (a / 'trace.rs').read_text()
    t = one(t, 'pub(super) struct Trace {\n    rays: Rays,',
            'pub(super) struct Trace {\n    // 07/M2: DIR/POOL pair built from this AS input, same generation.\n'
            '    s07: super::solar219::Slot,\n    rays: Rays,')
    t = one(t, '        let rays = Rays::build_buffer(d, q, gate, points, total)?;',
            '        // 07/M2: same immutable points and primitive order as the city AS, read\n'
            '        // before any GPU user. Any failure leaves no pair and the original RT.\n'
            '        let s07 = super::solar219::Slot::build(d, &points, total);\n'
            '        let rays = Rays::build_buffer(d, q, gate, points, total)?;')
    t = one(t, '        Ok(Trace {\n            rays,', '        Ok(Trace {\n            s07,\n            rays,')
    t = one(t, '    pub fn triangles(&self) -> usize {',
            '    /// 07/M2 slots 8/9/10, bound with the AS so every pass shares one snapshot.\n'
            '    pub(super) fn bind_s07(&self, enc: &RenderCommandEncoderRef, sun: &[f32; 4]) {\n'
            '        self.s07.bind(enc, sun);\n    }\n'
            '    pub(super) fn s07_mask(&self) -> u32 {\n        self.s07.mask()\n    }\n'
            '    pub fn triangles(&self) -> usize {')
    files[a / 'trace.rs'] = t
    s = (a / 'scene.rs').read_text()
    # Outside the optics filter: a declared slot is never left unbound.
    s = one(s, '        let mut sizes = [self.block_count as u32 * 16, 0, 0];\n',
            '        let mut sizes = [self.block_count as u32 * 16, 0, 0];\n'
            '        if let Some((_, accel)) = self.rt.as_ref() {\n'
            '            accel.bind_s07(e, &u.sun);\n        }\n')
    s = one(s, '        let raster = Programs::new(d, false)?;\n',
            '        let _s07_loader = super::solar219::LoaderMask::set(trace.as_ref().map_or(0, |t| t.s07_mask()));\n'
            '        let raster = Programs::new(d, false)?;\n')
    files[a / 'scene.rs'] = s
    p = (a / 'pipeline.rs').read_text()
    hw = 'include_str!(concat!(env!("OUT_DIR"), "/hardware.metal"))'
    p = one(p, 'if super::lab218::arm().terrain() { include_str!("bench218/hardware.metal") } else { ' + hw + ' }',
            'if super::lab218::arm().terrain() { include_str!("bench218/hardware.metal") } else { '
            'super::solar219::pick(super::solar219::Lib::Hardware, include_str!("bench219/S07/hardware.metal"), '
            'include_str!("bench219/S07/split/hardware.metal"), ' + hw + ') }')
    for lib, enum in (('clear_dusk', 'ClearDusk'), ('daylight', 'Daylight')):
        orig = f'include_str!(concat!(env!("OUT_DIR"), "/{lib}.metal"))'
        p = one(p, f'Self::compile(d, true, if super::lab218::arm().terrain() {{ include_str!("bench218/{lib}.metal") }} else {{ {orig} }})',
                f'Self::compile_s07(d, true, super::solar219::Lib::{enum}, if super::lab218::arm().terrain() '
                f'{{ include_str!("bench218/{lib}.metal") }} else {{ super::solar219::pick(super::solar219::Lib::{enum}, '
                f'include_str!("bench219/S07/{lib}.metal"), include_str!("bench219/S07/split/{lib}.metal"), {orig}) }}, {orig})')
    p = one(p, '        Self::compile(d, rt, src)\n    }\n',
            '        Self::compile_s07(d, rt, super::solar219::Lib::Hardware, src, if rt && !super::lab218::arm().terrain() { ' + hw + ' } else { src })\n'
            '    }\n'
            '    /// 07/M2: a variant that fails to compile falls back to the original library.\n'
            '    fn compile_s07(d: &DeviceRef, rt: bool, lib: super::solar219::Lib, src: &\'static str, original: &\'static str) -> Result<Self, String> {\n'
            '        Self::compile(d, rt, src).or_else(|e| {\n'
            '            if src == original {\n                return Err(e);\n            }\n'
            '            super::solar219::compile_failed(lib, &e);\n'
            '            Self::compile(d, rt, original)\n'
            '        })\n    }\n')
    files[a / 'pipeline.rs'] = p
    m = (a / 'mod.rs').read_text()
    m = one(m, '\nmod trace;\n', '\nmod solar219;\nmod trace;\n')
    m = one(m, '        lab218::init(&args, trial.is_some());\n',
            '        lab218::init(&args, trial.is_some());\n'
            '        solar219::init(&args, lab218::arm() == lab218::Arm::A);\n')
    files[a / 'mod.rs'] = m
    files[solar / 'mod.rs'] = module_rs(solar, extra)
    files[solar / 'm2.rs'] = (HERE / 'm2.rs').read_text()
    files[solar / 'm2core.rs'] = (HERE / 'm2core.rs').read_text()
    return files


def apply(root, s4=None, extra=True, work=None, floor=None):
    """work: test-only override of the allowed parent (default D/work).
    floor: optional S5 `with_floor` callable; applied to the on variants only
    (never split / off / night), S5's own compile-time switch."""
    root = Path(root)
    files = plan(root, extra, work)
    a = Path(root).resolve() / 'graphics/src/apple'
    if s4 is None:
        s4 = (a / 'solar219/sun219.metal').read_text()
    out = a / 'bench219/S07'
    msl = {out / f'{lib}.metal': (floor(text, enabled=True) if floor else text) for lib, text in variants(s4).items()}
    msl.update({out / 'split' / f'{lib}.metal': text for lib, text in split_variants().items()})
    (out / 'split').mkdir(parents=True)
    for p, v in {**files, **msl}.items():
        p.write_text(v)
    return sorted(str(p.relative_to(Path(root).resolve())) for p in {**files, **msl})



def _load(who, name='patch.py'):
    """Import an owner's R2 script by path without writing bytecode."""
    import importlib.util
    import sys
    path = R2 / who / name
    spec = importlib.util.spec_from_file_location(f'r2_{who.lower()}_{Path(name).stem}', path)
    mod = importlib.util.module_from_spec(spec)
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = old
    return mod


def steps():
    """What assemble() will do, with fingerprints, before touching anything."""
    out = []
    for who in ORDER:
        p = R2 / who / 'patch.py'
        if p.is_file():
            out.append((who, 'apply', str(p), _sha(p)))
        elif who in STAGE:
            for f in STAGE[who]:
                src = R2 / who / f
                if src.is_file():
                    out.append((who, 'stage', str(src), _sha(src)))
                elif f.endswith('.rs'):
                    raise RuntimeError(f'{who} has neither patch.py nor {f}')
        else:
            raise RuntimeError(f'{who} has no R2 patch.py')
    out.append(('M2', 'apply', str(HERE / 'patch.py'), _sha(HERE / 'patch.py')))
    return out


def assemble(root, floor=False, extra=True, s4_wave=False):
    """Build the 07 dev copy on a clean D/work clone of src218: every owner's
    R2 apply in ORDER, then M2. Independent, default-off trials:
      floor=True    S5 with_floor on the on variants (needs --solar07-columns near
                    at run time; without the P1 column it never certifies).
      s4_wave=True  S4 experimental_msl(wave=True) instead of sun219.metal (J07-02).
    Returns the step list with fingerprints."""
    r = Path(root).resolve()
    if (D / 'work').resolve() not in r.parents:
        raise RuntimeError('assemble only into a clone below D/work: ' + str(r))
    plan_steps = steps()
    s5 = None
    for who, action, path, digest in plan_steps[:-1]:
        if _sha(path) != digest:
            raise RuntimeError(f'{who} changed during assembly')
        if action == 'apply':
            mod = _load(who)
            mod.apply(r)
            if who == 'S5' and floor:
                s5 = mod.with_floor
        else:
            dst = r / 'graphics/src/apple/solar219' / Path(path).name
            dst.parent.mkdir(exist_ok=True)
            with dst.open('xb') as f:
                f.write(Path(path).read_bytes())
    if floor and s5 is None:
        raise RuntimeError('floor requested but S5 with_floor unavailable')
    s4 = _load('S4', 'experimental.py').experimental_msl(wave=True) if s4_wave else None
    apply(r, s4=s4, extra=extra, floor=s5)
    return plan_steps
