"""07/M2 R1 aggregate patch: sun-visibility certificate lookup, optional binding,
separate day / dusk switches, original hardware RT retained on every miss.

No top-level side effects. Two entry points:
  transform(src, mode='on', s4=None) -> str   MSL only, pure, no file names or state.
  apply(root: pathlib.Path, s4=None)           host + MSL for a D/work/ clone of src218.
Any anchor drift raises; nothing is written until every edit has been prepared.
"""
from pathlib import Path
import hashlib
import re

HERE = Path(__file__).resolve().parent
D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
SS07_GRID = Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render031/SS07/grid.rs')
MODES = ('off', 'split', 'day', 'dusk', 'both', 'on')
# Library -> compile-time period specialisation. daylight serves both Day and Dusk
# (use_daylight gain 1 / 0.24); clear_dusk is daylight with g.sun.w = 0.24f.
LIBS = {'hardware': 'both', 'daylight': 'both', 'clear_dusk': 'dusk',
        'nocturnal': 'off', 'night': 'off', 'apple': 'off', 'post': 'off'}
ORIG = ('    CityHit _e60 = city_query(p_24 + metal::float3(0.0, 0.12, 0.0), _e57.xyz, 1150.0, true, '
        'g, nativeScene, surfaceColors, _buffer_sizes);')
RET = ('    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d))) * '
       '(1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));')
SIZES = ', constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]'
DECL = 'device const uint* t07,\n    constant M2Control07& k07,\n    '
ENTRY = (', device const uint* t07 [[buffer(8)]]\n'
         ', constant M2Control07& k07 [[buffer(9)]]\n')


def one(s, x, y):
    n = s.count(x)
    if n != 1:
        raise RuntimeError(f'anchor count {n}: {x[:90]!r}')
    return s.replace(x, y)


def functions(src):
    """Top-level MSL function definitions as {name: (start, end, is_entry)}."""
    out = {}
    for m in re.finditer(r'^(fragment |vertex |kernel )?[A-Za-z_][\w:<>, ]*? ([A-Za-z_]\w*)\(\n', src, re.M):
        end = src.find('\n}\n', m.end())
        if end < 0:
            raise RuntimeError('unterminated ' + m.group(2))
        name = m.group(2)
        if name in out:
            raise RuntimeError('duplicate definition ' + name)
        out[name] = (m.start(), end + 3, bool(m.group(1)))
    return out


def callers(src, fns, target):
    """Transitive closure of definitions calling `target` (excluding itself)."""
    need, todo = {target}, [target]
    while todo:
        t = todo.pop()
        pat = re.compile(r'(?<![\w.])' + re.escape(t) + r'\(')
        for name, (a, b, _) in fns.items():
            if name in need:
                continue
            body = src[src.index('{', a):b]
            if pat.search(body):
                need.add(name)
                todo.append(name)
    return need


def snippet(mode, s4):
    s = (HERE / 'solar07.metal').read_text()
    gate = {'day': 'if (!day) return -1;', 'dusk': 'if (day) return -1;'}.get(mode, '')
    s = one(s, '/*M2_PERIOD*/', gate)
    if s4 is None:
        s = one(s, '    /*M2_S4*/\n', '')
    else:
        if 'inline int s4_lookup07(' not in s4 or '#define S4_LAYOUT07' not in s4:
            raise RuntimeError('S4 source lacks s4_lookup07 / S4_LAYOUT07')
        s = one(s, '/*M2_S4*/', 'if (k07.version == S4_LAYOUT07 && S4_LAYOUT07 != M2_LAYOUT_SS07) '
                'return s4_lookup07(t07, k07.words, k07.snapshot, o, ray);')
        s = s4.rstrip('\n') + '\n' + s
    return s


def transform(src, mode='on', s4=None):
    """mode: off (identity), split (bindings only, lookup never runs), day, dusk, both/on."""
    if mode not in MODES:
        raise ValueError(mode)
    if mode == 'off':
        return src
    if mode == 'on':
        mode = 'both'
    for bad in ('M2Control07', 't07', 'k07', '[[buffer(8)]]', '[[buffer(9)]]', 'm2_lookup07'):
        if bad in src:
            raise RuntimeError('already patched or slot taken: ' + bad)
    if src.count('float town_sun(\n') != 1 or src.count(ORIG) != 1 or src.count(RET) != 1:
        raise RuntimeError('town_sun anchors drifted')
    fns = functions(src)
    need = callers(src, fns, 'town_sun')
    entries = sorted(n for n in need if fns[n][2])
    if not entries:
        raise RuntimeError('no entry point reaches town_sun')
    # Edit definitions from the end so earlier offsets stay valid.
    s = src
    for name in sorted(need, key=lambda n: -fns[n][0]):
        a, b, entry = fns[name]
        text = s[a:b]
        head_end = text.index('{')
        head, body = text[:head_end], text[head_end:]
        for callee in need - {name}:
            if callee in fns and not fns[callee][2]:
                body = re.sub(r'(?<![\w.])' + re.escape(callee) + r'\(', callee + '(t07, k07, ', body)
        if entry:
            head = one(head, SIZES, ENTRY + SIZES)
        else:
            head = one(head, ' ' + name + '(\n    ', ' ' + name + '(\n    ' + DECL)
        if name == 'town_sun':
            if mode == 'split':
                test = ('    metal::float3 o07 = p_24 + metal::float3(0.0, 0.12, 0.0);\n'
                        '    const int c07 = (k07.flags & 0x80000000u) != 0u ? m2_lookup07(t07, k07, o07, _e57.xyz, g.optics.x) : -1;\n')
            else:
                test = ('    metal::float3 o07 = p_24 + metal::float3(0.0, 0.12, 0.0);\n'
                        '    const int c07 = m2_lookup07(t07, k07, o07, _e57.xyz, g.optics.x);\n')
            test += ('    if (c07 == 1) return 1.0;\n'
                     '    if (c07 == 2) ' + RET.strip().replace('_e60.d', '0.0f') + '\n')
            body = one(body, ORIG, test + ORIG.replace(
                'city_query(p_24 + metal::float3(0.0, 0.12, 0.0), ', 'city_query(o07, '))
        s = s[:a] + head + body + s[b:]
    # Snippet before the first definition that needs it (town_sun or an earlier caller).
    first = min(fns[n][0] for n in need)
    s = s[:first] + snippet('both' if mode == 'split' else mode, s4) + '\n' + s[first:]
    # Structural guarantees.
    if s.count('[[buffer(8)]]') != len(entries) or s.count('[[buffer(9)]]') != len(entries):
        raise RuntimeError('binding count mismatch')
    for key in ('tracer.intersect(', 'opaque.intersect(', 'intersection_query<triangle_data>',
                'accept_any_intersection(true)', 'city_query('):
        if s.count(key) != src.count(key):
            raise RuntimeError('ray query count changed: ' + key)
    if s.count('m2_lookup07(t07, k07, o07') != 1:
        raise RuntimeError('lookup not unique')
    return s


# ---------------------------------------------------------------------------
# Host side for an isolated dev copy (D/work/<clone>). Never the shared tree.

def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _a1_sources():
    """A1 MSL verified against the frozen manifest, by file name."""
    base = D / 'baseline' / 'A1'
    want = {}
    for line in (D / 'baseline' / 'A1.sha256').read_text().splitlines():
        if line.strip():
            h, name = line.split(None, 1)
            want[Path(name.strip().lstrip('*')).name] = h
    out = {}
    for lib in LIBS:
        p = base / f'{lib}.metal'
        if want.get(p.name) != _sha(p):
            raise RuntimeError('A1 manifest mismatch ' + p.name)
        out[lib] = p.read_text()
    return out


def grid_source():
    """SS07 View/raster verbatim + M2 table with per-period sections."""
    g = SS07_GRID.read_text()
    a = g.index('#[derive(Clone, Copy)]\nstruct View {')
    b = g.index('fn table(points:&[V], mode:&str)->Option<Vec<Bin>>{')
    core = g[a:b]
    return (HERE / 'solar07_grid.rs').read_text().replace('// @@SS07_VIEW@@\n', core)


def plan(root):
    """Return {path: new_text} for a clone; raises on any drift."""
    r = Path(root).resolve()
    if r.parent.parent != D / 'work' and r.parent != D / 'work':
        raise RuntimeError('apply only to D/work/ clones: ' + str(r))
    a = r / 'graphics/src/apple'
    for f in ('solar07.rs', 'solar07_core.rs', 'solar07_grid.rs', 'bench219/S07'):
        if (a / f).exists():
            raise RuntimeError('already applied: ' + f)
    files = {}
    # trace.rs: module, Slot field, table build from the AS point buffer, binding.
    t = (a / 'trace.rs').read_text()
    t = one(t, 'pub(super) struct Trace {\n    rays: Rays,',
            '#[path = "solar07_core.rs"]\npub(super) mod solar07_core;\n'
            '#[path = "solar07_grid.rs"]\nmod solar07_grid;\n'
            '#[path = "solar07.rs"]\npub(super) mod solar07;\n'
            'pub(super) struct Trace {\n    s07: solar07::Slot,\n    rays: Rays,')
    t = one(t, '        let rays = Rays::build_buffer(d, q, gate, points, total)?;',
            '        // 07/M2: same immutable point buffer and primitive order as the city AS,\n'
            '        // read before any GPU user exists. Failure leaves the original RT path.\n'
            '        let s07 = solar07::Slot::build(d, &points, total);\n'
            '        let rays = Rays::build_buffer(d, q, gate, points, total)?;')
    t = one(t, '        Ok(Trace {\n            rays,', '        Ok(Trace {\n            s07,\n            rays,')
    t = one(t, '    pub fn triangles(&self) -> usize {',
            '    /// 07/M2: slots 8/9, only when an 07 library may be bound.\n'
            '    pub(super) fn bind_s07(&self, enc: &RenderCommandEncoderRef) {\n'
            '        self.s07.bind(enc);\n'
            '    }\n'
            '    pub(super) fn s07(&self) -> &solar07::Slot {\n'
            '        &self.s07\n'
            '    }\n'
            '    pub fn triangles(&self) -> usize {')
    files[a / 'trace.rs'] = t
    # scene.rs: bind regardless of the optics filter so declared slots are never unbound.
    s = (a / 'scene.rs').read_text()
    s = one(s, '        let mut sizes = [self.block_count as u32 * 16, 0, 0];\n',
            '        let mut sizes = [self.block_count as u32 * 16, 0, 0];\n'
            '        if let Some((_, accel)) = self.rt.as_ref() {\n'
            '            accel.bind_s07(e);\n'
            '        }\n')
    s = one(s, '        let raster = Programs::new(d, false)?;\n',
            '        let raster = Programs::new(d, false)?;\n'
            '        super::trace::solar07::loader_mask(trace.as_ref().map_or(0, |t| t.s07().mask()));\n')
    files[a / 'scene.rs'] = s
    # pipeline.rs: choose the 07 variant per library only when enabled and a table exists.
    p = (a / 'pipeline.rs').read_text()
    for lib, expr in (
            ('hardware', 'if super::lab218::arm().terrain() { include_str!("bench218/hardware.metal") } else { include_str!(concat!(env!("OUT_DIR"), "/hardware.metal")) }'),
            ('clear_dusk', 'Self::compile(d, true, if super::lab218::arm().terrain() { include_str!("bench218/clear_dusk.metal") } else { include_str!(concat!(env!("OUT_DIR"), "/clear_dusk.metal")) })'),
            ('daylight', 'Self::compile(d, true, if super::lab218::arm().terrain() { include_str!("bench218/daylight.metal") } else { include_str!(concat!(env!("OUT_DIR"), "/daylight.metal")) })')):
        if lib == 'hardware':
            new = ('if super::lab218::arm().terrain() { include_str!("bench218/hardware.metal") } else { '
                   'super::trace::solar07::pick(super::trace::solar07::Lib::Hardware, '
                   'include_str!("bench219/S07/hardware.metal"), include_str!(concat!(env!("OUT_DIR"), "/hardware.metal"))) }')
            p = one(p, expr, new)
        else:
            enum = 'ClearDusk' if lib == 'clear_dusk' else 'Daylight'
            p = one(p, expr, 'Self::compile_s07(d, super::trace::solar07::Lib::' + enum + ', '
                    'if super::lab218::arm().terrain() { include_str!("bench218/' + lib + '.metal") } else { '
                    'super::trace::solar07::pick(super::trace::solar07::Lib::' + enum + ', '
                    'include_str!("bench219/S07/' + lib + '.metal"), include_str!(concat!(env!("OUT_DIR"), "/' + lib + '.metal"))) }, '
                    'include_str!(concat!(env!("OUT_DIR"), "/' + lib + '.metal")))')
    p = one(p, '        Self::compile(d, rt, src)\n    }\n',
            '        let original = if rt && !super::lab218::arm().terrain() { include_str!(concat!(env!("OUT_DIR"), "/hardware.metal")) } else { src };\n'
            '        Self::compile(d, rt, src).or_else(|e| {\n'
            '            if std::ptr::eq(src, original) { return Err(e); }\n'
            '            super::trace::solar07::compile_failed(super::trace::solar07::Lib::Hardware, &e);\n'
            '            Self::compile(d, rt, original)\n'
            '        })\n    }\n'
            '    /// 07/M2: an 07 variant that fails to compile falls back to the original library.\n'
            '    fn compile_s07(d: &DeviceRef, lib: super::trace::solar07::Lib, src: &\'static str, original: &\'static str) -> Result<Self, String> {\n'
            '        Self::compile(d, true, src).or_else(|e| {\n'
            '            if std::ptr::eq(src, original) { return Err(e); }\n'
            '            super::trace::solar07::compile_failed(lib, &e);\n'
            '            Self::compile(d, true, original)\n'
            '        })\n    }\n')
    files[a / 'pipeline.rs'] = p
    # mod.rs: parse the switch once, next to the existing lab218 selection.
    m = (a / 'mod.rs').read_text()
    m = one(m, '        lab218::init(&args, trial.is_some());\n',
            '        lab218::init(&args, trial.is_some());\n'
            '        trace::solar07::init(&args, lab218::arm() == lab218::Arm::A);\n')
    files[a / 'mod.rs'] = m
    # New files.
    files[a / 'solar07.rs'] = (HERE / 'solar07.rs').read_text()
    files[a / 'solar07_core.rs'] = (HERE / 'solar07_core.rs').read_text()
    files[a / 'solar07_grid.rs'] = grid_source()
    return files


def variants(s4=None):
    src = _a1_sources()
    return {lib: transform(src[lib], mode, s4) for lib, mode in LIBS.items() if mode != 'off'}


def apply(root, s4=None):
    """Patch a D/work/ clone of src218. s4: optional text of S4 lookup07.metal."""
    root = Path(root)
    files = plan(root)
    out = root / 'graphics/src/apple/bench219/S07'
    msl = {out / f'{lib}.metal': text for lib, text in variants(s4).items()}
    out.mkdir(parents=True)
    for p, v in {**files, **msl}.items():
        p.write_text(v)
    return sorted(str(p.relative_to(root)) for p in {**files, **msl})
