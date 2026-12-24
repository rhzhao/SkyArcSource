"""07 C02 light semantics v9 + shadow07 + admit07 (R02 R27). No top-level side effects.
No hard-coded D: D is the explicit `d` argument, else discovered ONLY among this file's
ancestors (a frozen tree holding baseline/A1.sha256), else refused. Payloads are read
ONLY from this file's own directory (the same-round source; `src` must point to the
input root whose C02/ is this directory) and verified by sha256 before any use.
NOT executed in R3-R12 (static rounds).

M2's ONE embed point is site_block(lookup) (template also in m2_embed()['site_block']):
it lifts the origin once (l07_origin), applies the single folded domain gate
(l07_site_open), keeps the city_query line verbatim (S5 anchor) and A's return line
untouched. check_site(lib, a_lib=None) is the static same-source check of the fully
assembled library (accepts pure A and every S5 variant; rejects double lift, reassigned
_e57 / o07, a foreign direction or a missing gate).

check_variants(libs, a_lib, sources=None, fingerprints=None, pool_check=None) -> dict   (R24/R25: real 218 + every S5 variant, same town_sun query and final expression)
transform(src, mode='on', near=True, fast_ret=False) -> str   (C02 standalone reference)
apply(root, *, work=None, src=None, d=None) -> list            (M2 `_owner_kw` contract)
"""
import hashlib
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
# R19 (N07-R4-04): the script's own path as given, NOT resolved, for the symlink pre-check.
_SELF = Path(os.path.abspath(__file__))


def _self_check():
    """Refuse before anything else if this script or any directory above it is a
    symlink (checked on the unresolved path, so a link can never redirect HERE)."""
    for q in (_SELF, *_SELF.parents):
        if q.is_symlink():
            raise RuntimeError('C02: script path goes through a symlink: %s' % q)
    if _SELF.resolve().parent != HERE:
        raise RuntimeError('C02: script location changed since import')

# sha256 of the payload files that must sit next to this script (N07-R3-01).
PAYLOAD = {
    'light07.rs': '94049dae46c7619ff01dda60a35449af4db4659f5f3bbec34bd71372d9a52a20',
    'light07.metal': '6f59d1288ad6197235ee3489964bae950474a61263ace81297bc40c7cf353c23',
    'shadow07.rs': '79ddeb3671b196ee0172445c8232c81d4a089d7dfa680577158609f337f96a17',
    'admit07.rs': 'a1b4b949b73f26cb69aadebdc882109a6a880ee8764e2f977c033b625f605ba0',
}
SHIPPED = ('light07.rs', 'shadow07.rs', 'admit07.rs', 'light07.metal')
FAST_RET = '    return l07_direct_fast(c07, _e60.d, dist_5);\n'
ORIGIN = '    const metal::float3 o07 = l07_origin(p_24);\n'
GATE = 'l07_site_open(o07, _e57, g.optics.x, dist_5)'
QUERY_LINE = ('        _e60 = city_query(o07, _e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, '
              '_buffer_sizes);\n')
# R9: M2's one embed point, structurally identical to M2 R8 town_block; {LOOKUP} is the
# S4/M2 lookup call (must use o07, must not lift again).
SITE_BLOCK = (ORIGIN +
              '    const int c07 = ' + GATE + ' ? ({LOOKUP}) : -1;\n'
              '    CityHit _e60 = CityHit {1150.0, {}, metal::float3(0.0), metal::float4(0.0)};\n'
              '    if (c07 == 2) {\n'
              '        _e60.d = 0.58;\n'
              '    } else if (c07 != 1) {\n'
              + QUERY_LINE +
              '    }\n')
NEAR_ONLY_CALL = 'nativeHit(o07, _e57.xyz, 1150.0, 0.58, nativeScene)'

SITE = ('    CityHit _e60 = city_query(p_24 + metal::float3(0.0, 0.12, 0.0), _e57.xyz, 1150.0, true, g, '
        'nativeScene, surfaceColors, _buffer_sizes);\n')
RET = ('    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d))) * '
       '(1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));\n')
HEAD = 'float town_sun(\n'
EARLY = '    bool _e2 = no_direct_sun(g);\n    if (_e2) {\n        return 1.0;\n    }\n'
NATIVE_HIT = 'metal::float2 nativeHit(\n'
MISS = '{}, metal::float3(0.0), metal::float4(0.0)}'
NATIVE = ('hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night')
MANIFEST = Path('baseline') / 'A1.sha256'


def _one(s, old, new):
    n = s.count(old)
    if n != 1:
        raise RuntimeError('C02 anchor drift (%d): %r' % (n, old[:80]))
    return s.replace(old, new)


# ---------------------------------------------------------------------------
# D / work / src resolution (no hard-coded paths)

def _is_d(p):
    m = p / MANIFEST
    return p.is_dir() and not p.is_symlink() and m.is_file() and not m.is_symlink()


def resolve_d(d=None):
    """Explicit d (must hold baseline/A1.sha256), else the nearest such ancestor of this
    file, else refuse. Symlinks refused."""
    if d is not None:
        p = Path(d)
        if p.is_symlink():
            raise RuntimeError('C02: d is a symlink: %s' % p)
        p = p.resolve()
        if not _is_d(p):
            raise RuntimeError('C02: d is not a frozen D (no baseline/A1.sha256): %s' % p)
        return p
    for p in HERE.parents:
        if _is_d(p):
            return p.resolve()
    raise RuntimeError('C02: no D given and none found among the ancestors of %s' % HERE)


def resolve_work(dd, work=None):
    """D/work or a directory below it; nothing else."""
    base = (dd / 'work').resolve()
    w = Path(work) if work is not None else dd / 'work'
    if w.is_symlink():
        raise RuntimeError('C02: work root is a symlink: %s' % w)
    w = w.resolve()
    if w != base and base not in w.parents:
        raise RuntimeError('C02: work root must be D/work or below it: %s' % w)
    return w


def resolve_source(src=None):
    """The same-round source: `src` is the input root, its C02/ must be this directory."""
    _self_check()
    if src is None:
        return HERE
    s = Path(src)
    if s.is_symlink():
        raise RuntimeError('C02: src is a symlink: %s' % s)
    c = s.resolve() / 'C02'
    if c.is_symlink() or not c.is_dir() or c.resolve() != HERE:
        raise RuntimeError('C02: src/C02 is not this same-round directory: %s' % c)
    return HERE


def payload(name, base=HERE):
    """Read one payload file from the same-round directory after link and hash checks."""
    _self_check()
    if name not in PAYLOAD:
        raise RuntimeError('C02 unknown payload %r' % name)
    if Path(base).resolve() != HERE:
        raise RuntimeError('C02 payload base must be this same-round directory')
    p = HERE / name
    if p.is_symlink() or not p.is_file() or p.resolve().parent != HERE:
        raise RuntimeError('C02 payload must be a regular file in %s: %s' % (HERE, name))
    if p.stat().st_nlink != 1:
        # R19: same rule as S1/S2/S3/S4/S6 (N07-R4-04)
        raise RuntimeError('C02 payload is hard-linked (st_nlink != 1): %s' % name)
    data = p.read_bytes()
    if hashlib.sha256(data).hexdigest() != PAYLOAD[name]:
        raise RuntimeError('C02 payload hash mismatch: %s' % name)
    return data.decode('utf-8')


# ---------------------------------------------------------------------------
# MSL pieces

def gate(cert, near=True):
    nearest = ('    } else if (c07 == 3) {\n'
               '        metal::float2 h07 = nativeHit(o07, _e57.xyz, 1150.0, 0.58, nativeScene);\n'
               '        _e60 = CityHit {h07.x, ' + MISS + ';\n') if near else ''
    return (ORIGIN +
            '    // C02 v9: one folded bit gate. RT positive finite > 0.5; sun.w positive normal\n'
            '    // (no_direct_sun above, subnormal w excluded); sun.xz +-0/normal, sun.y positive normal;\n'
            '    // view distance +0..3250 finite (dist > 3250 already returned above); |o07| < 32768.\n'
            '    int c07 = ' + GATE + ' ? (' + cert + ') : -1;\n'
            '    CityHit _e60;\n'
            '    if (c07 == 1) {\n'
            '        _e60 = CityHit {1150.0, ' + MISS + ';\n'
            '    } else if (c07 == 2) {\n'
            '        _e60 = CityHit {L07_DARK_D, ' + MISS + ';\n'
            + nearest +
            '    } else {\n'
            '        _e60 = city_query(o07, _e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);\n'
            '    }\n')


# R27 (J07-R26-02, parallel trial, default off): a period-specialised library consults
# its table only for its own period; the opposite period yields 0 (unresolved) and the
# same library's original city_query runs. The period is the uniform sun.w bit test (the
# C02 blocks selector), never the library name or sun.y. 0 = both (unchanged).
PERIOD_EXPR = {
    1: '(as_type<uint>(_e57.w) > 0x3f000000u)',
    2: '(as_type<uint>(_e57.w) <= 0x3f000000u)',
}


def site_block(lookup, period=0):
    """R9: the one text M2 embeds in place of its town_block. `lookup` is the S4/M2
    lookup call; it must read the already lifted `o07` and must not lift again.
    R27: period 1 (Day) / 2 (Dusk) wraps the lookup as `EXPR ? (lookup) : 0`."""
    if not isinstance(lookup, str) or 'o07' not in lookup or '0.12' in lookup or '\n' in lookup:
        raise ValueError('C02 site_block: lookup must use o07, must not add 0.12, one line')
    if period not in (0, 1, 2):
        raise ValueError('C02 site_block: period must be 0, 1 or 2')
    if period:
        lookup = PERIOD_EXPR[period] + ' ? (' + lookup + ') : 0'
    return SITE_BLOCK.replace('{LOOKUP}', lookup)


def _check_period(name, body):
    """R27: at most one period guard, exactly in PERIOD_EXPR form, in front of the
    lookup; any other period test inside town_sun (sun.y, a name) is refused."""
    n = sum(body.count(e) for e in PERIOD_EXPR.values())
    if n > 1:
        raise RuntimeError('C02 check_variants: %s: more than one period guard' % name)
    if n == 1 and not any((e + ' ? (') in body for e in PERIOD_EXPR.values()):
        raise RuntimeError('C02 check_variants: %s: period guard not in front of the lookup' % name)
    stray = len(re.findall(r'0x3f000000u?', body)) - n
    if stray > 0:
        raise RuntimeError('C02 check_variants: %s: a period test outside PERIOD_EXPR' % name)
    return n


_NONCODE = re.compile(r'''//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*' ''', re.DOTALL | re.VERBOSE)


def _mask(s):
    """Comments and string literals blanked, lengths and newlines kept (S5 rule)."""
    return _NONCODE.sub(lambda m: re.sub(r'[^\n]', ' ', m.group(0)), s)


def _town_sun(lib):
    if not isinstance(lib, str) or lib.count(HEAD) != 1:
        raise RuntimeError('C02 check_site: town_sun not found exactly once')
    body = lib[lib.index(HEAD):]
    end = body.find('\n}\n')
    if end < 0:
        raise RuntimeError('C02 check_site: town_sun has no end')
    return body[:end]


def check_site(lib, a_lib=None):
    """R12 static same-source check on the FULLY assembled library (after M2 and S5).
    Returns 'A' (pure original town_sun; byte-identical to a_lib's when given) or 'site'.
    Raises RuntimeError on any drift. Pure: no file access, no state."""
    raw = _town_sun(lib)
    body = _mask(raw)
    if 'o07' not in body and 'l07_' not in body:
        # recipe all off / S5 split: A, item by item
        if raw.count(SITE.strip()) != 1 or raw.count(RET.strip()) != 1:
            raise RuntimeError('C02 check_site: neither the C02 site nor the original A site')
        if a_lib is not None and _town_sun(a_lib) != raw:
            raise RuntimeError('C02 check_site: A town_sun differs from the frozen A1 text')
        return 'A'
    once = ('metal::float4 _e57 = g.sun;', ORIGIN.strip(), GATE)
    for k in once:
        if body.count(k) != 1:
            raise RuntimeError('C02 check_site: expected exactly once: %r' % k)
    if re.search(r'(?<![\d.])0\.12(?!\d)', body):
        raise RuntimeError('C02 check_site: origin lifted more than once (extra 0.12)')
    if len(re.findall(r'\b_e57\s*=(?!=)', body)) != 1:
        raise RuntimeError('C02 check_site: _e57 (uniform sun) reassigned')
    if len(re.findall(r'\bo07\s*=(?!=)', body)) != 1:
        raise RuntimeError('C02 check_site: o07 reassigned')
    nxt = re.findall(r'\bo07\s*,\s*([A-Za-z_][A-Za-z0-9_.]*)', body)
    if not nxt or any(a not in ('_e57.xyz', '_e57') for a in nxt) or nxt.count('_e57') != 1:
        raise RuntimeError('C02 check_site: a call pairs o07 with another direction: %r' % nxt)
    q = re.findall(r'\bcity_query\(\s*([^,()]+?)\s*,\s*([^,()]+?)\s*,', body)
    if not (1 <= len(q) <= 2) or any(pair != ('o07', '_e57.xyz') for pair in q):
        raise RuntimeError('C02 check_site: city_query must take (o07, _e57.xyz), 1-2 times: %r' % q)
    if 'city_query(p_24' in body:
        raise RuntimeError('C02 check_site: original lifted query left beside the site')
    return 'site'


# R24: every ray query reachable from town_sun keeps A's limits; the final expression
# exists once, only in town_sun. Arguments with parentheses never match: conservative.
_RAY_ARGS = {
    'nativeHit': re.compile(r'\bnativeHit\(\s*[^,()]+?\s*,\s*[^,()]+?\s*,\s*1150\.0\s*,\s*0\.58\s*,'),
    'city_query': re.compile(r'\bcity_query\(\s*[^,()]+?\s*,\s*[^,()]+?\s*,\s*1150\.0\s*,\s*true\s*,'),
}
_FORBIDDEN_IN_HELPER = (
    (re.compile(r'\bsmoothstep\b'), 'a second fade'),
    (re.compile(r'(?<![\d.])0\.94(?![\d])'), 'a second shadow strength'),
    (re.compile(r'(?<![\d.])0\.12(?![\d])'), 'a second origin lift'),
)


_KEYWORDS = frozenset(('if', 'for', 'while', 'switch', 'return', 'sizeof', 'defined', 'do', 'else'))


def _match(code, i, open_ch, close_ch):
    depth = 0
    for j in range(i, len(code)):
        if code[j] == open_ch:
            depth += 1
        elif code[j] == close_ch:
            depth -= 1
            if depth == 0:
                return j
    raise RuntimeError('C02 check_variants: unbalanced %s' % open_ch)


def _fn_bodies(code, name):
    """Every definition body of `name` in masked code (all #if arms: conservative)."""
    out = []
    for m in re.finditer(r'(?m)^[^\n;{}]*\b%s\s*\(' % re.escape(name), code):
        close = _match(code, m.end() - 1, '(', ')')
        k = close + 1
        while k < len(code) and code[k].isspace():
            k += 1
        if k < len(code) and code[k] == '{':
            out.append(code[k:_match(code, k, '{', '}') + 1])
    return out


def _check_rays(where, body):
    for fn, pat in _RAY_ARGS.items():
        if len(pat.findall(body)) != len(re.findall(r'\b%s\s*\(' % fn, body)):
            raise RuntimeError('C02 check_variants: %s: %s with another tMax / tMin / flag' % (where, fn))


def _norm(text):
    return ' '.join(text.split())


def _origin(hb, base, registered):
    """'A' = identical text exists in the frozen baseline (legal, never re-judged);
    'S' = verbatim from a digest-checked S4 / S5 source; 'new' otherwise."""
    n = _norm(hb)
    if n in base:
        return 'A'
    if any(n in r for r in registered):
        return 'S'
    return 'new'


def _check_helpers(name, code, body, base='', registered=()):
    """Transitively every lib-defined function called from town_sun except A's own
    ray functions (city_query, nativeHit) and C02's l07_* (checked by hash).
    R25: baseline-identical helpers are skipped; S4 / S5 registered helpers keep only
    the ray-limit check; new text gets the ray check and the forbidden list."""
    seen = set()
    todo = [body]
    while todo:
        b = todo.pop()
        for fn in sorted(set(re.findall(r'\b([A-Za-z_]\w*)\s*\(', b))):
            if fn in seen or fn in _RAY_ARGS or fn in _KEYWORDS or fn.startswith('l07_') or fn == 'town_sun':
                continue
            seen.add(fn)
            for hb in _fn_bodies(code, fn):
                where = '%s:%s' % (name, fn)
                kind = _origin(hb, base, registered)
                if kind == 'A':
                    continue
                _check_rays(where, hb)
                if kind == 'new':
                    for pat, what in _FORBIDDEN_IN_HELPER:
                        if pat.search(hb):
                            raise RuntimeError('C02 check_variants: %s: %s' % (where, what))
                todo.append(hb)
    return sorted(seen)


def _registered(sources, fingerprints):
    """R25: S4 source_fingerprints() (seven + patch.py) and S5 source_fingerprints()
    (residual07, enumerate07 + patch.py), merged by M2; every given text must hash to
    its registered digest. Returns the masked, whitespace-normalised texts."""
    if not sources:
        return ()
    if not isinstance(fingerprints, dict):
        raise RuntimeError('C02 check_variants: sources need the S4 / S5 fingerprints')
    out = []
    for fname in sorted(sources):
        text = sources[fname]
        want = fingerprints.get(fname)
        if want is None or hashlib.sha256(text.encode('utf-8')).hexdigest() != want:
            raise RuntimeError('C02 check_variants: source not registered or drifted: %s' % fname)
        out.append(_norm(_mask(text)))
    return tuple(out)


def check_variants(libs, a_lib, sources=None, fingerprints=None, pool_check=None):
    """R24: the real 218 library and every S5 variant (enumerate07 / residual07 and their
    assembled forms), each FULLY assembled, against the frozen A1 text. Per library:
    check_site; the final expression (A's return or the fast_ret switch) exactly once and
    only in town_sun; every reachable ray query with A's 1150 / 0.58 / true; no new
    helper with a second fade, strength or lift.
    R25: helpers identical to a_lib are legal baseline text (not re-judged); helpers taken
    verbatim from digest-checked S4 / S5 sources keep only the ray check; a library that
    reads POOL (s4_slot_address07 or pool07 in town_sun) needs S5's own check passed in
    as pool_check(lib) -> bool, else it is refused. Returns {name: 'A' | 'site'}.
    Pure, NOT run."""
    if not isinstance(a_lib, str) or not libs:
        raise RuntimeError('C02 check_variants: a_lib and at least one library are required')
    base = _norm(_mask(a_lib))
    registered = _registered(sources, fingerprints)
    out = {}
    for name in sorted(libs):
        lib = libs[name]
        kind = check_site(lib, a_lib)
        raw = _town_sun(lib)
        if raw.count(RET.strip()) + raw.count(FAST_RET.strip()) != 1:
            raise RuntimeError('C02 check_variants: %s: final expression not exactly once' % name)
        code = _mask(lib)
        body = _mask(raw)
        if kind == 'site':
            _check_rays(name + ':town_sun', body)
        if 's4_slot_address07' in code or re.search(r'\bpool07\b', body):
            if pool_check is None or not pool_check(lib):
                raise RuntimeError('C02 check_variants: %s: POOL not proven by the S5 check' % name)
        _check_period(name, body)
        _check_helpers(name, code, body, base, registered)
        out[name] = kind
    return out


def m2_embed():
    """R7: everything M2 needs to embed C02 in its own single rewrite, as data.
    Same strings as Rust admit07::M2_CONTRACT. 'header' is the hash-checked
    light07.metal (insert once before town_sun). The default trunk keeps 'direct_a_line'
    (A's return) untouched; 'fast_ret_line' is an independent switch applied after S5
    and before the zero-weight gate."""
    return {
        'header': payload('light07.metal'),
        'site_block': SITE_BLOCK,
        'origin_line': ORIGIN,
        'gate': GATE,
        'direct_a_line': RET,
        'fast_ret_line': FAST_RET,
        'fast_ret_default': False,
        'lit_d': '1150.0',
        'dark_d': 'L07_DARK_D',
        'near_only_call': NEAR_ONLY_CALL,
        'blocks_component': 2,
        'lights_must_equal_publisher': True,
        'main_pass_required': True,
    }


def transform(src, mode='on', near=True, fast_ret=False):
    if mode == 'off':
        return src
    if mode not in ('split', 'on'):
        raise ValueError(mode)
    if 'l07_' in src or 'L07_' in src:
        raise RuntimeError('C02 already applied')
    if SITE not in src:
        return src  # apple / post: no native shadow site
    if src.count(RET) != 1 or src.count(HEAD) != 1 or src.count(NATIVE_HIT) != 1:
        raise RuntimeError('C02 town_sun shape drift')
    body = src[src.index(HEAD):]
    body = body[:body.index('\n}\n')]
    if EARLY not in body or body.index(EARLY) > body.index(SITE):
        raise RuntimeError('C02 no_direct_sun early-out must precede the site')
    if src.index(NATIVE_HIT) > src.index(HEAD):
        raise RuntimeError('C02 nativeHit must be declared before town_sun')
    header = payload('light07.metal')
    s = _one(src, HEAD, header + HEAD)
    s = _one(s, SITE, gate('-1' if mode == 'split' else 'L07_CERT(o07, _e57.xyz)', bool(near)))
    if fast_ret:
        # only the town_sun return line; c07 is declared above it in the same scope
        s = _one(s, RET, FAST_RET)
        assert s.count(RET) == 0 and s.count(FAST_RET) == 1
    else:
        assert s.count(RET) == 1
    assert s.count('tracer.intersect(') == src.count('tracer.intersect(')
    assert s.count('[[buffer(') == src.count('[[buffer(')
    return s


# ---------------------------------------------------------------------------
# apply: M2 `_owner_kw` contract

def apply(root, *, work=None, src=None, d=None):
    """Write the four C02 payloads as NEW files into root/graphics/src/apple/solar219.
    root: a private copy strictly below work (D/work or below), never D/work/app, never
    packages or baseline. d: frozen D (explicit, else discovered among ancestors, else
    refused). src: the same-round input root whose C02/ is this directory."""
    _self_check()  # R19: before resolving anything
    dd = resolve_d(d)
    w = resolve_work(dd, work)
    base = resolve_source(src)
    raw = Path(root)
    if raw.is_symlink():
        raise RuntimeError('C02 root must not be a symlink: %s' % raw)
    # R21 (N07-R9-08 / N07-R10-09): no symlink anywhere on the unresolved absolute path
    # of root (e.g. D/work/sym/clone), checked before resolving and before any write.
    ra = Path(os.path.abspath(str(raw)))
    for q in (ra, *ra.parents):
        if q.is_symlink():
            raise RuntimeError('C02 root path goes through a symlink: %s' % q)
    r = raw.resolve()
    # R19: every writable component below root must be a real directory (no soft link);
    # all checks happen before the first write.
    for comp in (r / 'graphics', r / 'graphics/src', r / 'graphics/src/apple',
                 r / 'graphics/src/apple/solar219'):
        if comp.is_symlink():
            raise RuntimeError('C02 writable path component is a symlink: %s' % comp)
    if w not in r.parents:
        raise RuntimeError('C02 apply only on a private copy strictly below the work root: %s' % r)
    app = (dd / 'work' / 'app').resolve()
    for banned in (app, (dd / 'packages').resolve(), (dd / 'baseline').resolve()):
        if r == banned or banned in r.parents:
            raise RuntimeError('C02 refuses to write into %s' % banned)
    a = r / 'graphics/src/apple'
    if a.is_symlink() or not a.is_dir() or a.resolve() != a:
        raise RuntimeError('not a SkyArc source clone (or symlinked): %s' % a)
    folder = a / 'solar219'
    if folder.is_symlink():
        raise RuntimeError('C02 solar219 must not be a symlink')
    data = {name: payload(name, base) for name in SHIPPED}
    out = []
    for name in SHIPPED:
        dst = folder / name
        if dst.exists() or dst.is_symlink():
            raise RuntimeError('C02 already applied: %s' % dst)
        out.append(dst)
    folder.mkdir(exist_ok=True)
    if folder.resolve() != folder or r not in folder.resolve().parents:
        raise RuntimeError('C02 target escapes root: %s' % folder)
    for dst in out:
        dst.write_text(data[dst.name])
    return out
