"""07/M2 R3msl aggregate patch (dev copy only). Binds the P1 two-level table
(DIR slot 8, POOL slot 9) and the host control block (slot 10) per
jobs/07/binding.md, adds separate day / dusk switches and keeps the original
hardware RT on every miss. Not for the public package. Static source: not
executed in this round.

R3msl = R3 plus the MSL public rules (reviews/R2/MSL/decision.md, M4/JM R2)
adapted to the 07 variants M2 generates:
  * word boundaries and comment / string protection for every search and edit;
  * entry signatures: the frozen set of 10 fragments, slots 8/9/10 appended
    strictly after the original last binding (buffer(20)); helpers get the
    three parameters first (WARN class);
  * period chain exact: daylight == period(hardware), clear_dusk ==
    clear(daylight), mirrored from src218 native_shaders.rs; nocturnal / night
    untouched (A, no direct sun); clear_dusk therefore uses 'both';
  * derivatives, discard, night predicates, coplanar ordering, ray kernels:
    every function outside the changed set byte-identical, token counts kept;
  * split = pure interface (slots + unused glue, town_sun body unchanged);
  * every emitted library frozen in bench219/S07/manifest.json (sha256), and
    verify(root) re-checks before packaging.

No top-level side effects.
  transform(src, mode='on', s4=None) -> str  MSL only. Pure: no file names, no state.
  apply(root, s4=None, extra=True, work=None, post=None) -> list
  verify(root) -> dict                        manifest re-check (read only)
  assemble(root, src=None, floor=False, outline_fence=False, s4_wave=False,
           s4_coalesce=False) -> list
      C02 P1 S1 S2 S3 S4 S5 S6 P2 then M2, all from ONE source tree.
Any anchor drift raises before anything is written.
"""
from pathlib import Path
import hashlib
import json
import re

HERE = Path(__file__).resolve().parent
D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
MODES = ('off', 'split', 'day', 'dusk', 'both', 'on')
# Library -> compile-time period specialisation. All three 07 libraries use
# 'both' so the period chain is exact; day / dusk are separated at run time by
# k07.flags. nocturnal / night never reach the lookup (no direct sun) and stay A.
LIBS = {'hardware': 'both', 'daylight': 'both', 'clear_dusk': 'both',
        'nocturnal': 'off', 'night': 'off', 'apple': 'off', 'post': 'off'}
S07_LIBS = ('hardware', 'daylight', 'clear_dusk')
# Frozen signature set (M1 rule "签名"): exactly these definitions change.
ENTRIES = frozenset({'air_fs', 'facade_clip_fs', 'facade_fs', 'land_fs', 'mirror_land_fs',
                     'sea_fs', 'skin_fs', 'terrain_fs', 'traffic_fs', 'tree_fs'})
HELPERS = frozenset({'landscape', 'town_sun'})
BINDINGS = ('buffer(8)', 'buffer(9)', 'buffer(10)')
# src218 native_shaders.rs clear dusk freeze: field, value, count in daylight.
CLEAR = (('g.sun.w', '0.24f', 35), ('g.climate.x', '0.0f', 40), ('g.atmosphere.x', '0.0f', 7))
DERIV = ('dfdx', 'dfdy', 'fwidth', 'calculate_clamped_lod', 'calculate_unclamped_lod',
         'quad_', 'simd_', '.sample(', 'sample_compare', 'discard_fragment')
# Never allowed in M2-owned glue (town block + m2_lookup07).
GLUE_FORBID = DERIV + ('0.24f', 'g.sun.w', 'g.climate.x', 'g.atmosphere.x', 'opaque.intersect',
                       'intersection_query', 'tracer.intersect', '[&', '[=', 'return ;')
KEEP = ('tracer.intersect(', 'opaque.intersect(', 'intersection_query<triangle_data>',
        'accept_any_intersection(true)', 'city_query(', 'nativeHit(', 'nativeAny(', 'town_sun(',
        'distance == closest && candidate < index', 'query.reset(', 'forced_opacity::non_opaque')
ORIG = ('    CityHit _e60 = city_query(p_24 + metal::float3(0.0, 0.12, 0.0), _e57.xyz, 1150.0, true, '
        'g, nativeScene, surfaceColors, _buffer_sizes);')
RET = ('    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d))) * '
       '(1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));')
SIZES = ', constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]\n'
ARGS = 'dir07, pool07, k07, '
DECL = 'device const uint* dir07,\n    device const uint* pool07,\n    constant M2Control07& k07,\n    '
ENTRY = (', device const uint* dir07 [[buffer(8)]]\n'
         ', device const uint* pool07 [[buffer(9)]]\n'
         ', constant M2Control07& k07 [[buffer(10)]]\n')
TAKEN = ('M2Control07', 'dir07', 'pool07', 'k07', 'm2_lookup07', 'o07', 'c07',
         '[[buffer(8)]]', '[[buffer(9)]]', '[[buffer(10)]]')
# Names that would collide at file scope when S4's fragment is spliced in.
TAKEN_GLOBAL = ('M2Control07', 'm2_lookup07', 'dir07', 'pool07', 'k07',
                '[[buffer(8)]]', '[[buffer(9)]]', '[[buffer(10)]]')
REQUIRED = ('layout.rs', 'upper.rs', 'lower.rs', 'index.rs', 'dirty.rs', 'upload.rs')
OPTIONAL = ()
# Single frozen sibling tree per assembly (N07-R2-05); see SRC / _source.
# Sibling tree: the frozen R3 round (all nine owners); M2 itself is HERE.
SRC = HERE.parent if (HERE.parent / 'C02').is_dir() else D / 'jobs/07/R3'
ORDER = ('C02', 'P1', 'S1', 'S2', 'S3', 'S4', 'S5', 'S6', 'P2')
STAGE = {'P1': ('layout.rs', 'layout219.metal'), 'P2': ('upload.rs',)}

_COMMENT = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"', re.S)


def mask(src):
    """Comments and string literals blanked (newlines kept, same length)."""
    return _COMMENT.sub(lambda m: re.sub(r'[^\n]', ' ', m.group(0)), src)


def ident(name):
    """Word-boundary pattern: not preceded by an identifier char or '.'."""
    return r'(?<![\w.])' + re.escape(name) + r'(?!\w)'


def taken(text, name):
    if name.startswith('[['):
        return name in mask(text)
    return re.search(ident(name), mask(text)) is not None


def one(s, x, y):
    """Replace the single occurrence of x that lies in code (comments ignored)."""
    m = mask(s)
    hits = [i for i in _finds(s, x) if m[i:i + len(x)] == x]
    if len(hits) != 1:
        raise RuntimeError(f'anchor count {len(hits)}: {x[:100]!r}')
    i = hits[0]
    return s[:i] + y + s[i + len(x):]


def rust_one(s, x, y):
    """Host (Rust) anchors contain string literals (include_str!("…")), so they are
    matched as plain text, exactly once in the whole file, as in R1–R3."""
    if s.count(x) != 1:
        raise RuntimeError(f'anchor count {s.count(x)}: {x[:100]!r}')
    return s.replace(x, y)


def placeholder(s, x, y):
    """Template placeholders are comments by design: plain, exactly-once replace."""
    if s.count(x) != 1:
        raise RuntimeError(f'placeholder count {s.count(x)}: {x!r}')
    return s.replace(x, y)


def _finds(s, x):
    i = s.find(x)
    while i >= 0:
        yield i
        i = s.find(x, i + 1)


def count(s, x, m=None):
    """Occurrences of x in code only (pass m = mask(s) to avoid re-masking)."""
    m = mask(s) if m is None else m
    return sum(1 for i in _finds(s, x) if m[i:i + len(x)] == x)


def functions(src):
    """Top-level MSL definitions written by naga: '<type> name(\\n ... \\n}\\n', in code."""
    m = mask(src)
    out = {}
    for d in re.finditer(r'^(fragment |vertex |kernel )?[A-Za-z_][\w:<>, ]*? ([A-Za-z_]\w*)\(\n', m, re.M):
        end = m.find('\n}\n', d.end())
        if end < 0:
            raise RuntimeError('unterminated ' + d.group(2))
        if d.group(2) in out:
            raise RuntimeError('duplicate definition ' + d.group(2))
        out[d.group(2)] = (d.start(), end + 3, bool(d.group(1)))
    return out


def callers(src, fns, target):
    """target plus every definition reaching it through calls (code only)."""
    m = mask(src)
    need, todo = {target}, [target]
    while todo:
        t = todo.pop()
        pat = re.compile(ident(t) + r'\(')
        for name, (a, b, _) in fns.items():
            if name not in need and pat.search(m[m.index('{', a):b]):
                need.add(name)
                todo.append(name)
    return need


def add_args(body, callees):
    """Prefix the three 07 arguments to every code call of the helper callees."""
    if not callees:
        return body
    pat = re.compile(r'(?<![\w.])(?:' + '|'.join(map(re.escape, sorted(callees))) + r')\(')
    out, last = [], 0
    for x in pat.finditer(mask(body)):
        out += [body[last:x.end()], ARGS]
        last = x.end()
    return ''.join(out) + body[last:]


def glue_text(mode):
    s = (HERE / 'm2_219.metal').read_text()
    s = placeholder(s, '/*M2_PERIOD*/', {'day': 'if (!day) return -1;', 'dusk': 'if (day) return -1;'}.get(mode, ''))
    return placeholder(s, '/*M2_READ*/', 'return -1;' if mode == 'split' else
                       'return sun219_checked(dir07, pool07, o, ray, k07.frame);')


def snippet(mode, s4):
    s = glue_text(mode)
    if mode == 'split':
        return s
    if s4 is None or 'inline int sun219_checked(' not in s4 or 'inline int sun219(' not in s4:
        raise RuntimeError('mode needs S4 sun219.metal with sun219_checked')
    for bad in TAKEN_GLOBAL:
        if taken(s4, bad):
            raise RuntimeError('S4 source collides with M2 name ' + bad)
    for field, _, _ in CLEAR:
        if field in s4:
            raise RuntimeError('S4 source reads a period-frozen uniform: ' + field)
    if 'discard_fragment' in mask(s4):
        raise RuntimeError('S4 source discards')
    return s4.rstrip('\n') + '\n' + s


def town_block():
    """Replacement for the single city_query line. LIT feeds the exact miss value
    (limit 1150.0), DARK the ray minimum 0.58 (< 966, smoothstep is exactly 0),
    into the UNCHANGED original return expression, so every path evaluates the
    same runtime arithmetic. o07 is the original argument expression, once.
    No early return: derivative and EXIT classes of town_sun are unchanged.
    The call and the city_query line are S5 anchors and must stay verbatim."""
    return ('    metal::float3 o07 = p_24 + metal::float3(0.0, 0.12, 0.0);\n'
            '    const int c07 = m2_lookup07(dir07, pool07, k07, o07, _e57.xyz, _e57.w, g.optics.x);\n'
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
    if count(src, 'float town_sun(\n') != 1 or count(src, ORIG) != 1 or count(src, RET) != 1:
        raise RuntimeError('town_sun anchors drifted')
    glue = snippet(mode, s4)
    fns = functions(src)
    need = callers(src, fns, 'town_sun')
    entries = {n for n in need if fns[n][2]}
    if entries != ENTRIES or need - entries != HELPERS:
        raise RuntimeError(f'changed definition set drifted: {sorted(need)}')
    s = src
    for name in sorted(need, key=lambda n: -fns[n][0]):  # back to front, offsets stay valid
        a, b, entry = fns[name]
        text = s[a:b]
        cut = mask(text).index('{')
        head, body = text[:cut], add_args(text[cut:], HELPERS - {name})
        if entry:
            # Appended after the last original binding (M1 --allow-bind rule).
            head = one(head, SIZES, SIZES + ENTRY)
        else:
            head = one(head, ' ' + name + '(\n    ', ' ' + name + '(\n    ' + DECL)
        if name == 'town_sun' and mode != 'split':
            body = one(body, ORIG, town_block())
        s = s[:a] + head + body + s[b:]
    first = min(fns[n][0] for n in need)
    s = s[:first] + glue + '\n' + s[first:]
    rules(src, s, mode, s4)
    return s


def rules(src, out, mode, s4):
    """M1 public rules restricted to what M2 changes. Raises on any breach."""
    extra = '' if mode == 'split' else (s4 or '')
    ms, mo, mx = mask(src), mask(out), mask(extra)
    for slot in BINDINGS:
        if count(out, f'[[{slot}]]', mo) != len(ENTRIES):
            raise RuntimeError('binding count mismatch ' + slot)
    for key in KEEP + DERIV:
        if count(out, key, mo) - count(extra, key, mx) != count(src, key, ms):
            raise RuntimeError('token count changed: ' + key)
    for field, value, _ in CLEAR:
        if count(out, field, mo) != count(src, field, ms) or \
                count(out, value, mo) - count(extra, value, mx) != count(src, value, ms):
            raise RuntimeError('period uniform or frozen literal count changed: ' + field)
    glue = glue_text(mode) + ('' if mode == 'split' else town_block())
    for bad in GLUE_FORBID:
        if bad in mask(glue):
            raise RuntimeError('M2 glue contains forbidden token ' + bad)
    old, new = functions(src), functions(out)
    for name, (a, b, _) in old.items():
        if name in ENTRIES or name in HELPERS:
            continue
        if name not in new or out[new[name][0]:new[name][1]] != src[a:b]:
            raise RuntimeError('unchanged function differs: ' + name)
    for name in ENTRIES | HELPERS:
        a, b, _ = old[name]
        x, y, _ = new[name]
        for tok in tuple(f for f, _, _ in CLEAR) + DERIV:
            if count(out[x:y], tok, mo[x:y]) != count(src[a:b], tok, ms[a:b]):
                raise RuntimeError(f'per-function uniform / derivative / discard count changed: {name} {tok}')
    if mode == 'split':
        if count(out, 'm2_lookup07(', mo) != 1 or count(out, ORIG, mo) != 1:
            raise RuntimeError('split must leave town_sun computation unchanged')
    elif count(out, 'm2_lookup07(dir07, pool07, k07, o07', mo) != 1 or count(out, town_block(), mo) != 1:
        raise RuntimeError('lookup not unique')


# ---------------------------------------------------------------------------
# Period chain, mirrored from src218 graphics/native_shaders.rs (period_library
# and the clear dusk freeze). Used only to CHECK generated variants: derived
# text is never shipped (decision: derivation allowed only if reproduced exactly).

def period(msl, night=False):
    if not night:
        marker = '\nbool no_direct_sun(\n'
        if msl.count(marker) != 1:
            raise RuntimeError('period chain: no_direct_sun marker')
        i = msl.find(marker)
        start = i + msl[i:].find(') {\n') + 4
        end = start + msl[start:].find('\n}\n')
        if msl[start:end] != '    float _e3 = g.sun.w;\n    return _e3 <= 0.0;':
            raise RuntimeError('period chain: no_direct_sun body')
        msl = msl[:start] + '    return false;' + msl[end:]
    for name in ('at_night', 'period_has'):
        marker = f'\nbool {name}(\n'
        if msl.count(marker) != 1:
            raise RuntimeError('period chain: ' + name)
        i = msl.find(marker)
        start = i + msl[i:].find(') {\n') + 4
        end = start + msl[start:].find('\n}\n')
        body = msl[start:end]
        want = 'g.sun.w' if name == 'at_night' else 'g.canopy_origin.w'
        if 'return ' not in body or '{' in body or '}' in body or want not in body:
            raise RuntimeError('period chain body: ' + name)
        msl = msl[:start] + ('    return true;' if night and name == 'at_night' else '    return false;') + msl[end:]
    return msl


def clear(day):
    for field, value, n in CLEAR:
        if day.count(field) != n:
            raise RuntimeError(f'clear chain: {field} count {day.count(field)} != {n}')
        for i in _finds(day, field):
            before = day[i - 1] if i else ' '
            after = day[i + len(field)] if i + len(field) < len(day) else ' '
            if before.isalnum() or before in '_.' or after.isalnum() or after == '_':
                raise RuntimeError('clear chain: word boundary at ' + field)
        day = day.replace(field, value)
    return day


def chain(texts):
    """daylight == period(hardware) and clear_dusk == clear(daylight), exact."""
    if period(texts['hardware']) != texts['daylight']:
        raise RuntimeError('chain: daylight != period(hardware)')
    if clear(texts['daylight']) != texts['clear_dusk']:
        raise RuntimeError('chain: clear_dusk != clear(daylight)')


# ---------------------------------------------------------------------------
# Dev copy wiring. Only D/work/<clone>; never the shared tree or public package.

def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _sha_text(t):
    return hashlib.sha256(t.encode()).hexdigest()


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
    chain(out)  # the A1 precondition the 07 chain relies on
    return out


def variants(s4, mode_override=None, post=None):
    src = a1_sources()
    v = {lib: transform(src[lib], mode_override or LIBS[lib], s4) for lib in S07_LIBS}
    if post:
        v = {lib: post(t) for lib, t in v.items()}
    if (mode_override or 'both') in ('both', 'on', 'split'):
        chain(v)
    return v


def split_variants():
    v = variants(None, 'split')
    return v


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
    t = rust_one(t, 'pub(super) struct Trace {\n    rays: Rays,',
            'pub(super) struct Trace {\n    // 07/M2: DIR/POOL pair built from this AS input, same generation.\n'
            '    s07: super::solar219::Slot,\n    rays: Rays,')
    t = rust_one(t, '        let rays = Rays::build_buffer(d, q, gate, points, total)?;',
            '        // 07/M2: same immutable points and primitive order as the city AS, read\n'
            '        // before any GPU user. Any failure leaves no pair and the original RT.\n'
            '        let s07 = super::solar219::Slot::build(d, &points, total);\n'
            '        let rays = Rays::build_buffer(d, q, gate, points, total)?;')
    t = rust_one(t, '        Ok(Trace {\n            rays,', '        Ok(Trace {\n            s07,\n            rays,')
    t = rust_one(t, '    pub fn triangles(&self) -> usize {',
            '    /// 07/M2: freeze this command buffer\'s selection once, before any pass.\n'
            '    pub(super) fn s07_begin(&self, sun: &[f32; 4], optics: f32, cmd: &metal::CommandBufferRef) {\n'
            '        self.s07.begin(sun, optics, cmd);\n    }\n'
            '    /// 07/M2 slots 8/9/10: the frozen selection, bound with the AS by every pass.\n'
            '    pub(super) fn bind_s07(&self, enc: &RenderCommandEncoderRef) {\n'
            '        self.s07.bind(enc);\n    }\n'
            '    /// 07/M2: the command buffer will never be committed (no drawable).\n'
            '    pub(super) fn s07_abandon(&self, cmd: &metal::CommandBufferRef) {\n'
            '        self.s07.abandon(cmd);\n    }\n'
            '    pub(super) fn s07_mask(&self) -> u32 {\n        self.s07.mask()\n    }\n'
            '    pub fn triangles(&self) -> usize {')
    files[a / 'trace.rs'] = t
    s = (a / 'scene.rs').read_text()
    # Outside the optics filter: a declared slot is never left unbound. The
    # value is the one frozen by s07_begin for this command buffer (N07-R2-08).
    s = rust_one(s, '        let mut sizes = [self.block_count as u32 * 16, 0, 0];\n',
            '        let mut sizes = [self.block_count as u32 * 16, 0, 0];\n'
            '        if let Some((_, accel)) = self.rt.as_ref() {\n'
            '            accel.bind_s07(e);\n        }\n')
    # One selection per command buffer, after `u` is final, before the first pass.
    s = rust_one(s, '        u.canopy_origin[0] = self.block_count as f32;\n'
               '        let specialized = self.daylight.is_some() && use_daylight(',
            '        u.canopy_origin[0] = self.block_count as f32;\n'
            '        if let Some((_, accel)) = self.rt.as_ref() {\n'
            '            accel.s07_begin(&u.sun, u.optics[0], cmd);\n'
            '        }\n'
            '        let specialized = self.daylight.is_some() && use_daylight(')
    s = rust_one(s, '    pub fn cancel_uploads(&mut self, cmd: &CommandBufferRef) {\n',
            '    /// 07/M2: release this command buffer\'s frame selection (never committed).\n'
            '    pub fn s07_abandon(&self, cmd: &CommandBufferRef) {\n'
            '        if let Some((_, accel)) = self.rt.as_ref() {\n'
            '            accel.s07_abandon(cmd);\n'
            '        }\n'
            '    }\n'
            '    pub fn cancel_uploads(&mut self, cmd: &CommandBufferRef) {\n')
    s = rust_one(s, '        let raster = Programs::new(d, false)?;\n',
            '        let _s07_loader = super::solar219::LoaderMask::set(trace.as_ref().map_or(0, |t| t.s07_mask()));\n'
            '        let raster = Programs::new(d, false)?;\n')
    files[a / 'scene.rs'] = s
    rr = (a / 'render.rs').read_text()
    rr = rust_one(rr, '                scene.cancel_uploads(cmd);\n                scene.invalidate_shadows();\n',
             '                scene.cancel_uploads(cmd);\n                scene.s07_abandon(cmd);\n'
             '                scene.invalidate_shadows();\n')
    files[a / 'render.rs'] = rr
    p = (a / 'pipeline.rs').read_text()
    hw = 'include_str!(concat!(env!("OUT_DIR"), "/hardware.metal"))'
    p = rust_one(p, 'if super::lab218::arm().terrain() { include_str!("bench218/hardware.metal") } else { ' + hw + ' }',
            'if super::lab218::arm().terrain() { include_str!("bench218/hardware.metal") } else { '
            'super::solar219::pick(super::solar219::Lib::Hardware, include_str!("bench219/S07/hardware.metal"), '
            'include_str!("bench219/S07/split/hardware.metal"), ' + hw + ') }')
    for lib, enum in (('clear_dusk', 'ClearDusk'), ('daylight', 'Daylight')):
        orig = f'include_str!(concat!(env!("OUT_DIR"), "/{lib}.metal"))'
        p = rust_one(p, f'Self::compile(d, true, if super::lab218::arm().terrain() {{ include_str!("bench218/{lib}.metal") }} else {{ {orig} }})',
                f'Self::compile_s07(d, true, super::solar219::Lib::{enum}, if super::lab218::arm().terrain() '
                f'{{ include_str!("bench218/{lib}.metal") }} else {{ super::solar219::pick(super::solar219::Lib::{enum}, '
                f'include_str!("bench219/S07/{lib}.metal"), include_str!("bench219/S07/split/{lib}.metal"), {orig}) }}, {orig})')
    p = rust_one(p, '        Self::compile(d, rt, src)\n    }\n',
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
    m = rust_one(m, '\nmod trace;\n', '\nmod solar219;\nmod trace;\n')
    m = rust_one(m, '        lab218::init(&args, trial.is_some());\n',
            '        lab218::init(&args, trial.is_some());\n'
            '        solar219::init(&args, lab218::arm() == lab218::Arm::A);\n')
    files[a / 'mod.rs'] = m
    files[solar / 'mod.rs'] = module_rs(solar, extra)
    files[solar / 'm2.rs'] = (HERE / 'm2.rs').read_text()
    files[solar / 'm2core.rs'] = (HERE / 'm2core.rs').read_text()
    return files




def apply(root, s4=None, extra=True, work=None, post=None, post_name=None):
    """work: test-only override of the allowed parent (default D/work).
    post: optional callable applied to the on variants only (never split /
    off / night); assemble() passes S5 `with_floor(…, enabled, outline_fence)`.
    Every emitted library is frozen in bench219/S07/manifest.json."""
    root = Path(root)
    files = plan(root, extra, work)
    a = Path(root).resolve() / 'graphics/src/apple'
    if s4 is None:
        s4 = (a / 'solar219/sun219.metal').read_text()
    out = a / 'bench219/S07'
    on = variants(s4, post=post)
    split = split_variants()
    msl = {out / f'{lib}.metal': text for lib, text in on.items()}
    msl.update({out / 'split' / f'{lib}.metal': text for lib, text in split.items()})
    src = a1_sources()
    manifest = {
        'job': '07/M2 R3msl',
        'note': 'dev copy only; not the public package',
        'a1_sha256': {lib: _sha_text(src[lib]) for lib in S07_LIBS},
        's4_sha256': _sha_text(s4),
        'post': post_name,
        'm2_sha256': {f: _sha(HERE / f) for f in ('patch.py', 'm2_219.metal', 'm2.rs', 'm2core.rs')},
        'allow_bind': list(BINDINGS),
        'allow_missing': ['nocturnal', 'night'],
        'entries': sorted(ENTRIES),
        'helpers': sorted(HELPERS),
        'chain': 'daylight == period(hardware), clear_dusk == clear(daylight) (checked)',
        'libraries': {str(p.relative_to(a)): _sha_text(t) for p, t in sorted(msl.items())},
        'm1_check': [
            'python3 -B <M1>/msl219.py check <D>/baseline/A1 <clone>/graphics/src/apple/bench219/S07 on '
            '--allow-bind buffer(8) --allow-bind buffer(9) --allow-bind buffer(10) '
            '--allow-missing nocturnal --allow-missing night',
            'python3 -B <M1>/msl219.py check <D>/baseline/A1 <clone>/graphics/src/apple/bench219/S07/split split '
            '--allow-bind buffer(8) --allow-bind buffer(9) --allow-bind buffer(10) '
            '--allow-missing nocturnal --allow-missing night',
        ],
    }
    (out / 'split').mkdir(parents=True)
    for p, v in {**files, **msl}.items():
        p.write_text(v)
    mf = out / 'manifest.json'
    mf.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n')
    return sorted(str(p.relative_to(Path(root).resolve())) for p in [*files, *msl, mf])


def verify(root):
    """Read-only re-check before packaging: every library in the manifest has the
    frozen sha256, no unlisted .metal exists, and the chain still holds."""
    a = Path(root).resolve() / 'graphics/src/apple'
    out = a / 'bench219/S07'
    m = json.loads((out / 'manifest.json').read_text())
    listed = set(m['libraries'])
    present = {str(p.relative_to(a)) for p in out.rglob('*.metal')}
    if listed != present:
        raise RuntimeError(f'unlisted or missing libraries: {sorted(listed ^ present)}')
    for rel, digest in m['libraries'].items():
        if _sha(a / rel) != digest:
            raise RuntimeError('frozen sha256 mismatch: ' + rel)
    for sub in ('', 'split/'):
        chain({lib: (out / f'{sub}{lib}.metal').read_text() for lib in S07_LIBS})
    return m


def _source(src):
    """The one tree all nine sibling owners come from. M2 is always this
    directory; a different M2 inside `src` is superseded and recorded by
    steps(), never imported (R3msl is an M2-only revision of R3)."""
    s = Path(src or SRC).resolve()
    if not all((s / who).is_dir() for who in ORDER):
        raise RuntimeError(f'sibling tree incomplete: {s}')
    return s


def _load(who, name='patch.py', src=None):
    """Import an owner's script from the same tree without writing bytecode."""
    import importlib.util
    import sys
    path = _source(src) / who / name
    spec = importlib.util.spec_from_file_location(f's07_{who.lower()}_{Path(name).stem}', path)
    mod = importlib.util.module_from_spec(spec)
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = old
    return mod


def steps(src=None):
    """What assemble() will do, with fingerprints, before touching anything."""
    s = _source(src)
    out = []
    for who in ORDER:
        p = s / who / 'patch.py'
        if p.is_file():
            out.append((who, 'apply', str(p), _sha(p)))
        elif who in STAGE:
            for f in STAGE[who]:
                staged = s / who / f
                if staged.is_file():
                    out.append((who, 'stage', str(staged), _sha(staged)))
                elif f.endswith('.rs'):
                    raise RuntimeError(f'{who} has neither patch.py nor {f}')
        else:
            raise RuntimeError(f'{who} has no patch.py in {s}')
    for f in ('patch.py', 'm2.rs', 'm2core.rs', 'm2_219.metal'):
        out.append(('M2', 'apply' if f == 'patch.py' else 'source', str(HERE / f), _sha(HERE / f)))
    old = s / 'M2' / 'patch.py'
    if old.is_file() and old.resolve() != (HERE / 'patch.py'):
        out.append(('M2', 'superseded', str(old), _sha(old)))
    return out


def assemble(root, src=None, floor=False, outline_fence=False, s4_wave=False, s4_coalesce=False, extra=True):
    """Build the 07 dev copy on a clean D/work clone of src218 (any depth):
    every owner's apply in ORDER from the same tree, then M2. Independent,
    default-off source switches (runtime switches are --solar07-*):
      floor          S5 with_floor allMin path (needs --solar07-columns near)
      outline_fence  S5 noinline split of lookup and residual RT (JM-R2-01)
      s4_wave        S4 experimental_msl(wave=True)          } mutually
      s4_coalesce    S4 msl(coalesce=True)  (J07-R2-02)       } exclusive
    Returns the step list with fingerprints."""
    if s4_wave and s4_coalesce:
        raise RuntimeError('s4_wave and s4_coalesce are mutually exclusive')
    r = Path(root).resolve()
    if (D / 'work').resolve() not in r.parents:
        raise RuntimeError('assemble only into a clone below D/work: ' + str(r))
    plan_steps = steps(src)
    s5 = None
    for who, action, path, digest in plan_steps:
        if _sha(path) != digest:
            raise RuntimeError(f'{who} changed during assembly: {path}')
        if who == 'M2':
            continue
        if action == 'apply':
            mod = _load(who, src=src)
            mod.apply(r)
            if who == 'S5':
                s5 = mod
        else:
            dst = r / 'graphics/src/apple/solar219' / Path(path).name
            dst.parent.mkdir(exist_ok=True)
            with dst.open('xb') as f:
                f.write(Path(path).read_bytes())
    post = None
    if floor or outline_fence:
        if s5 is None or not hasattr(s5, 'with_floor'):
            raise RuntimeError('S5 with_floor unavailable')
        post = lambda text: s5.with_floor(text, enabled=floor, outline_fence=outline_fence)  # noqa: E731
    if s4_wave:
        s4 = _load('S4', 'experimental.py', src).experimental_msl(wave=True)
    elif s4_coalesce:
        s4 = _load('S4', src=src).msl(coalesce=True)
    else:
        s4 = None
    name = {'floor': floor, 'outline_fence': outline_fence, 's4_wave': s4_wave, 's4_coalesce': s4_coalesce}
    apply(r, s4=s4, extra=extra, post=post, post_name=name)
    return plan_steps
