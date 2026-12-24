"""S1-3, offline: is every library that native03 or x04 has run, or will run in the queue, of the right period?
Text only, reads files, starts nothing. Closes the old hosts for these exact digests without a rebuild.

taskpolicy -b python3 -B period.py          writes libraries.tsv beside this file, which frames.py needs.
                                            If anything is wrong: refused.tsv, and no libraries.tsv

Daylight F spells zero as 0.0 and never uses 0.0f or 0.24f. Freezing a period writes exactly those two.
So in a daylight file one such token, anywhere and under any name or spacing, is a frozen value.
  D1 no 0.0f and no 0.24f in code    D2 every live global at least as often as in F
  D3 the clear dusk partner is exactly this text with the three globals replaced
  D4 no new variable that is just a plain 0.24, and none that is a plain 0.0 for good. That would be the
     other way to hide a frozen value. A 0.0 that the same function assigns again is a normal start value
  K1 clear dusk: no live global      K2 both frozen literals at least as often as in F
Files that exist for one period only are listed. D3 cannot apply to them, the other rules do.
"""
from pathlib import Path
import hashlib, json, re, sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
M = HERE.parents[2]
sys.path.insert(0, str(M / 'tools'))
F = M / 'work/host3/graphics/src/apple/bench219/F'
PIN = ('d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378', '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc')
NAMES = ('daylight', 'clear_dusk')
LIVE = (('g.sun.w', '0.24f'), ('g.climate.x', '0.0f'), ('g.atmosphere.x', '0.0f'))
FROZEN = {k: re.compile(r'(?<![\w.])' + k.replace('.', r'\.') + r'(?!\w)') for k in ('0.24f', '0.0f')}
PLAIN = re.compile(r'\b(?:float|half|auto)\s+(\w+)\s*=\s*[({\s]*(?:float|half)?[({\s]*0?\.(240*|0+)[fh]?[)}\s]*;')
# Kept in step with tools/screen-series.sh, which plan() checks.
QUEUE = {'a': 'a_R2N a_R2W a_R2C a_W1', 'b': 'W0 W1 B1 Bm', 'c': 'C2n C2 C2help', 'd': 'DB0 DB DR DN', 'xi': 'XI0 XI XI2', 'x': 'XB XC XD X1 X2',
         'wide': 'A0 A1 a_P1 a_W1', 'low': 'Wn Wm Wbn Wb', 'narrow': 'a_R2P a_R2C'}
SCREEN = ['arms=("$ref" "$ref")', 'for method in "${tech[@]}";do arms+=("$method" "$ref");done',
          'for ((i=${#tech[@]}-1;i>=0;i--));do arms+=("${tech[i]}" "$ref");done', 'arms+=("$ref")']
# tools/helper-bracket.sh writes this series by hand. Its names are seqhelp0 and seqhelp1.
CALL = 'bash tools/seq.sh "$name" "$p" native03 211 610 time '
HELP = 'F F C2helpn F C2help F C2help F C2helpn F F'.split()
sha = lambda b: hashlib.sha256(b).hexdigest()


def code(t): return re.sub(r'//[^\n]*|/\*.*?\*/', ' ', t, flags=re.S)


def dusk_of(t):
    for a, b in LIVE: t = t.replace(a, b)
    return t


def constants(t, known):
    """New lines of t whose variable never becomes anything but 0.24 or 0.0."""
    out = []
    for m in PLAIN.finditer(t):
        line = t[t.rfind('\n', 0, m.start()) + 1:m.end()].strip()
        rest = t[m.end():t.find('\n}', m.end())]
        if line not in known and (m[2].startswith('24') or not re.search(rf'(?<![\w.]){m[1]}\s*[-+*/]?=[^=]', rest)): out.append(line)
    return out


def tags(k, period):
    if k == 'help': return ['C2helpn', 'C2help']
    out = QUEUE[k].split()
    return out[1:] if k == 'wide' and period else out


def order(k, period):
    """Arms of seq<k><period>: two F, each candidate in a bracket of its own, the same way back, two F."""
    ref, t = 'XF' if k == 'x' else 'F', tags(k, period)
    return [ref, ref, *[x for a in t for x in (a, ref)], *[x for a in t[::-1] for x in (a, ref)], ref]


def lines(text): return [l.strip() for l in text.splitlines() if l.strip() and not l.strip().startswith('#')]


def screen(text):
    """tools/screen-series.sh still builds the arms that order() states."""
    for k, v in QUEUE.items(): assert re.search(rf'^\s*{k}\) tech=\({re.escape(v)}\)', text, re.M), f'screen-series.sh changed: {k}'
    assert 'if [ "$period" = 1 ];then tech=(A1 a_P1 a_W1);fi' in text and '211 610 time "${arms[@]}"' in text
    assert text.count('tech=(') == len(QUEUE) + 1, 'screen-series.sh has a list that QUEUE does not know'
    ls = lines(text)
    assert [l for l in ls if re.search(r'arms\+?=', l)] == SCREEN and 'series=seq$k$period' in ls, 'screen-series.sh builds other arms'
    assert not re.search(r'\b(e_)?(Wcn?|Bcn?)\b', text), 'the queue names a cleanfb tag'


def helper(text):
    """tools/helper-bracket.sh word by word: one call, seqhelp0 and seqhelp1, these eleven arms. Returns them."""
    ls = lines(text)
    assert 'for p in "$@";do' in ls and [l for l in ls if re.search(r'\bname=', l)] == ['name=seqhelp$p'], 'helper-bracket.sh: other names'
    call = [l for l in ls if re.search(r'tools/(seq|seqx|run\d*|runMotion)\.', l)]
    assert len(call) == 1 and call[0].startswith(CALL) and call[0].count('>"logs/$name.log"') == 1, f'helper-bracket.sh: other call {call}'
    arms = call[0][len(CALL):].split('>')[0].split()
    assert arms == HELP == order('help', 0) == order('help', 1), f'helper-bracket.sh: arms {arms}'
    return arms


def plan():
    screen((M / 'tools/screen-series.sh').read_text())
    helper((M / 'tools/helper-bracket.sh').read_text())


def wanted():
    """(period, path, digest) -> tags, from finished runs and from the queue."""
    import run3
    seen, clean = {}, []
    def add(env, period, tag):
        if env.get('MAC_RULE') == 'cleanfb': clean.append(tag)
        rows = [l.split('\t') for l in Path(env['MAC_MULTI']).read_text().splitlines()] if 'MAC_MULTI' in env else []
        for h, p in [(r[3], r[5]) for r in rows] + ([(env['MAC_DIGEST'], env['MAC_SOURCE'])] if 'MAC_SOURCE' in env else []):
            seen.setdefault((period, p, h), set()).add(tag)
    for f in sorted((M / 'logs').glob('*.json')):
        d = json.loads(f.read_text())
        if isinstance(d, dict) and isinstance(d.get('env'), dict) and 'SKYARC_PERIOD' in d['env']: add(d['env'], int(d['env']['SKYARC_PERIOD']), d['tag'])
    for k in (*QUEUE, 'help'):
        if k == 'x': continue
        for period in (0, 1):
            for t in tags(k, period):
                env = run3.config(t, period, 'native03')
                assert env.get('MAC_RULE') != 'cleanfb', t
                add(env, period, 'queue:' + t)
    assert not clean, f'cleanfb was run by {sorted(set(clean))}'
    apple = M / 'work/x4/graphics/src/apple'
    pins = json.loads((M / 'jobs/X/r2/pins.json').read_text())
    pins = {**{k.removeprefix('host/'): v for k, v in pins['output'].items()}, **pins['input']}
    for n in ('pilot231', 'xresolve_r1', 'xresolve_r2'):
        for period, s in enumerate(('', '_clear_dusk')): seen[period, str(apple / f'{n}{s}.metal'), pins[f'{n}{s}.metal']] = {'x04'}
    return seen


def main():
    plan()
    raw = [(F / f'{n}.metal').read_bytes() for n in NAMES]
    assert tuple(map(sha, raw)) == PIN and dusk_of(raw[0].decode()) == raw[1].decode()
    for n in NAMES: assert sha((M / f'work/x4/graphics/src/apple/bench219/F/{n}.metal').read_bytes()) == PIN[NAMES.index(n)]
    base = [code(r.decode()) for r in raw]
    assert not any(p.search(base[0]) for p in FROZEN.values()), 'the premise is wrong: F uses a frozen literal in daylight'
    live = [base[0].count(a) for a, _ in LIVE]
    cold = {k: len(p.findall(base[1])) for k, p in FROZEN.items()}
    flines = [{l.strip() for l in b.split('\n')} for b in base]
    out, bad, text = [], [], {}
    seen = wanted()
    for (period, path, want), who in sorted(seen.items()):
        b = Path(path).read_bytes()
        if sha(b) != want: bad.append(f'{path}: content is no longer {want}'); continue
        text[path] = b.decode()
        t = code(text[path])
        n = [t.count(a) for a, _ in LIVE]
        k = {a: len(p.findall(t)) for a, p in FROZEN.items()}
        x4 = who == {'x04'} and 'xresolve' in path  # a small resolve program without the city shader
        why = []
        if period == 0:
            if any(k.values()): why.append(f'D1 frozen literals {k}')
            if not x4 and any(a < b for a, b in zip(n, live)): why.append(f'D2 live {n}, F has {live}')
        else:
            if any(n): why.append(f'K1 live {n}')
            if not x4 and any(k[a] < cold[a] for a in cold): why.append(f'K2 literals {k}, F has {cold}')
        new = constants(t, flines[period])
        if new: why.append(f'D4 {new[:4]}')
        a, b2 = ('daylight', 'clear_dusk') if period == 0 else ('clear_dusk', 'daylight')
        mate = Path(path).with_name(Path(path).name.replace('.metal', '_clear_dusk.metal') if a not in Path(path).name and period == 0
                                    else Path(path).name.replace('_clear_dusk', '') if '_clear_dusk.metal' in Path(path).name else Path(path).name.replace(a, b2))
        if mate.exists():
            two = [text[path], mate.read_text()][::1 if period == 0 else -1]
            if dusk_of(two[0]) != two[1]: why.append('D3 the pair differs in more than the three globals')
            pair = 'exact'
        else: pair = 'none'
        if why: bad.append(f'{path}: ' + '; '.join(why))
        out.append([period, want, *n, *k.values(), pair, ' '.join(sorted(who)), path])
    for n in ('libraries.tsv', 'refused.tsv'): (HERE / n).unlink(missing_ok=True)
    (HERE / ('refused.tsv' if bad else 'libraries.tsv')).write_text('period\tsha256\tsun\tclimate\tatmosphere\tf024\tf00\tpartner\ttags\tpath\n' + ''.join('\t'.join(map(str, r)) + '\n' for r in out))
    lone = [r for r in out if r[7] != 'exact']
    print(f'{len(out)} libraries, F live {live}, F clear dusk literals {cold}, one period only {len(lone)}: {sorted({t for r in lone for t in r[8].split()})}')
    print('\n'.join(bad) or 'all agree with their period, no cleanfb run and no cleanfb in the queue')
    return bool(bad)


if __name__ == '__main__': sys.exit(main())
