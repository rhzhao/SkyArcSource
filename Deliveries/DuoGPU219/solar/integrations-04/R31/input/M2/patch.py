"""07/M2 R31 aggregate patch (dev copy only). Binds the P1 two-level table
(DIR slot 8, POOL slot 9) and the host control block (slot 10) per
jobs/07/binding.md, adds separate day / dusk switches and keeps the original
hardware RT on every miss. Not for the public package. Static source: not
executed in this round.

R14 = R13 plus: pins(src) pins every file the assembly reads by DIRECT path
<src>/<owner>/<name> (S4 seven metal fragments, S5 residual07/enumerate07, P1
layout219.metal, S2 sources.sha256, every patch.py, M2 rust + bridge) before
preflight, rechecked before writing; a failure after the first write
restores the original copy (host files byte for byte, solar219/ removed).

R13 = R12 plus: one drop path for C02 NoCommit and "no drawable" at the shared
`let Some(drawable)` line, using the target's own no-drawable branch (218 /
dev221c V3, trial, map skip); the separate pre-acquire NoCommit block is gone.
Host contract unchanged otherwise (d, work, src by name to all nine owners).

R12 = R11 plus: target(root) binds the six host files to one complete frozen
baseline (BASELINES: D/baseline/src218 = plain218, D/packages/dev221c/proof/src
= c03r3; no mix); d= explicit frozen D; work, src (common input root) and d
passed by name to all nine owners (preflight refuses an apply lacking them);
initialization before/settle NoCommit isolation; explicit no-drawable abandon
at the shared `let Some(drawable)` line (no inferred abandonment).

R10 = R9 plus: explicit work root (assemble/preflight work=, default D/work,
never created or copied by M2) handed with src and D to every owner apply
that accepts them; S4 period options s4_day_empty / s4_dusk_range (bits 22,
23; both need an explicit s4_shared=True). See assembly.md for the minimal
plain218 / dev221c recipes.

R9 = R8 plus: ONE assembly entry over ONE same-round frozen tree (sources()
manifest recorded); target selector target(root) -> plain218 | c03r3
(dev221c C03 R3 layout, pipeline edit taken from bridge_c03.py unchanged);
packages and D/work/app refused; C02 site_block is the town_sun embed (unique
domain gate l07_site_open, origin lifted once by l07_origin, A return line
untouched) with its hash-checked light07.metal header; M2 glue drops its own
float gates; owner scripts get work=D/"work" when their apply accepts it;
new keys s4_shared (S4 shared=) and s5_lazy (S5 lazy=).

R8 = R7 plus: assembly keys s4_order (S4 apply(order=True), day/dusk read
order; exclusive with s4_tiered/s4_coalesce/s4_wave), s5_live (S5
with_floor(live=True), evidence live-range isolation; not with split) and
s2_strip_reuse (S2 apply(strip_reuse=True); needs s2_page_dusk). Keywords
are passed to owner scripts only when switched on, and preflight checks them
by signature. No C03 file is touched (bridge_c03.py forwards **keys).

R7 = R6 plus: MAGIC_ROWS end to end on the MSL side (M2 version gate on the
host-written k07.version, S4 sun219_checked_abi entry, key s4_row_mask ->
S4 apply(row_mask=True) and solar219::S07_ROW_MASK); S5 R7 s5_branch
(off/split/near/full); read-only preflight() (owners, shipped files, owner
signatures, clean 218 target, key conflicts) that refuses before any write;
D located from the snapshot itself (SKYARC_S07_D / nearest baseline/A1.sha256)
and SRC = this snapshot (SKYARC_S07_SRC), so the copied tree is relocatable.
The same-tree 218 trunk is assemble(); the C03 R3 bridge stays in bridge_c03.py.

R5 = R4 plus: bit-exact ±0 zero-weight gate (S4 / C02 §1.4); C02 view-distance
bit gate around the seven-argument call; C03 arm layout (bench219/S07,
bench219/S07S, solar219/s07_manifest.json) with HOOK_MARKERS; resume hooks for
host re-activation; new pass-through keys s4_tiered / s5_prune / s2_local_dusk /
s3_score_cap; assembly bits compiled into solar219::S07_ASSEMBLY (S6 key).

R4 = R3msl plus: same-round assembly with every payload hashed, links and
path escapes refused (N07-R3-01); poll / background / GPU-error / map-switch
lifecycle hooks and inter-frame invalidation (N07-R3-04); S4 keys passed to
S4's own apply and the landed sun219.metal reused (N07-R3-06); S5 s5_ctx; the
M2 zero-weight gate `zero_mul_guard` (JM-R3-01), all default off.

R3msl rules kept: the MSL public rules (reviews/R2/MSL/decision.md, M4/JM R2)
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
  * every emitted library frozen in solar219/s07_manifest.json (sha256), and
    verify(root) re-checks before packaging.

No top-level side effects.
  transform(src, mode='on', s4=None) -> str  MSL only. Pure: no file names, no state.
  apply(root, s4=None, extra=True, work=None, post=None) -> list
  verify(root) -> dict                        manifest re-check (read only)
  assemble(root, src=None, floor=False, outline_fence=False, s5_ctx=False,
           s4_wave=False, s4_coalesce=False, mono_period=False,
           zero_mul_guard=False) -> list
      C02 P1 S1 S2 S3 S4 S5 S6 P2 then M2, all from ONE same-round tree.
Any anchor drift raises before anything is written.
"""
from pathlib import Path
import hashlib
import inspect
import json
import os
import re

HERE = Path(__file__).resolve().parent


def _find_d():
    """D = SKYARC_S07_D if set, else the nearest ancestor of this snapshot
    holding baseline/A1.sha256 (any copy of the frozen tree inside a D finds
    it). R11: no hard-coded fallback path; None when nothing is found, and
    preflight then refuses. Read only, never raises at import."""
    env = os.environ.get('SKYARC_S07_D')
    if env:
        p = Path(env)
        if p.is_symlink() or not (p / 'baseline/A1.sha256').is_file():
            return None
        return p.resolve()
    for p in HERE.parents:
        b = p / 'baseline'
        if not b.is_symlink() and (b / 'A1.sha256').is_file():
            return p
    return None


D = _find_d()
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
REQUIRED = ('layout.rs', 'upper.rs', 'lower.rs', 'index.rs', 'dirty.rs', 'upload.rs', 'shadow07.rs', 'admit07.rs')
# C02's own optional modules (shadow07 first: admit07 uses it); declared only if present.
OPTIONAL = ()  # R6: C02 shadow07/admit07 are required (m2.rs calls admit07)
# Assembly keys, bit order for S07_ASSEMBLY (append only).
ASSEMBLY_KEYS = ('floor', 'outline_fence', 's5_ctx', 's4_wave', 's4_coalesce', 'mono_period', 'zero_mul_guard',
                 's4_tiered', 's5_prune', 's2_local_dusk', 's3_score_cap', 's5_compact', 's2_page_dusk',
                 's4_row_mask', 's5_split', 's5_near', 's5_full',  # R7: s5_* = S5 s5_branch one-hot
                 's4_order', 's5_live', 's2_strip_reuse',  # R8
                 's4_shared', 's5_lazy',  # R9
                 's4_day_empty', 's4_dusk_range')  # R10 (bits 22, 23: the 24 assembly bits are full)
# One same-round tree holding all ten owners, M2 being this directory
# (N07-R3-01: round dir, frozen input/ or published copy; never another round).
SRC = Path(os.environ.get('SKYARC_S07_SRC') or HERE.parent)  # still must contain this M2 (_source)
ORDER = ('C02', 'P1', 'S1', 'S2', 'S3', 'S4', 'S5', 'S6', 'P2')
# R6: 07 variants live OUTSIDE bench219. C03 R3 lab219_build.rs scans bench219
# and logs "reject <dir> - unknown arm directory" for anything not in its ARMS
# list (G GS FS F F2 GP), so R5's bench219/S07* would appear as rejected arms.
# Flat <arm>/<lib>.metal and the <ARM>S split naming are kept from R5.
ON_ARM = 'solar219/S07'
SPLIT_ARM = 'solar219/S07S'
MANIFEST = 'solar219/s07_manifest.json'
# C03-style idempotence markers ({path from clone root: [marker…]}), each
# inserted exactly once by plan(); all present = applied, none = clean, else refuse.
HOOK_MARKERS = {
    'graphics/src/apple/trace.rs': ['// 07/M2: DIR/POOL pair built from this AS input', 'fn s07_begin(',
                                    'fn bind_s07(', 'fn s07_abandon(', 'fn s07_poll(', 'fn s07_cancel(',
                                    'fn s07_invalidate_before(', 'fn s07_resume(', 'fn s07_mask(',
                                    'fn s07_committable('],
    'graphics/src/apple/scene.rs': ['accel.s07_begin(&u.sun, u.optics[0], time as u32, cmd);', 'accel.bind_s07(e);',
                                    'pub fn s07_abandon(', 'pub fn s07_poll(', 'pub fn s07_cancel(',
                                    'pub fn s07_resume(', 'super::solar219::LoaderMask::set(', 'pub fn s07_committable(',
                                    'if self.s07_committable(before) {', 'if self.s07_committable(settle) {'],
    'graphics/src/apple/render.rs': ['// 07/M2 R13: C02 NoCommit or no drawable -> never committed.', 'scene.s07_cancel("background");',
                                     'scene.s07_cancel("gpu error");', 'scene.s07_resume();',
                                     'scene.s07_committable(cmd)', 'scene.s07_abandon(cmd);'],
    'graphics/src/apple/pipeline.rs': ['fn compile_s07(', 'super::solar219::pick(super::solar219::Lib::Hardware'],
    'graphics/src/apple/mod.rs': ['mod solar219;', 'solar219::init(&args'],
}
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


ABI_BASE = '0x07219001u'   # P1 layout::MAGIC
ABI_ROWS = '0x07219002u'   # P1 layout::MAGIC_ROWS
ABI_ENTRY = 'inline int sun219_checked_abi('


def abi_entry(s4):
    """S4 R7 explicit-ABI entry present in the landed sun219.metal."""
    return s4 is not None and count(s4, ABI_ENTRY) == 1


def glue_text(mode, explicit=True, rows=False):
    """R7: M2 version gate on the host-written k07.version (never the DIR), then
    the S4 explicit-ABI entry. Base assembly accepts only MAGIC; a row-mask
    assembly (s4_row_mask) accepts MAGIC or MAGIC_ROWS, S4 then requires
    DIR[20] == version. `explicit=False` (S4 without the _abi entry) is legal
    only for the base assembly and keeps the R6 five-argument call."""
    if rows and not explicit:
        raise RuntimeError('row mask needs the S4 sun219_checked_abi entry')
    s = (HERE / 'm2_219.metal').read_text()
    s = placeholder(s, '/*M2_PERIOD*/', {'day': 'if (!day) return -1;', 'dusk': 'if (day) return -1;'}.get(mode, ''))
    if mode == 'split':
        s = placeholder(s, '/*M2_ABI*/', '')
        return placeholder(s, '/*M2_READ*/', 'return -1;')
    gate = (f'if (k07.version != {ABI_BASE} && k07.version != {ABI_ROWS}) return -1;' if rows
            else f'if (k07.version != {ABI_BASE}) return -1;')
    s = placeholder(s, '/*M2_ABI*/', gate)
    return placeholder(s, '/*M2_READ*/', 'return sun219_checked_abi(dir07, pool07, o, ray, k07.frame, k07.version);'
                       if explicit else 'return sun219_checked(dir07, pool07, o, ray, k07.frame);')


def snippet(mode, s4, rows=False):
    if mode == 'split':
        return glue_text(mode)
    if s4 is None or 'inline int sun219_checked(' not in s4 or 'inline int sun219(' not in s4:
        raise RuntimeError('mode needs S4 sun219.metal with sun219_checked')
    s = glue_text(mode, explicit=abi_entry(s4), rows=rows)
    for bad in TAKEN_GLOBAL:
        if taken(s4, bad):
            raise RuntimeError('S4 source collides with M2 name ' + bad)
    for field, _, _ in CLEAR:
        if field in s4:
            raise RuntimeError('S4 source reads a period-frozen uniform: ' + field)
    if 'discard_fragment' in mask(s4):
        raise RuntimeError('S4 source discards')
    return s4.rstrip('\n') + '\n' + s


# R9: the lookup call M2 hands to C02's site_block (S5 anchor, seven arguments,
# the origin o07 lifted once by C02 l07_origin).
LOOKUP = 'm2_lookup07(dir07, pool07, k07, o07, _e57.xyz, _e57.w, g.optics.x)'
SITE_QUERY = '_e60 = city_query(o07, _e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);'


def c02_embed(c02):
    """R9: C02's ONE embed point. Returns (header, site): the hash-checked
    light07.metal (inserted once with the glue) and site_block(LOOKUP), which
    replaces the single city_query line of town_sun. site_block lifts the
    origin once (l07_origin), applies the single folded domain gate
    l07_site_open (RT, sun.w, direction / horizon, view distance, |o07| <
    32768), keeps the city_query line verbatim and leaves A's return line (the
    old lighting) untouched. M2 owns no gate of its own any more."""
    if c02 is None or not callable(getattr(c02, 'site_block', None)) or not callable(getattr(c02, 'm2_embed', None)):
        raise RuntimeError('C02 R9 site_block / m2_embed unavailable')
    header = c02.m2_embed()['header']
    site = c02.site_block(LOOKUP).rstrip('\n')
    check_embed(header, site)
    # R11: C02 static same-source check on the fully assembled library (after
    # M2, S5 and the zero guard); required, no silent skip.
    check = getattr(c02, 'check_site', None)
    if not callable(check):
        raise RuntimeError('C02 R11 check_site unavailable')
    # R26 (C02 R25): check_variants (final library + S5 pool_check), optional 4th.
    cv = getattr(c02, 'check_variants', None)
    return header, site, check, (cv if callable(cv) else None)


def check_embed(header, site):
    """Shape of the C02 embed, independent of C02's own checks."""
    ms = mask(site)
    if (count(site, LOOKUP) != 1 or '0.12' in ms or count(site, SITE_QUERY) != 1
            or count(site, 'l07_origin(p_24)') != 1 or count(site, 'l07_site_open(') != 1
            or count(site, 'city_query(') != 1):
        raise RuntimeError('C02 site_block shape drifted')
    if 'inline bool  l07_site_open(' not in header and 'inline bool l07_site_open(' not in header:
        raise RuntimeError('C02 header lacks l07_site_open')
    if 'l07_origin(' not in header:
        raise RuntimeError('C02 header lacks l07_origin')
    for field, _, _ in CLEAR:
        if field in mask(header):
            raise RuntimeError('C02 header reads a period-frozen uniform: ' + field)
    for bad in TAKEN_GLOBAL + DERIV:
        if bad in mask(header):
            raise RuntimeError('C02 header collides or uses a forbidden token: ' + bad)


def transform(src, mode='on', s4=None, rows=False, embed=None):
    """embed = c02_embed(...) for every mode but split / off (split is a pure
    interface: slots and unused glue, town_sun body unchanged, no C02 header)."""
    if mode not in MODES:
        raise ValueError(mode)
    if mode == 'off':
        return src
    if mode == 'on':
        mode = 'both'
    if mode != 'split' and embed is None:
        raise RuntimeError('07 variants need the C02 site_block embed')
    for bad in TAKEN:
        if taken(src, bad):
            raise RuntimeError('already patched or slot taken: ' + bad)
    if count(src, 'float town_sun(\n') != 1 or count(src, ORIG) != 1 or count(src, RET) != 1:
        raise RuntimeError('town_sun anchors drifted')
    glue = snippet(mode, s4, rows)
    if mode != 'split':
        # C02 header and S4 sun219.metal share one file scope: no double definitions.
        names = set(re.findall(r'inline\s+[\w:<>]+\s+(l07_\w+)\s*\(', mask(embed[0])))
        names |= set(re.findall(r'#define\s+(L07_\w+)', embed[0]))
        clash = sorted(n for n in names if s4 and taken(s4, n))
        if clash:
            raise RuntimeError(f'C02 header and S4 source both define {clash}')
        glue = embed[0].rstrip('\n') + '\n' + glue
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
            body = one(body, ORIG, embed[1])
        s = s[:a] + head + body + s[b:]
    first = min(fns[n][0] for n in need)
    s = s[:first] + glue + '\n' + s[first:]
    rules(src, s, mode, s4, rows, embed)
    return s


def rules(src, out, mode, s4, rows=False, embed=None):
    """M1 public rules restricted to what M2 changes. Raises on any breach.
    Owner text spliced in (S4 sun219.metal, C02 header) is accounted as extra."""
    extra = '' if mode == 'split' else (s4 or '') + '\n' + embed[0]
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
    glue = (glue_text(mode) if mode == 'split' else
            glue_text(mode, explicit=abi_entry(s4), rows=rows) + embed[1])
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
    elif count(out, 'm2_lookup07(dir07, pool07, k07, o07', mo) != 1 or count(out, embed[1], mo) != 1:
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


def variants(s4, mode_override=None, post=None, rows=False, embed=None):
    src = a1_sources()
    v = {lib: transform(src[lib], mode_override or LIBS[lib], s4, rows, embed) for lib in S07_LIBS}
    pool_checks = {}
    if post:
        # R24 (S5 R24): post is called per library with THAT library's frozen
        # A1 text (a_lib=src[lib]), never the first library's for all three.
        # A single-argument post (older callers) keeps working; S5 then checks
        # the same-library A1 digest itself.
        # R26 (S5 R25 checked_post): a post that can return S5's one-argument
        # pool_check for THIS final library (want_check=True) does so; that
        # predicate endorses only this immutable output.
        params = inspect.signature(post).parameters
        out = {}
        for lib, t in v.items():
            if 'want_check' in params:
                out[lib], pool_checks[lib] = post(t, a_lib=src[lib], want_check=True)
            elif 'a_lib' in params:
                out[lib] = post(t, a_lib=src[lib])
            else:
                out[lib] = post(t)
        v = out
    if embed is not None and (mode_override or 'both') != 'split':
        check_variants = embed[3] if len(embed) > 3 else None
        for lib, t in v.items():
            # R24 (C02 R23/R24): check_site gets the SAME library's A1 text, so a
            # library that comes back 'A' (S5 split branch) is byte-checked
            # against its own frozen A1 town_sun; 'site' = origin lifted once,
            # direction = this frame uniform. Without a post nothing may turn
            # a 'both'/'on' library back into A.
            # R26 (C02 R25 check_variants + S5 final-library callback): when S5
            # endorsed this final text, C02 checks it with that pool_check
            # (POOL readers refused without it); otherwise R24 check_site.
            pc = pool_checks.get(lib)
            if callable(check_variants) and pc is not None:
                got = check_variants({lib: t}, src[lib], pool_check=pc).get(lib)
            else:
                got = embed[2](t, a_lib=src[lib])
            if got not in ('A', 'site'):
                raise RuntimeError(f'C02 check_site({lib}) returned {got!r}')
            # R29 (N07-R28-06): A is accepted only when the request asked for it
            # (S5 s5_branch="split"); any other request returning A is a silent
            # downgrade and the whole assembly is refused (no enabled key kept).
            if got == 'A' and post and not getattr(post, 'allow_a', True):
                raise RuntimeError(f'C02/S5: {lib} came back A but the request was not split')
            if got == 'A' and not post:
                raise RuntimeError(f'C02 check_site({lib}): A without any post-transform')
    if (mode_override or 'both') in ('both', 'on', 'split'):
        chain(v)
    return v


def split_variants():
    v = variants(None, 'split')
    return v


def assembly_bits(keys):
    """Assembly options actually used, as a bit set for the S6 algorithm key
    (S2/S4/S5 R5: changing any of them forces a full rebuild)."""
    keys = keys or {}
    unknown = set(keys) - set(ASSEMBLY_KEYS)
    if unknown:
        raise RuntimeError(f'unknown assembly keys: {sorted(unknown)}')
    return sum(1 << i for i, k in enumerate(ASSEMBLY_KEYS) if keys.get(k))


def module_rs(solar, extra, assembly=0, lean_page=None, header=0):
    for f in REQUIRED:
        if not (solar / f).is_file():
            raise RuntimeError('missing sibling module ' + f)
    lines = ['//! 07 solar219, dev copy only. Generated by 07/M2 patch.py from the files present.',
             '//! Not in the public package. Slots per jobs/07/binding.md: DIR 8, POOL 9, control 10.',
             '#![allow(dead_code)]',
             '/// Assembly options of this dev copy (bit i = ASSEMBLY_KEYS[i] in M2/patch.py);',
             '/// part of the S6 algorithm key, so a different assembly never reuses a table.',
             f'pub(crate) const S07_ASSEMBLY: u64 = {assembly:#x};',
             f'pub(crate) const S07_SCORE_CAP: bool = {"true" if assembly >> ASSEMBLY_KEYS.index("s3_score_cap") & 1 else "false"};',
             '/// R7: the 07 libraries accept the MAGIC_ROWS control version (S4 row_mask);',
             '/// without it the host never builds a COL_ROWS table (base ABI only).',
             f'pub(crate) const S07_ROW_MASK: bool = {"true" if assembly >> ASSEMBLY_KEYS.index("s4_row_mask") & 1 else "false"};',
             '/// R20: S4 lean_page choice; selects the S6 recipe version (0x0710 + code).',
             f'pub(crate) const S07_LEAN_PAGE: u8 = {0 if lean_page is None else (1 if lean_page else 2)};',
             '/// R25: S4 reader head (0 regular, 1 lazy_head, 2 no_tail), an INDEPENDENT recipe',
             '/// version key beside S07_LEAN_PAGE (never 0710-0712 reused); m2.rs refuses non-zero',
             '/// until S6 registers a version for it.',
             f'pub(crate) const S07_HEADER: u8 = {int(header)};']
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




def _inc(arm, lib):
    """include_str! path of a 07 variant, relative to graphics/src/apple/pipeline.rs."""
    return f'include_str!("{arm}/{lib}.metal")'


def pipeline_plain(p):
    """pipeline.rs edit for a plain 218 tree (no C03 R3): choose the 07 variant
    per library when a pair is resident; a variant that fails to compile
    falls back to the original library."""
    hw = 'include_str!(concat!(env!("OUT_DIR"), "/hardware.metal"))'
    p = rust_one(p, 'if super::lab218::arm().terrain() { include_str!("bench218/hardware.metal") } else { ' + hw + ' }',
                 'if super::lab218::arm().terrain() { include_str!("bench218/hardware.metal") } else { '
                 'super::solar219::pick(super::solar219::Lib::Hardware, ' + _inc(ON_ARM, 'hardware') + ', '
                 + _inc(SPLIT_ARM, 'hardware') + ', ' + hw + ') }')
    for lib, enum in (('clear_dusk', 'ClearDusk'), ('daylight', 'Daylight')):
        orig = f'include_str!(concat!(env!("OUT_DIR"), "/{lib}.metal"))'
        p = rust_one(p, f'Self::compile(d, true, if super::lab218::arm().terrain() {{ include_str!("bench218/{lib}.metal") }} else {{ {orig} }})',
                     f'Self::compile_s07(d, true, super::solar219::Lib::{enum}, if super::lab218::arm().terrain() '
                     f'{{ include_str!("bench218/{lib}.metal") }} else {{ super::solar219::pick(super::solar219::Lib::{enum}, '
                     f'{_inc(ON_ARM, lib)}, {_inc(SPLIT_ARM, lib)}, {orig}) }}, {orig})')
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
    return p


def plan(root, extra=True, work=None, assembly=0, pipeline=None, lean_page=None, header=0):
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
    if (a / ON_ARM).exists() or (a / SPLIT_ARM).exists() or (a / MANIFEST).exists():
        raise RuntimeError('already applied: 07 arms or manifest present')
    files = {}
    t = (a / 'trace.rs').read_text()
    # R11: single-line anchors (field order is free in Rust), so the same edit
    # holds on plain 218 and on dev221c, where C03/I2 add fields of their own.
    t = rust_one(t, 'pub(super) struct Trace {\n',
            'pub(super) struct Trace {\n    // 07/M2: DIR/POOL pair built from this AS input, same generation.\n'
            '    s07: super::solar219::Slot,\n')
    t = rust_one(t, '        let rays = Rays::build_buffer(d, q, gate, points, total)?;',
            '        // 07/M2: same immutable points and primitive order as the city AS, read\n'
            '        // before any GPU user. Any failure leaves no pair and the original RT.\n'
            '        let s07 = super::solar219::Slot::build(d, &points, total);\n'
            '        let rays = Rays::build_buffer(d, q, gate, points, total)?;')
    t = rust_one(t, '        Ok(Trace {\n', '        Ok(Trace {\n            s07,\n')
    t = rust_one(t, '    pub fn triangles(&self) -> usize {',
            '    /// 07/M2: freeze this command buffer\'s selection once, before any pass.\n'
            '    pub(super) fn s07_begin(&self, sun: &[f32; 4], optics: f32, period: u32, cmd: &metal::CommandBufferRef) {\n'
            '        self.s07.begin(sun, optics, period, cmd);\n    }\n'
            '    /// 07/M2 slots 8/9/10: the frozen selection, bound with the AS by every pass.\n'
            '    pub(super) fn bind_s07(&self, enc: &RenderCommandEncoderRef) {\n'
            '        self.s07.bind(enc);\n    }\n'
            '    /// 07/M2: the command buffer will never be committed (no drawable).\n'
            '    pub(super) fn s07_abandon(&self, cmd: &metal::CommandBufferRef) {\n'
            '        self.s07.abandon(cmd);\n    }\n'
            '    /// 07/M2 R11: false = C02 NoCommit for this command buffer.\n'
            '    pub(super) fn s07_committable(&self, cmd: &metal::CommandBufferRef) -> bool {\n'
            '        self.s07.committable(cmd)\n    }\n'
            '    /// 07/M2: retire finished frames (every Renderer::poll, also while idle).\n'
            '    pub(super) fn s07_poll(&self) {\n        self.s07.poll();\n    }\n'
            '    /// 07/M2: background, map switch, device / resource / GPU error (S6 cancel).\n'
            '    pub(super) fn s07_cancel(&self, why: &str) {\n        self.s07.cancel(why);\n    }\n'
            '    /// 07/M2: inter-frame edit, new scene number confirmed (S6 invalidate_before).\n'
            '    #[allow(dead_code)]\n'
            '    pub(super) fn s07_invalidate_before(&self, snapshot: u32) {\n'
            '        self.s07.invalidate_before(snapshot);\n    }\n'
            '    /// 07/M2: foreground again; optional host re-activation (default off).\n'
            '    pub(super) fn s07_resume(&self) {\n        self.s07.resume();\n    }\n'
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
            '            accel.s07_begin(&u.sun, u.optics[0], time as u32, cmd);\n'
            '        }\n'
            '        let specialized = self.daylight.is_some() && use_daylight(')
    s = rust_one(s, '    pub fn cancel_uploads(&mut self, cmd: &CommandBufferRef) {\n',
            '    /// 07/M2: release this command buffer\'s frame selection (never committed).\n'
            '    pub fn s07_abandon(&self, cmd: &CommandBufferRef) {\n'
            '        if let Some((_, accel)) = self.rt.as_ref() {\n'
            '            accel.s07_abandon(cmd);\n'
            '        }\n'
            '    }\n'
            '    /// 07/M2 R11: false = do not commit or present this command buffer (C02\n'
            '    /// NoCommit: world / AS / blocks / lights generations disagree).\n'
            '    pub fn s07_committable(&self, cmd: &CommandBufferRef) -> bool {\n'
            '        self.rt.as_ref().map_or(true, |(_, accel)| accel.s07_committable(cmd))\n'
            '    }\n'
            '    /// 07/M2: completion-side reclamation, called from every Renderer::poll.\n'
            '    pub fn s07_poll(&self) {\n'
            '        if let Some((_, accel)) = self.rt.as_ref() {\n'
            '            accel.s07_poll();\n'
            '        }\n'
            '    }\n'
            '    /// 07/M2: background, map switch, device / resource / GPU error.\n'
            '    pub fn s07_cancel(&self, why: &str) {\n'
            '        if let Some((_, accel)) = self.rt.as_ref() {\n'
            '            accel.s07_cancel(why);\n'
            '        }\n'
            '    }\n'
            '    /// 07/M2: inter-frame edit with a confirmed new scene number (no 218 caller).\n'
            '    #[allow(dead_code)]\n'
            '    pub fn s07_invalidate_before(&self, snapshot: u32) {\n'
            '        if let Some((_, accel)) = self.rt.as_ref() {\n'
            '            accel.s07_invalidate_before(snapshot);\n'
            '        }\n'
            '    }\n'
            '    /// 07/M2: foreground again; optional host re-activation (default off).\n'
            '    pub fn s07_resume(&self) {\n'
            '        if let Some((_, accel)) = self.rt.as_ref() {\n'
            '            accel.s07_resume();\n'
            '        }\n'
            '    }\n'
            '    pub fn cancel_uploads(&mut self, cmd: &CommandBufferRef) {\n')
    s = rust_one(s, '        let raster = Programs::new(d, false)?;\n',
            '        let _s07_loader = super::solar219::LoaderMask::set(trace.as_ref().map_or(0, |t| t.s07_mask()));\n'
            '        let raster = Programs::new(d, false)?;\n')
    # R12: initialization snapshots are committed synchronously inside
    # Scene::encode; a NoCommit buffer is never committed or waited on, it is
    # explicitly abandoned and the existing "initialization failed" path
    # (status != Completed -> invalidate_shadows) follows. Same text in both
    # frozen baselines (checked: exactly once each).
    s = rust_one(s, '            before.commit();\n            before.wait_until_completed();\n',
            '            // 07/M2 R12: C02 NoCommit -> never commit this snapshot.\n'
            '            if self.s07_committable(before) {\n'
            '                before.commit();\n'
            '                before.wait_until_completed();\n'
            '            } else {\n'
            '                self.cancel_uploads(before); // 07/M2 R22: uploads never submitted\n'
            '                self.s07_abandon(before);\n'
            '            }\n')
    s = rust_one(s, '                settle.commit();\n                settle.wait_until_completed();\n',
            '                if self.s07_committable(settle) {\n'
            '                    settle.commit();\n'
            '                    settle.wait_until_completed();\n'
            '                } else {\n'
            '                    self.cancel_uploads(settle); // 07/M2 R22: uploads never submitted\n'
            '                    self.s07_abandon(settle);\n'
            '                }\n')
    files[a / 'scene.rs'] = s
    rr = (a / 'render.rs').read_text()
    # R13: ONE drop path for both "no drawable" and C02 NoCommit, on the line
    # both frozen baselines share. A NoCommit frame never takes a drawable and
    # falls into the target's OWN no-drawable branch, whose body is untouched:
    # on 218 it cancels uploads and invalidates shadows; on dev221c it also
    # closes an active V3 probe, interrupts the trial and logs the map skip.
    # Either way the command buffer is reported to 07 as never committed
    # (identity checked, status NotEnqueued) BEFORE the branch returns.
    rr = rust_one(rr, '        let Some(drawable) = self.layer.next_drawable() else {\n',
             '        // 07/M2 R13: C02 NoCommit or no drawable -> never committed.\n'
             '        let s07_commit = self.scene.as_ref().map_or(true, |scene| scene.s07_committable(cmd));\n'
             '        let drawable = if s07_commit { self.layer.next_drawable() } else { None };\n'
             '        if drawable.is_none() {\n'
             '            if let Some(scene) = &self.scene {\n'
             '                scene.s07_abandon(cmd);\n'
             '            }\n'
             '        }\n'
             '        let Some(drawable) = drawable else {\n')
    # N07-R3-04: background revokes and retires after the drain.
    rr = rust_one(rr, '        if !active {\n            self.drain();\n        }\n',
             '        if !active {\n            self.drain();\n'
             '            if let Some(scene) = &self.scene {\n'
             '                scene.s07_cancel("background");\n'
             '                scene.s07_poll();\n'
             '            }\n'
             '        } else if let Some(scene) = &self.scene {\n'
             '            // 07/M2 R5: optional host re-activation (no-op unless enabled).\n'
             '            scene.s07_resume();\n'
             '        }\n')
    # N07-R3-04: retire on every poll, also while drawing is paused (map idle).
    rr = rust_one(rr, '    pub fn poll(&mut self) -> bool {\n        let mut changed = false;\n',
             '    pub fn poll(&mut self) -> bool {\n        let mut changed = false;\n'
             '        if let Some(scene) = &self.scene {\n'
             '            scene.s07_poll();\n'
             '        }\n')
    # N07-R3-04: any GPU submission error revokes the 07 table (code 7 included).
    rr = rust_one(rr, '                    if let Some(scene) = &mut self.scene {\n'
                      '                        scene.invalidate_shadows();\n'
                      '                    }\n',
             '                    if let Some(scene) = &mut self.scene {\n'
             '                        scene.s07_cancel("gpu error");\n'
             '                        scene.invalidate_shadows();\n'
             '                    }\n')
    files[a / 'render.rs'] = rr
    files[a / 'pipeline.rs'] = (pipeline or pipeline_plain)((a / 'pipeline.rs').read_text())
    m = (a / 'mod.rs').read_text()
    m = rust_one(m, '\nmod trace;\n', '\nmod solar219;\nmod trace;\n')
    m = rust_one(m, '        lab218::init(&args, trial.is_some());\n',
            '        lab218::init(&args, trial.is_some());\n'
            '        solar219::init(&args, lab218::arm() == lab218::Arm::A);\n')
    files[a / 'mod.rs'] = m
    files[solar / 'mod.rs'] = module_rs(solar, extra, assembly, lean_page, header)
    files[solar / 'm2.rs'] = (HERE / 'm2.rs').read_text()
    files[solar / 'm2core.rs'] = (HERE / 'm2core.rs').read_text()
    return files




def apply(root, s4=None, extra=True, work=None, post=None, post_name=None, pipeline=None, markers=None,
          embed=None, sources_manifest=None, target_name='plain218', s4_lean_page=None, s4_header=0):
    """work: test-only override of the allowed parent (default D/work).
    post: optional callable applied to the on variants only (never split /
    off / night); assemble() passes S5 `with_floor(…)` and/or the zero guard.
    R5 layout follows C03's arm convention (flat bench219/<ARM>/<lib>.metal,
    split arm = <ARM>S): ON_ARM and SPLIT_ARM; nothing but .metal inside them.
    Every emitted library is frozen in solar219/s07_manifest.json."""
    root = Path(root)
    files = plan(root, extra, work, assembly_bits(post_name), pipeline, s4_lean_page, s4_header)
    markers = {**HOOK_MARKERS, **(markers or {})}
    a = Path(root).resolve() / 'graphics/src/apple'
    if s4 is None:
        s4 = (a / 'solar219/sun219.metal').read_text()
    rows = bool((post_name or {}).get('s4_row_mask'))
    on = variants(s4, post=post, rows=rows, embed=embed)
    split = split_variants()
    # R31 (N07-R30-03): both arms complete ⇒ ONE terminal signature (S4
    # finish_arms: reader.finish over the on triplet + S5 checked_split over the
    # independent split triplet, original request and lean re-checked). M2 then
    # compares the returned digests with the exact six texts queued for writing;
    # nothing is rewritten after this point. Any refusal ⇒ nothing written.
    fin = getattr(post, 'finish_arms', None) if post is not None else None
    if not callable(fin):
        raise RuntimeError('07 needs the S4 terminal_post finish_arms signature before writing')
    receipt, split_hashes = fin(on, split, a_libs=a1_sources(), chain=chain, keys=post_name, lean_page=s4_lean_page)
    for lib, text in split.items():
        if split_hashes.get(lib) != _sha_text(text):
            raise RuntimeError(f'S5 checked_split digest differs from the queued split {lib}')
    libs = receipt.get('libraries') if isinstance(receipt, dict) else None
    if isinstance(libs, dict):
        for lib, text in on.items():
            if lib in libs and libs[lib] not in (text, _sha_text(text)):
                raise RuntimeError(f'S4 terminal receipt differs from the queued on {lib}')
    terminal = {k: receipt.get(k) for k in ('version_tag', 'lean_code', 'assembly', 'row_mask', 'msl_sha256',
                                             'recipe_sha256', 's5_branch')}
    msl = {a / ON_ARM / f'{lib}.metal': text for lib, text in on.items()}
    msl.update({a / SPLIT_ARM / f'{lib}.metal': text for lib, text in split.items()})
    src = a1_sources()
    manifest = {
        'job': '07/M2 R31',
        'target': target_name,
        's4_lean_page': s4_lean_page,  # R18: raw value handed to S4 (None = S4 auto)
        's4_header': s4_header,  # R25: 0 regular, 1 lazy_head, 2 no_tail (independent version key)
        's4_terminal': terminal,  # R31: S4 finish_arms receipt (on arm)
        's5_split_hashes': split_hashes,  # R31: S5 checked_split digests (split arm)
        'sources': sources_manifest,
        'c02_header_sha256': _sha_text(embed[0]) if embed else None,
        'abi': {'base': ABI_BASE, 'rows': ABI_ROWS if rows else None,
                'entry': 'sun219_checked_abi' if abi_entry(s4) else 'sun219_checked'},
        'note': 'dev copy only; not the public package',
        'a1_sha256': {lib: _sha_text(src[lib]) for lib in S07_LIBS},
        's4_sha256': _sha_text(s4),
        'post': post_name,
        'm2_sha256': {f: _sha(HERE / f) for f in ('patch.py', 'm2_219.metal', 'm2.rs', 'm2core.rs', 'bridge_c03.py')},
        'arms': {'on': ON_ARM, 'split': SPLIT_ARM},
        'allow_bind': list(BINDINGS),
        'allow_missing': ['nocturnal', 'night'],
        'entries': sorted(ENTRIES),
        'helpers': sorted(HELPERS),
        'hook_markers': markers,
        'pipeline_mode': 'plain' if pipeline is None else getattr(pipeline, '__name__', 'custom'),
        'chain': 'daylight == period(hardware), clear_dusk == clear(daylight) (checked)',
        'libraries': {str(p.relative_to(a)): _sha_text(t) for p, t in sorted(msl.items())},
        'm1_check': [
            f'python3 -B <M1>/msl219.py check <D>/baseline/A1 <clone>/graphics/src/apple/{ON_ARM} on '
            '--allow-bind buffer(8) --allow-bind buffer(9) --allow-bind buffer(10) '
            '--allow-missing nocturnal --allow-missing night',
            f'python3 -B <M1>/msl219.py check <D>/baseline/A1 <clone>/graphics/src/apple/{SPLIT_ARM} split '
            '--allow-bind buffer(8) --allow-bind buffer(9) --allow-bind buffer(10) '
            '--allow-missing nocturnal --allow-missing night',
        ],
    }
    for arm in (ON_ARM, SPLIT_ARM):
        (a / arm).mkdir(parents=True)
    for p, v in {**files, **msl}.items():
        p.write_text(v)
    # R11: the compile inputs actually present in solar219 after every owner and
    # M2 wrote (Rust modules + Metal payloads), for the frozen-round audit.
    manifest['compile_deps'] = {str(q.relative_to(a)): _sha(q) for q in sorted((a / 'solar219').iterdir())
                                if q.is_file() and not q.is_symlink() and q.suffix in ('.rs', '.metal')}
    mf = a / MANIFEST
    mf.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n')
    return sorted(str(p.relative_to(Path(root).resolve())) for p in [*files, *msl, mf])


def verify(root):
    """Read-only re-check before packaging: every library in the manifest has the
    frozen sha256, the two arms hold nothing else, the hook markers are present
    exactly once, and the chain still holds."""
    a = Path(root).resolve() / 'graphics/src/apple'
    m = json.loads((a / MANIFEST).read_text())
    listed = set(m['libraries'])
    present = set()
    for arm in (ON_ARM, SPLIT_ARM):
        for p in (a / arm).iterdir():
            if p.is_symlink() or not p.is_file() or p.suffix != '.metal':
                raise RuntimeError(f'unexpected entry in {arm}: {p.name}')
            present.add(str(p.relative_to(a)))
    if listed != present:
        raise RuntimeError(f'unlisted or missing libraries: {sorted(listed ^ present)}')
    for rel, digest in m['libraries'].items():
        if _sha(a / rel) != digest:
            raise RuntimeError('frozen sha256 mismatch: ' + rel)
    for rel, marks in m['hook_markers'].items():
        text = (a.parent.parent.parent / rel).read_text()
        for mark in marks:
            if text.count(mark) != 1:
                raise RuntimeError(f'hook marker {mark!r} not exactly once in {rel}')
    for arm in (ON_ARM, SPLIT_ARM):
        chain({lib: (a / arm / f'{lib}.metal').read_text() for lib in S07_LIBS})
    return m


def _source(src):
    """The single same-round tree (round directory, frozen input/ or published
    copy; directory names are not trusted). Its M2 must be this directory, so
    nothing from another round is ever read (N07-R3-01)."""
    s = Path(src or SRC)
    if s.is_symlink():
        raise RuntimeError(f'source tree is a symlink: {s}')
    s = s.resolve()
    if (s / 'M2').is_symlink() or (s / 'M2').resolve() != HERE:
        raise RuntimeError(f'M2/patch.py must be loaded from the same tree as src: {s}')
    for who in ORDER:
        d = s / who
        if d.is_symlink() or not d.is_dir():
            raise RuntimeError(f'{who} missing or a symlink in {s}')
    return s


def _payload(s, who):
    """Every regular file an owner ships (tmp/ and __pycache__/ excluded).
    Symlinks and paths resolving outside the owner directory are refused."""
    base = s / who
    root = base.resolve()
    out = []
    for p in sorted(base.rglob('*')):
        rel = p.relative_to(base)
        if rel.parts and rel.parts[0] in ('tmp', '__pycache__'):
            continue
        if p.is_symlink():
            raise RuntimeError(f'symlink in {who}: {rel}')
        if p.is_dir():
            continue
        if root not in p.resolve().parents:
            raise RuntimeError(f'path escape in {who}: {rel}')
        out.append((str(p), _sha(p)))
    return out


def _load(who, name='patch.py', src=None):
    """Import an owner's script from the same tree without writing bytecode."""
    import importlib.util
    import sys
    path = _source(src) / who / name
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f'{who}/{name} missing or a symlink')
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
    """Every script and payload file assemble() relies on, with sha256,
    computed before anything is touched (N07-R3-01)."""
    s = _source(src)
    out = []
    for who in ORDER + ('M2',):
        files = _payload(s, who)
        names = {Path(p).name for p, _ in files}
        if who != 'M2' and 'patch.py' not in names and who not in STAGE:
            raise RuntimeError(f'{who} has no patch.py in {s}')
        if who in STAGE and 'patch.py' not in names:
            for f in STAGE[who]:
                if f.endswith('.rs') and f not in names:
                    raise RuntimeError(f'{who} has neither patch.py nor {f}')
        for p, digest in files:
            name = Path(p).name
            if name == 'patch.py':
                action = 'apply'
            elif who in STAGE and 'patch.py' not in names and name in STAGE[who]:
                action = 'stage'
            else:
                action = 'payload'
            out.append((who, action, p, digest))
    return out


def _recheck(plan_steps, who=None):
    for w, _, path, digest in plan_steps:
        if (who is None or w == who) and _sha(path) != digest:
            raise RuntimeError(f'{w} changed during assembly: {path}')


# JM-R3-01 zero-weight gate: the six call sites share one exact naga shape.
_SITE = re.compile(
    r'^(?P<i>[ ]+)float (?P<t>_e\d+) = town_sun\((?P<a>dir07, pool07, k07, [^\n]*)\);\n'
    r'(?P=i)float (?P<p>_e\d+) = (?P<v>[A-Za-z_]\w*);\n'
    r'(?P=i)(?P=v) = (?P=p) \* (?P=t);\n', re.M)
GUARD_SITES = 6


def zero_guard(text):
    """M2 switch, default off. Exact rewrite of
        float T = town_sun(..); float P = V; V = P * T;
    into
        float P = V;
        float T = ((as_type<uint>(P) & 0x7fffffffu) == 0u) ? 1.0 : town_sun(..);
        V = P * T;
    R5 (S4 R4 / C02 §1.4): the skip test is on IEEE bits, so only exact ±0
    skips. A float `P != 0.0` is wrong under fast-math: flush-to-zero makes a
    subnormal compare equal to 0 and would skip the call although the original
    computes P * t. Subnormal, NaN and ±Inf P take the original call (the
    original path for every non-finite value). town_sun is pure and returns a
    finite value in [0.06, 1], so for ±0 the result ±0 * 1 equals ±0 * t bit for
    bit. The return tree of town_sun is not touched. Identical text in all
    three libraries, no period uniform: the chain is preserved."""
    m = mask(text)
    hits = list(_SITE.finditer(m))
    if len(hits) != GUARD_SITES:
        raise RuntimeError(f'zero guard: {len(hits)} call sites, expected {GUARD_SITES}')
    out, last = [], 0
    for h in hits:
        if text[h.start():h.end()] != h.group(0):
            raise RuntimeError('zero guard: call site overlaps a comment')
        i, t, a, p, v = h.group('i', 't', 'a', 'p', 'v')
        out += [text[last:h.start()],
                f'{i}float {p} = {v};\n'
                f'{i}float {t} = ((as_type<uint>({p}) & 0x7fffffffu) == 0u) ? 1.0 : town_sun({a});\n'
                f'{i}{v} = {p} * {t};\n']
        last = h.end()
    s = ''.join(out) + text[last:]
    if count(s, 'town_sun(') != count(text, 'town_sun(') or count(s, 'm2_lookup07(') != count(text, 'm2_lookup07('):
        raise RuntimeError('zero guard: call count changed')
    return s


S5_BRANCHES = ('off', 'split', 'near', 'full')
# What each owner's script must offer for the keys actually used (checked by
# signature, never by calling), and what it must ship. R9: C02 must also offer
# site_block / m2_embed (M2's one MSL embed point).
NEEDS = {
    'C02': ('apply', (), ('light07.rs', 'light07.metal', 'shadow07.rs', 'admit07.rs')),
    'P1': ('apply', (), ('layout.rs', 'layout219.metal')),
    'S1': ('apply', (), ('upper.rs',)),
    'S2': ('apply', ('local_dusk', 'page_dusk'), ('lower.rs', 'sources.sha256')),
    'S3': ('apply', ('score_cap',), ('index.rs',)),
    'S4': ('apply', ('tiered', 'mono_period', 'coalesce', 'wave', 'row_mask', 'order', 'shared', 'day_empty',
                     'dusk_range', 'lean_page'),  # R18: always passed explicitly
           ('coalesce07.metal', 'lookup07.metal', 'order07.metal', 'period07.metal', 'rows07.metal',
            'shared07.metal', 'tiered07.metal')),
    'S5': ('apply', (), ('residual07.metal', 'enumerate07.metal')),
    'S6': ('apply', (), ('dirty.rs',)),
    'P2': ('apply', (), ('upload.rs',)),
}
# R14 (S5 R13 gap 1): M2's own payload, pinned like everyone else's.
M2_SHIPS = ('m2.rs', 'm2core.rs', 'm2_219.metal', 'bridge_c03.py')


def pins(src=None):
    """R14: every file the assembly will read, pinned by DIRECT relative path
    `<src>/<owner>/<name>` (patch.py plus the owner's payload, M2 included):
    a regular file, not a link, whose parent is exactly the owner directory.
    A same-named file in a nested directory never stands in. Returns
    ({'<owner>/<name>': sha256}, [problems]). Read only."""
    s = _source(src)
    out, problems = {}, []
    lists = {who: ('patch.py',) + ships for who, (_, _, ships) in NEEDS.items()}
    lists['M2'] = ('patch.py',) + M2_SHIPS
    for who, names in lists.items():
        base = s / who
        for name in names:
            p = base / name
            if p.is_symlink() or not p.is_file():
                problems.append(f'missing pinned file {who}/{name} (direct child required)')
                continue
            if p.resolve().parent != base.resolve():
                problems.append(f'pinned file escapes its owner directory: {who}/{name}')
                continue
            # R19 (N07-R4-04): hard-linked sources are refused for all ten
            # owners up front, before any owner script runs.
            if p.stat().st_nlink != 1:
                problems.append(f'pinned file is hard-linked: {who}/{name} (st_nlink != 1)')
                continue
            out[f'{who}/{name}'] = _sha(p)
    return out, problems


def _snapshot(r):
    """R14: what a failed assembly must give back. The six host files (bytes)
    and whether solar219/ existed (preflight guarantees absent or empty). Small,
    in memory; no copy of the tree is made."""
    host = {rel: (r / rel).read_bytes() for rel in BASELINES['plain218']}
    solar = r / 'graphics/src/apple/solar219'
    return {'host': host, 'solar_existed': solar.exists(), 'solar': solar}


def _restore(r, snap):
    """R14: restore the original copy after a refusal or failure: host files
    byte for byte; solar219/ (owner payloads, 07 arms, manifest, M2 modules)
    removed when it did not exist, emptied when it existed empty. Never follows
    links, never leaves r."""
    import shutil
    for rel, data in snap['host'].items():
        p = r / rel
        if p.is_symlink():
            continue
        if not p.is_file() or p.read_bytes() != data:
            p.write_bytes(data)
    solar = snap['solar']
    if solar.is_symlink() or r.resolve() not in solar.resolve().parents:
        return
    if solar.is_dir():
        if snap['solar_existed']:
            for q in solar.iterdir():
                if q.is_dir() and not q.is_symlink():
                    shutil.rmtree(q)
                else:
                    q.unlink()
        else:
            shutil.rmtree(solar)
BASE_FILES = ('trace.rs', 'scene.rs', 'render.rs', 'pipeline.rs', 'mod.rs')
TARGETS = ('auto', 'plain218', 'c03r3')


def _keys(floor=False, outline_fence=False, s5_ctx=False, s4_wave=False, s4_coalesce=False,
          mono_period=False, zero_mul_guard=False, s4_tiered=False, s5_prune=False, s2_local_dusk=False,
          s3_score_cap=False, s5_compact=False, s2_page_dusk=False, s4_row_mask=False, s5_branch='off',
          s4_order=False, s5_live=False, s2_strip_reuse=False, s4_shared=False, s5_lazy=False,
          s4_day_empty=False, s4_dusk_range=False):
    """Assembly key dict (bit order = ASSEMBLY_KEYS). s5_branch -> one-hot."""
    if s5_branch not in S5_BRANCHES:
        raise RuntimeError(f's5_branch must be one of {S5_BRANCHES}')
    k = {'floor': floor, 'outline_fence': outline_fence, 's5_ctx': s5_ctx, 's4_wave': s4_wave,
         's4_coalesce': s4_coalesce, 'mono_period': mono_period, 'zero_mul_guard': zero_mul_guard,
         's4_tiered': s4_tiered, 's5_prune': s5_prune, 's2_local_dusk': s2_local_dusk,
         's3_score_cap': s3_score_cap, 's5_compact': s5_compact, 's2_page_dusk': s2_page_dusk,
         's4_row_mask': s4_row_mask, 's5_split': s5_branch == 'split', 's5_near': s5_branch == 'near',
         's5_full': s5_branch == 'full', 's4_order': s4_order, 's5_live': s5_live,
         's2_strip_reuse': s2_strip_reuse, 's4_shared': s4_shared, 's5_lazy': s5_lazy,
         's4_day_empty': s4_day_empty, 's4_dusk_range': s4_dusk_range}
    if any(type(v) is not bool for v in k.values()):
        raise RuntimeError('assembly keys are booleans (s5_branch a string)')
    assert set(k) == set(ASSEMBLY_KEYS)
    return k


def _conflicts(k):
    out = []
    if sum(map(bool, (k['s4_wave'], k['s4_coalesce'], k['s4_tiered']))) > 1:
        out.append('s4_tiered, s4_wave and s4_coalesce are mutually exclusive')
    if k['s4_row_mask'] and (k['s4_wave'] or k['s4_coalesce']):
        out.append('s4_row_mask is not offered with s4_wave / s4_coalesce (S4 R7: base drafts only)')
    # R17 (S5 R17): the old large context is forbidden outright, and floor
    # (near evidence) cannot be stacked on the full branch.
    if k['s5_ctx']:
        out.append('s5_ctx (old large context) is forbidden (S5 R17)')
    if k['floor'] and k['s5_full']:
        out.append('floor needs the near branch; it cannot be stacked on s5_branch="full" (S5 R17)')
    if k['s5_ctx'] and not k['floor']:
        out.append('s5_ctx only changes the floor evidence source; enable floor')
    if k['s5_ctx'] and k['s4_row_mask']:
        out.append('s5_ctx (old large context) is not wired for the row ABI (S5 R7)')
    if k['s5_split'] and (k['floor'] or k['outline_fence'] or k['s5_prune'] or k['s5_compact'] or k['zero_mul_guard']):
        out.append('s5_branch="split" is a pure interface: no other rewrite may be stacked (S5 R7)')
    if k['s5_prune'] and (k['s5_full'] or k['s5_split']):
        out.append('s5_prune only applies to the near branch / floor (S5 R7)')
    if k['s4_order'] and (k['s4_tiered'] or k['s4_coalesce'] or k['s4_wave']):
        out.append('s4_order is mutually exclusive with s4_tiered / s4_coalesce / s4_wave (S4 R8)')
    if k['s5_live'] and k['s5_split']:
        out.append('s5_live cannot be stacked on s5_branch="split" (S5 R8)')
    if k['s2_strip_reuse'] and not k['s2_page_dusk']:
        out.append('s2_strip_reuse requires s2_page_dusk (S2 R8)')
    # R9
    if k['s4_shared'] and (k['s4_order'] or k['s4_tiered'] or k['s4_coalesce'] or k['s4_wave']):
        out.append('s4_shared is mutually exclusive with s4_order / s4_tiered / s4_coalesce / s4_wave (S4 R9)')
    near = k['s5_near'] or (k['floor'] and not (k['s5_split'] or k['s5_full']))
    if k['s5_lazy'] and not near:
        out.append('s5_lazy needs the near branch (s5_branch="near" or floor with s5_branch="off") (S5 R9)')
    # R10: the two S4 period options ride on the shared path only (no implicit change of s4_shared).
    if (k['s4_day_empty'] or k['s4_dusk_range']) and not k['s4_shared']:
        out.append('s4_day_empty / s4_dusk_range require an explicit s4_shared=True (S4 R10)')
    # R10 S5 compatibility table: compact (narrow nearest intersection) and
    # prune only on the near branch, same near rule as lazy.
    if k['s5_compact'] and not near:
        out.append('s5_compact needs the near branch (S5 R10 table)')
    if k['s5_prune'] and not near:
        out.append('s5_prune needs the near branch (S5 R10 table)')
    return out


# R12: the two frozen host baselines, bound file by file (sha256 of the six host
# files M2 edits or relies on). A target must equal ONE row completely; any mix
# of files from both (or any other edit) is refused.
BASELINES = {
    'plain218': {  # D/baseline/src218
        'graphics/src/apple/trace.rs': 'b372c98bc9496ddc982bd0de1a653be0d09d507bed3bdfe0374c65157c788960',
        'graphics/src/apple/scene.rs': '8a3f7a177bdb756bd42ed8cdd4945bd27b75303938ca0fc7313d3ce1910004cc',
        'graphics/src/apple/render.rs': '0b7255fa869ecfae01d9d0e8aa4b10f0c3a34d09b927949d0a5c24beb9c27479',
        'graphics/src/apple/pipeline.rs': '59694974d7aad7d2cff0b59e8124dec45a40a9947a896ca172aedefd52bcbbc1',
        'graphics/src/apple/mod.rs': '141b5213a7b386510e00de4c33deb4d40d07b2f7dd8657c53efd283e046d59ae',
        'graphics/src/apple/lab218.rs': '49da221aaeacbb80d668cb510f3a73e4f878075751b3cad76b4f4bec47fea572',
    },
    'c03r3': {  # D/packages/dev221c/proof/src (C03 R3 inside)
        'graphics/src/apple/trace.rs': 'a086da5902ed178e9d55da1ff462b37593f5e714632aa51bc5a98cd8b9ace104',
        'graphics/src/apple/scene.rs': '24cb33e537ec0cff93c900d84b7c685992e0cb2e49dca90c3a2e5b6cf60e5016',
        'graphics/src/apple/render.rs': '6d2d5ac34bb9e507fb451c28d076edc583367db720f6f832ce41a933dffc9ba5',
        'graphics/src/apple/pipeline.rs': 'e4ebf2512cff8717156d74c5785602e2419a058f5f00b66d02c970ef180ccd8a',
        'graphics/src/apple/mod.rs': '85caa3ac0db5fec4d1164ce9d5a651311896f93e23af6eac326cb08bf2ddbb2f',
        'graphics/src/apple/lab218.rs': '2e4160488e4396698e3d4ea601d55a82afcda3c728adcbfdaddfb1ace3632da8',
    },
}


def _use_d(d=None):
    """R12: the frozen D of this call. Explicit `d` must be a real directory with
    baseline/A1.sha256 (no links); otherwise the one discovered from this
    snapshot's ancestors. Sets the module D used by every path check."""
    global D
    if d is None:
        if D is None:
            raise RuntimeError('no D: pass d= or keep the frozen tree inside a D with baseline/A1.sha256')
        return D
    p = Path(d)
    if p.is_symlink() or not (p / 'baseline/A1.sha256').is_file() or (p / 'baseline').is_symlink():
        raise RuntimeError(f'd is not a frozen D (baseline/A1.sha256 missing or linked): {p}')
    D = p.resolve()
    return D


def _work_root(work=None):
    """The ONE work root of this assembly (explicit, else D/work). M2 never
    creates or copies a work tree; it only checks that the target lies below it."""
    w = Path(work) if work is not None else D / 'work'
    if w.is_symlink():
        raise RuntimeError(f'work root is a symlink: {w}')
    w = w.resolve()
    if w != (D / 'work').resolve() and (D / 'work').resolve() not in w.parents:
        raise RuntimeError(f'work root must be D/work or below it: {w}')
    return w


def _target_problems(r, work=None):
    """Never a package, never the shared app tree, never the mother source,
    never a link jump."""
    out = []
    try:
        w = _work_root(work)
    except RuntimeError as e:
        return [str(e)]
    if w not in r.parents:
        out.append(f'assemble only into a clone below the work root {w}: {r}')
    if 'packages' in r.parts or (D / 'packages').resolve() in r.parents:
        out.append('refusing a target inside packages (07 never enters a package): ' + str(r))
    app = (D / 'work').resolve() / 'app'
    if r == app or app in r.parents:
        out.append('refusing D/work/app (shared tree); clone it first')
    mother = (D / 'baseline').resolve()
    if r == mother or mother in r.parents:
        out.append('refusing the frozen mother source as a write target')
    return out


def _bridge():
    """bridge_c03.py of this snapshot (C03 R3 pipeline edit); the file itself is
    never changed by M2."""
    import importlib.util
    import sys
    p = HERE / 'bridge_c03.py'
    if p.is_symlink() or not p.is_file():
        raise RuntimeError('bridge_c03.py missing next to M2 patch.py')
    spec = importlib.util.spec_from_file_location('s07_m2_bridge_sel', p)
    mod = importlib.util.module_from_spec(spec)
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = old
    return mod


def target(root):
    """R12 target selector: the six host files of `root` must equal one frozen
    baseline row of BASELINES completely ('plain218' = D/baseline/src218,
    'c03r3' = D/packages/dev221c/proof/src). No partial match, no mix, no
    marker heuristics. Read only."""
    r = Path(root).resolve()
    got = {}
    for rel in BASELINES['plain218']:
        p = r / rel
        if p.is_symlink() or not p.is_file():
            raise RuntimeError(f'target lacks {rel}')
        got[rel] = _sha(p)
    hits = [name for name, row in BASELINES.items() if row == got]
    if len(hits) != 1:
        near = {name: sorted(rel for rel in row if row[rel] != got[rel]) for name, row in BASELINES.items()}
        raise RuntimeError(f'host files match no frozen baseline as a whole (differing files per baseline: {near})')
    return hits[0]


def _resolve_target(root, want, pipeline):
    if want not in TARGETS:
        raise RuntimeError(f'target must be one of {TARGETS}')
    got = target(root)
    if pipeline is not None:  # bridge_c03.apply passes its own pipeline: C03 tree only
        if got != 'c03r3':
            raise RuntimeError('bridge pipeline given but the target is not the dev221c baseline')
        return got
    if want != 'auto' and want != got:
        raise RuntimeError(f'target {want} requested, tree is {got}')
    return got


def sources(src=None):
    """Source manifest of the ONE same-round frozen tree: {owner: {relative
    file: sha256}} for C02 P1 S1..S6 P2 and this M2 (tmp/ and caches excluded,
    links and escapes refused). Read only; recorded in s07_manifest.json."""
    s = _source(src)
    out = {}
    for who in ORDER + ('M2',):
        base = s / who
        out[who] = {str(Path(p).relative_to(base)): h for p, h in _payload(s, who)}
    return out


OWNER_KW = ('work', 'src', 'd')


def _owner_kw(fn, work, src):
    """R12: every owner apply gets work, src (the common input root) and d by
    name; preflight refuses an owner whose apply lacks any of them."""
    params = inspect.signature(fn).parameters
    missing = [k for k in OWNER_KW if k not in params]
    if missing:
        raise RuntimeError(f'owner apply lacks keyword(s) {missing}')
    return {'work': work, 'src': _source(src), 'd': D}


def _s4_opts(k, lean_page):
    """R18: the ONE S4 option set, every key explicit (no truthy-only pack) and
    lean_page raw, for both S4.validate_options and S4.apply."""
    return dict(tiered=k['s4_tiered'], mono_period=k['mono_period'], coalesce=k['s4_coalesce'],
                wave=k['s4_wave'], row_mask=k['s4_row_mask'], order=k['s4_order'], shared=k['s4_shared'],
                day_empty=k['s4_day_empty'], dusk_range=k['s4_dusk_range'], lean_page=lean_page)


def _head_keys(fn, prefix='', lazy_head=False, no_tail=False):
    """R24/R25 (S4/S5 R24): the two independent-head keys with the SAME value
    for every owner entry (S4 bare, S5 with 's4_'). A default-off value is
    passed only where the signature accepts it (older owner: unchanged R23
    call); an ON value REQUIRES the keyword (refused otherwise, never dropped)."""
    want = {'lazy_head': lazy_head, 'no_tail': no_tail}
    if not callable(fn):
        if lazy_head or no_tail:
            raise ValueError('owner entry missing for an enabled S4 head option')
        return {}
    params = inspect.signature(fn).parameters
    out = {}
    for n, v in want.items():
        if prefix + n in params:
            out[prefix + n] = v
        elif v:
            raise ValueError(f'{getattr(fn, "__qualname__", fn)} lacks keyword {prefix + n!r}')
    return out


def _head_code(lazy_head, no_tail):
    """R25: S4 reader_manifest header_code (0 regular, 1 lazy_head, 2 no_tail)."""
    return 1 if lazy_head else 2 if no_tail else 0


def _head_problems(k, lean_page, lazy_head, no_tail):
    """R25 strict preflight of the two S4 reader-head options (S4/S5 R24 matrix),
    before any write. Default off = the regular reader, unchanged."""
    out = []
    if type(lazy_head) is not bool or type(no_tail) is not bool:
        return ['s4_lazy_head / s4_no_tail must be strict bools (S4/S5 R24)']
    if not (lazy_head or no_tail):
        return out
    if lazy_head and no_tail:
        out.append('s4_lazy_head and s4_no_tail are mutually exclusive (S4 R24)')
    if not k['s4_shared']:
        out.append('s4_lazy_head / s4_no_tail require an explicit s4_shared=True (S4 R24)')
    if no_tail:
        if lean_page is True:
            out.append('s4_no_tail forbids an explicit s4_lean_page=True (S4 R24)')
        near = k['s5_near'] or (k['floor'] and not (k['s5_split'] or k['s5_full']))
        bad = [n for n, v in (('floor', k['floor']), ('s5_branch="near"', near), ('s5_prune', k['s5_prune']),
                              ('s5_compact', k['s5_compact']), ('s5_lazy', k['s5_lazy'])) if v]
        if bad:
            out.append(f's4_no_tail conflicts with {", ".join(bad)} (S5 R24: no near evidence without a tail)')
    if lazy_head and k['s5_split']:
        out.append('s4_lazy_head cannot ride on s5_branch="split" (pure interface)')
    # Independent recipe version key: S6 R24 algorithm_r20_code only knows the
    # lean code (0710-0712); no version is registered for a head, and a head
    # never reuses a lean code. Until S6 registers one, an enabled head is
    # refused here (and m2.rs refuses S07_HEADER != 0 as a second lock).
    # R26: S6 R25 now permits pc.algorithm(0x0710 + 4*header + lean) and S4 R25
    # host_manifest/version_tag exist, but M2 has not wired host_manifest +
    # expected_version, the per-direction S6 column check (0 or COL_ROWS only)
    # nor the runtime DIR[26..30]==0 proof for no_tail: cannot be closed, so
    # an enabled head stays refused (never under 0710-0712).
    out.append('s4_lazy_head / s4_no_tail: head recipe version, host_manifest, column and DIR[26..30] checks not wired in M2; refused')
    return out


def _dest(mod, who, r, work, src, problems):
    """R23: the owner's own read-only destination preflight (S4 / S5
    preflight_destination(root, work=, src=, d=)), run before ANY owner writes,
    after that owner's option conflicts. Missing entry or refusal rejects."""
    fn = getattr(mod, 'preflight_destination', None)
    if not callable(fn):
        problems.append(f'{who}.preflight_destination missing')
        return
    try:
        fn(r, work=_work_root(work), src=_source(src), d=D)
    except Exception as e:  # noqa: BLE001 - reported, never swallowed
        problems.append(f'{who} destination refused: {e}')


def preflight(root, src=None, target='auto', pipeline=None, work=None, d=None, s4_lean_page=None, s4_lazy_head=False, s4_no_tail=False, **keys):
    """Read only. Every reason this assembly could not run cleanly, before
    anything is written: key conflicts, target outside D/work, in packages or
    the shared app tree, not a clean 218 / dev221c baseline, missing owners /
    scripts / shipped files, owner scripts whose signature lacks a keyword this
    assembly needs, C02 without its embed point, symlinks or path escapes.
    Empty list = go. Loading an owner script executes only its top level
    (definitions; the frozen contract is no top-level side effects)."""
    try:
        _use_d(d)
    except RuntimeError as e:
        return [str(e)]
    problems = []
    try:
        k = _keys(**keys)
    except (RuntimeError, TypeError) as e:
        return [str(e)]
    problems += _conflicts(k)
    # R18/R19: S4 lean_page is passed raw (None or a strict bool); True must
    # match S4's own auto combination (validated by S4). The choice enters the
    # S6 key through solar219::S07_LEAN_PAGE (0 auto, 1 lean, 2 normal) as the
    # recipe version 0x0710 + code (R20), not quality bits nor assembly bits.
    if s4_lean_page is not None and type(s4_lean_page) is not bool:
        problems.append('s4_lean_page must be None or a strict bool (S4 R18)')
    problems += _head_problems(k, s4_lean_page, s4_lazy_head, s4_no_tail)  # R25: strict, before any write
    r = Path(root)
    if r.is_symlink():
        problems.append(f'target is a symlink: {r}')
    # R19: no link anywhere on the target path (writable destination).
    if os.path.realpath(os.path.abspath(r)) != os.path.abspath(r):
        problems.append(f'target path goes through a link: {r}')
    if Path(__file__).is_symlink():
        problems.append('M2 patch.py itself is a link; load the real file of the frozen tree')
    r = r.resolve()
    problems += _target_problems(r, work)
    try:
        _resolve_target(r, target, pipeline)
    except (RuntimeError, OSError) as e:
        problems.append(str(e))
    a = r / 'graphics/src/apple'
    for f in BASE_FILES:
        p = a / f
        if p.is_symlink() or not p.is_file():
            problems.append(f'target lacks graphics/src/apple/{f} (or it is a link)')
            continue
        # R19 (N07-R4-04): a hard link here would write into another tree.
        if p.stat().st_nlink != 1:
            problems.append(f'target graphics/src/apple/{f} is hard-linked (st_nlink != 1)')
        text = p.read_text()
        hit = [m for m in HOOK_MARKERS.get(f'graphics/src/apple/{f}', ()) if m in text]
        if hit:
            problems.append(f'target {f} already carries 07 markers: {hit[:2]}')
    if (a / 'solar219').is_symlink():
        problems.append('target solar219/ is a link')
    if (a / 'solar219').exists() and any((a / 'solar219').iterdir()):
        problems.append('target solar219/ not empty (not a clean clone)')
    try:
        s = _source(src)
        plan_steps = steps(src)
    except RuntimeError as e:
        return problems + [str(e)]
    # R14: every file read later is pinned by direct path BEFORE any write.
    _, pin_problems = pins(src)
    problems += pin_problems
    for who, (fn, kw, ships) in NEEDS.items():
        names = {Path(p).name for w, _, p, _ in plan_steps if w == who}
        script = s / who / 'patch.py'
        if script.is_file():
            # Owner scripts that pin an absolute D elsewhere would refuse (or
            # worse, target another tree) after relocation: report, never patch.
            for lit in re.findall(r'''["'](/[^"'\n]+)["']''', script.read_text()):
                p = Path(lit)
                if p.is_absolute() and str(p).startswith('/Volumes/') and D != p and D not in p.parents:
                    problems.append(f'{who}/patch.py pins a path outside this D: {lit}')
        if fn is None:
            continue
        if 'patch.py' not in names:
            problems.append(f'{who}/patch.py missing')
            continue
        try:
            mod = _load(who, src=src)
        except Exception as e:  # noqa: BLE001 - reported, never swallowed
            problems.append(f'{who}/patch.py does not load: {e!r}')
            continue
        f = getattr(mod, fn, None)
        if not callable(f):
            problems.append(f'{who}/patch.py has no {fn}()')
            continue
        params = inspect.signature(f).parameters
        missing = [n for n in OWNER_KW if n not in params]
        if missing:
            problems.append(f'{who}.{fn} lacks the R12 entry keyword(s) {missing} (work, src, d are always passed)')
        # Keywords are passed only when switched on, so an older owner script
        # stays assemblable with the key off; on, it must offer the keyword.
        extra_kw = {'S4': [('row_mask', k['s4_row_mask']), ('order', k['s4_order']), ('shared', k['s4_shared']),
                           ('day_empty', k['s4_day_empty']), ('dusk_range', k['s4_dusk_range'])],
                    'S2': [('strip_reuse', k['s2_strip_reuse'])]}.get(who, [])
        for name in kw + tuple(n for n, on in extra_kw if on):
            if name not in params:
                problems.append(f'{who}.{fn} lacks keyword {name!r} (incompatible baseline)')
        if who == 'C02':
            try:
                c02_embed(mod)
            except Exception as e:  # noqa: BLE001
                problems.append(f'C02 embed point unusable: {e}')
        if who == 'S4':
            # R18: S4's own option validator with the RAW lean_page value (None =
            # S4 auto: shared + mono_period + period bit), before any write.
            try:
                mod.validate_options(**_s4_opts(k, s4_lean_page), **_head_keys(mod.validate_options, lazy_head=s4_lazy_head, no_tail=s4_no_tail))
            except (AttributeError, TypeError, ValueError) as e:
                problems.append(f'S4 invalid options: {e}')
            # R24 (S4 R24 reader_manifest, optional): recipe bits must agree with
            # M2's S6 key: header_code 0 (regular reader; M2 opens no lazy_head /
            # no_tail head, never borrows 0710-0712) and lean_code == M2's
            # S07_LEAN_PAGE code (None 0, True 1, False 2 -> recipe 0x0710+code).
            rm = getattr(mod, 'reader_manifest', None)
            if callable(rm):
                try:
                    man = rm(**_s4_opts(k, s4_lean_page), **_head_keys(rm, lazy_head=s4_lazy_head, no_tail=s4_no_tail))
                    want = 0 if s4_lean_page is None else (1 if s4_lean_page else 2)
                    if man.get('header_code') != _head_code(s4_lazy_head, s4_no_tail):
                        problems.append(f"S4 reader_manifest header_code {man.get('header_code')!r} != M2 S07_HEADER {_head_code(s4_lazy_head, s4_no_tail)}")
                    if man.get('lean_code') != want:
                        problems.append(f"S4 reader_manifest lean_code {man.get('lean_code')!r} != M2 S07_LEAN_PAGE {want}")
                except (TypeError, ValueError) as e:
                    problems.append(f'S4 reader_manifest refused: {e}')
            _dest(mod, 'S4', r, work, src, problems)  # R23: after the option conflicts
            # R31 (N07-R30-03): the frozen R30 terminal signature is mandatory.
            if not callable(getattr(mod, 'terminal_post', None)):
                problems.append('S4 terminal_post missing (two-arm final signature)')
        if who == 'S5':
            # R17: S5's own option validator (shared with its generator), BEFORE
            # any write and before the use test; also for all-off requests.
            # Missing function or a refusal rejects the assembly.
            try:
                resolved = mod.validate_options(
                    enabled=k['floor'], outline_fence=k['outline_fence'], s5_ctx=k['s5_ctx'],
                    s5_prune=k['s5_prune'], s5_compact=k['s5_compact'],
                    s5_branch=keys.get('s5_branch', 'off'), live=k['s5_live'],
                    lazy=k['s5_lazy'], zero_mul_guard=k['zero_mul_guard'],
                    **_head_keys(getattr(mod, 'validate_options', None), 's4_', lazy_head=s4_lazy_head, no_tail=s4_no_tail),
                    **{n5: v5 for n5, v5 in (('s4_shared', k['s4_shared']), ('s4_lean_page', s4_lean_page))
                       if n5 in inspect.signature(mod.validate_options).parameters})  # R26 (S5 R25)
                if resolved not in S5_BRANCHES:
                    problems.append(f'S5 validate_options returned an unknown branch {resolved!r}')
            except (AttributeError, TypeError, ValueError) as e:
                problems.append(f'S5 invalid options: {e}')
            # R23: conflicts first (validate_options above), THEN the read-only
            # destination check, same work / src / d as the real apply.
            _dest(mod, 'S5', r, work, src, problems)
            # R31: S5 checked_split signs the independent split arm; the zero guard
            # has no place in the terminal path (refused, also with S5 off).
            if not callable(getattr(mod, 'checked_split', None)):
                problems.append('S5 checked_split missing (split arm signature)')
            if k['zero_mul_guard']:
                problems.append('zero_mul_guard refused: not part of the S4/S5 terminal signature')
            # R29 (N07-R28-06): refused before any write (assemble re-checks).
            if k['zero_mul_guard'] and callable(getattr(mod, 'checked_post', None)):
                problems.append('zero_mul_guard cannot be combined with the S5 checked_post final-library callback')
            use = (k['floor'] or k['outline_fence'] or k['s5_prune'] or k['s5_split'] or k['s5_near']
                   or k['s5_full'] or k['s5_live'] or k['s5_lazy'])
            # R30 (N07-R29-03, decision "不齐即拒"): any S5 option rewrites the on
            # libraries, and the S4 reader_post / final receipt + S5 finish /
            # checked_split joint signature over the FINAL three libraries is not
            # wired in M2, so the aggregate cannot be proven equal to the request:
            # refused before any write. Default (S5 all off) still goes through
            # checked_post + C02 check_variants. Independent heads stay refused.
            if use:
                problems.append('S5 options refused: S4/S5 three-library final signature not wired in M2')
            wf = getattr(mod, 'with_floor', None)
            if use and not callable(wf):
                problems.append('S5 with_floor unavailable')
            elif use:
                wp = inspect.signature(wf).parameters
                need = ['enabled', 'outline_fence', 's5_ctx', 's5_prune', 's5_compact']
                if k['s5_split'] or k['s5_near'] or k['s5_full']:
                    need.append('s5_branch')
                if k['s5_live']:
                    need.append('live')
                if k['s5_lazy']:
                    need.append('lazy')
                problems += [f'S5.with_floor lacks keyword {n!r}' for n in need if n not in wp]
    if not (s / 'M2' / 'm2_219.metal').is_file():
        problems.append('M2 m2_219.metal missing')
    return problems


def assemble(root, src=None, floor=False, outline_fence=False, s5_ctx=False, s4_wave=False,
             s4_coalesce=False, mono_period=False, zero_mul_guard=False, s4_tiered=False, s5_prune=False,
             s2_local_dusk=False, s3_score_cap=False, s5_compact=False, s2_page_dusk=False,
             s4_row_mask=False, s5_branch='off', s4_order=False, s5_live=False, s2_strip_reuse=False,
             s4_shared=False, s5_lazy=False, s4_day_empty=False, s4_dusk_range=False, s4_lean_page=None,
             s4_lazy_head=False, s4_no_tail=False,
             target='auto', work=None, d=None, extra=True, pipeline=None, markers=None):
    """R9 single assembly entry. Builds the 07 dev copy on a clean D/work clone
    from ONE same-round frozen tree (`src`, default: this snapshot's parent):
    every owner's apply in ORDER, then M2. `target` = auto | plain218 | c03r3:
    auto picks the C03 R3 (dev221c) pipeline edit of bridge_c03.py when every
    C03 marker is present, the plain 218 edit when none is, and refuses
    otherwise. Never a package, never D/work/app.
    Independent, default-off source switches (runtime switches are --solar07-*):
      floor / outline_fence / s5_ctx / s5_prune   S5 with_floor (s5_ctx requires floor)
      s5_branch = off|split|near|full  S5 explicit branch (with_floor s5_branch=)
      s4_tiered | s4_wave | s4_coalesce, mono_period  S4 apply keys (mutually exclusive)
      s4_row_mask                      S4 apply(row_mask=…); host --solar07-rows needs it
      s2_local_dusk / s2_page_dusk     S2 apply(local_dusk=…, page_dusk=…)
      s3_score_cap                     S3 apply(score_cap=…); host drops direct/runs/quad2
      zero_mul_guard                   M2 zero-weight gate (bit-exact ±0)
      s4_order                         S4 apply(order=…)
      s5_live                          S5 with_floor(live=…)
      s2_strip_reuse                   S2 apply(strip_reuse=…), needs s2_page_dusk
      s4_shared                        R9 S4 apply(shared=…): one common header/coarse read
      s5_lazy                          R9 S5 with_floor(lazy=…): allMin read only when needed
      s4_day_empty / s4_dusk_range     R10 S4 apply(day_empty=…, dusk_range=…); need s4_shared=True
    work = the work root (explicit; default D/work); src = the same-round frozen tree.
    Always: C02 site_block is the town_sun embed (unique domain gate, origin
    lifted once, A return line untouched); owner scripts get work=D/'work'
    when their apply accepts it. preflight() runs first; any problem raises
    before the first write. Keys go to the manifest and solar219::S07_ASSEMBLY.
    Returns the step list with fingerprints."""
    kw = dict(floor=floor, outline_fence=outline_fence, s5_ctx=s5_ctx, s4_wave=s4_wave,
              s4_coalesce=s4_coalesce, mono_period=mono_period, zero_mul_guard=zero_mul_guard,
              s4_tiered=s4_tiered, s5_prune=s5_prune, s2_local_dusk=s2_local_dusk,
              s3_score_cap=s3_score_cap, s5_compact=s5_compact, s2_page_dusk=s2_page_dusk,
              s4_row_mask=s4_row_mask, s5_branch=s5_branch, s4_order=s4_order, s5_live=s5_live,
              s2_strip_reuse=s2_strip_reuse, s4_shared=s4_shared, s5_lazy=s5_lazy,
              s4_day_empty=s4_day_empty, s4_dusk_range=s4_dusk_range)
    # R22 (N07-R14-11): resolve the frozen D first, then pin (pins and all path
    # checks below use the same D).
    _use_d(d)
    # R14: pin every read file by direct path before preflight; recheck below.
    pinned0, _ = pins(src)
    problems = preflight(root, src, target=target, pipeline=pipeline, work=work, d=d, s4_lean_page=s4_lean_page,
                         s4_lazy_head=s4_lazy_head, s4_no_tail=s4_no_tail, **kw)
    if problems:
        raise RuntimeError('preflight refused:\n  ' + '\n  '.join(problems))
    keys = _keys(**kw)
    r = Path(root).resolve()
    w = _work_root(work)
    chosen = _resolve_target(r, target, pipeline)
    if chosen == 'c03r3' and pipeline is None:
        b = _bridge()
        pipeline, markers = b.pipeline_c03, b.PIPELINE_MARKERS
    manifest_sources = sources(src)
    plan_steps = steps(src)
    if pins(src)[0] != pinned0:
        raise RuntimeError('a pinned source file changed between preflight and assembly')
    # R14: refusal or failure after the first write restores the original copy
    # (host files byte for byte, solar219/ removed when it did not exist).
    snap = _snapshot(r)
    try:
        s5 = None
        embed = None
        s4_msl = None  # R26: S4 reader_manifest msl_sha256 (S5 checked_post binds the real S4 fragment)
        s4mod = None  # R31
        c02mod = None  # R31
        for who in ORDER:
            _recheck(plan_steps, who)
            own = [x for x in plan_steps if x[0] == who]
            if any(a == 'apply' for _, a, _, _ in own):
                mod = _load(who, src=src)
                wk = _owner_kw(mod.apply, w, src)
                if who == 'S4':
                    # R18: every S4 key explicit and lean_page raw (same set as preflight).
                    mod.apply(r, **_s4_opts(keys, s4_lean_page), **_head_keys(mod.apply, lazy_head=s4_lazy_head, no_tail=s4_no_tail), **wk)
                    rm = getattr(mod, 'reader_manifest', None)
                    if callable(rm):
                        s4_msl = rm(**_s4_opts(keys, s4_lean_page), **_head_keys(rm, lazy_head=s4_lazy_head, no_tail=s4_no_tail)).get('msl_sha256')
                elif who == 'S2':
                    rk = {'strip_reuse': True} if s2_strip_reuse else {}
                    mod.apply(r, local_dusk=s2_local_dusk, page_dusk=s2_page_dusk, **rk, **wk)
                elif who == 'S3':
                    mod.apply(r, score_cap=s3_score_cap, **wk)
                else:
                    mod.apply(r, **wk)
                if who == 'S4':
                    s4mod = mod  # R31: the same S4 module signs the final arms
                if who == 'S5':
                    s5 = mod
                if who == 'C02':
                    embed = c02_embed(mod)
                    c02mod = mod  # R31
            else:
                for _, action, path, _ in own:
                    if action != 'stage':
                        continue
                    dst = r / 'graphics/src/apple/solar219' / Path(path).name
                    dst.parent.mkdir(exist_ok=True)
                    with dst.open('xb') as f:
                        f.write(Path(path).read_bytes())
        if embed is None:
            raise RuntimeError('C02 embed point not loaded')
        # S5: live or lazy alone already change the branch inside S5, so they count as use.
        use_s5 = floor or outline_fence or s5_prune or s5_branch != 'off' or s5_live or s5_lazy
        if use_s5 and (s5 is None or not hasattr(s5, 'with_floor')):
            raise RuntimeError('S5 with_floor unavailable')
        # R31 (N07-R30-03, S4/S5 R30 frozen): the ONE final callback is S4
        # terminal_post over the ORIGINAL 24-key request and the raw lean_page
        # tri-state; the old per-library checked_post / with_floor / zero-guard
        # post is deleted (no double call). It also runs with S5 all off (the
        # tables are still read). zero_mul_guard and s5_ctx are refused inside.
        # Both arms are signed once, before writing, by post.finish_arms in apply.
        tp = getattr(s4mod, 'terminal_post', None)
        if not callable(tp) or s5 is None or c02mod is None:
            raise RuntimeError('S4 terminal_post / S5 / C02 unavailable: 07 not assembled')
        post = tp(keys=keys, lean_page=s4_lean_page, s4=s4mod, s5=s5, c02=c02mod,
                  manifest_sources=manifest_sources)
        if not callable(getattr(post, 'finish_arms', None)) or getattr(post, 'allow_a', True):
            raise RuntimeError('S4 terminal_post lacks finish_arms / allow_a=False')

        _recheck(plan_steps, 'M2')
        # S4 text = the file S4's apply just landed (default or a variant path), so
        # the variants and solar219/sun219.metal never diverge (N07-R3-06).
        apply(r, s4=None, extra=extra, work=w, post=post, post_name=keys,
              pipeline=pipeline, markers=markers, embed=embed, sources_manifest=manifest_sources,
              target_name=chosen, s4_lean_page=s4_lean_page, s4_header=_head_code(s4_lazy_head, s4_no_tail))
        _recheck(plan_steps)
    except BaseException:
        _restore(r, snap)
        raise
    return plan_steps
