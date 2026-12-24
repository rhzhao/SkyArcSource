"""For the main thread. Python only, a few seconds: does frames.py refuse damaged runs?
Copies the text files of five finished arms of motionb0 into tmp/ and breaks one thing at a time.
Then builds seqhelp0 from the F and C2 arms of motionb0 (33 frames, not 400: a stand-in for the checker, no measurement)
and breaks that, and the text of the two series scripts. Needs libraries.tsv of period.py."""
from pathlib import Path
import contextlib, csv, io, json, shutil, sys, tempfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import frames

P = frames.P

ARMS = ['motionb0-01-F', 'motionb0-02-B1', 'motionb0-03-Bm', 'motionb0-04-W1', 'motionb0-05-a_R2C']
FILES = ('observed.csv', 'draws.csv', 'routes.csv', 'multi.csv')
V, W = ARMS[1], ARMS[4]
# what, file, old text, new text. The first occurrence changes, @ limits it to the first line that holds the word.
CASES = [
    ('planar missing', f'runs/{V}/observed.csv', ',true,true,', ',true,false,'),
    ('wrong role', f'runs/{V}/observed.csv', ',read,', ',time,'),
    ('period library', f'runs/{V}/observed.csv', ',read,2,F,', ',read,3,F,'),
    ('range differs from F', f'runs/{V}/draws.csv', ',4,1,read', ',2,1,read'),
    ('draw row lost', f'runs/{V}/draws.csv', None, 'drop'),
    ('page row lost', f'runs/{V}/multi.csv', None, 'drop'),
    ('frame lost', f'runs/{V}/routes.csv', None, 'drop'),
    ('page left unbound', f'runs/{V}/multi.csv', ',1\n', ',0\n'),
    ('slot against the rule', f'runs/{V}/multi.csv', ',1,1,single,', ',1,0,F,'),
    ('residency differs', f'logs/{V}.log', 'MAC_SEQ,560,', 'MAC_SEQ,560,', ),
    ('preheat still uploads', f'logs/{V}.log', f'MAC_SEQ_WARM,548,3,0,0', 'MAC_SEQ_WARM,548,3,1,4096'),
    ('other executable', f'logs/{V}.json', frames.EXE['native03'], 'f' * 64),
    ('lazy binding in a normal series', f'logs/{V}.json', '"MAC_SEQUENCE": "1"', '"MAC_DEFER": "1", "MAC_SEQUENCE": "1"'),
    ('cleanfb', f'logs/{V}.json', '"MAC_RULE": "set"', '"MAC_RULE": "cleanfb"'),
    ('heat', f'logs/{V}.json', '"peak_heat": 0', '"peak_heat": 2'),
    ('unfinished arm', f'logs/{V}.json', '"complete": true', '"complete": false'),
    ('three slot table: lost slot change', f'runs/{W}/multi.csv', ',1,1,1,', ',1,0,1,'),
]


HELPN, HELP, LAST = 'seqhelp0-03-C2helpn', 'seqhelp0-05-C2help', 'seqhelp0-11-F'


def verdict(root, name='motionb0'):
    frames.M, frames.HERE = root, root
    try:
        with contextlib.redirect_stdout(io.StringIO()): frames.series(name)
    except (AssertionError, KeyError, ValueError) as e: return f'{type(e).__name__}: {e}'


def rewrite(src, dst, **cols):
    with open(src, newline='') as f: rows = list(csv.DictReader(f))
    for r in rows: r.update({k: v(r[k]) for k, v in cols.items() if k in r})
    with open(dst, 'w', newline='') as f:
        w = csv.DictWriter(f, rows[0], lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def build(real, root, arms, table, name='seqhelp0'):
    """A series with these arms. C2 has the page rule of C2help and C2helpn, only the library digest differs."""
    (root / 'logs').mkdir(parents=True)
    for i, tag in enumerate(arms, 1):
        src, new = 'motionb0-01-F' if tag == 'F' else 'motionb0-07-C2', f'{name}-{i:02}-{tag}'
        d = json.loads((real / 'logs' / f'{src}.json').read_text())
        old = d['env'].get('MAC_DIGEST')
        if old: d['env']['MAC_DIGEST'], = table[0, tag]
        put = lambda v: d['env']['MAC_DIGEST'] if old and v == old else v
        (root / 'runs' / new).mkdir(parents=True)
        for f in FILES: rewrite(real / 'runs' / src / f, root / 'runs' / new / f, role=lambda v: 'time', read_blits=lambda v: '0', digest=put, shader=put)
        shutil.copy(real / 'logs' / f'{src}.log', root / 'logs' / f'{new}.log')
        d.update(name=new, tag=tag, read=False, start=f'{i:02}a', end=f'{i:02}b')
        d['env'].update(SKYARC_TEST_ID=new, SKYARC_READ='0')
        (root / 'logs' / f'{new}.json').write_text(json.dumps(d, indent=1))
    ids = list(frames.SPAN)
    (root / 'logs' / f'{name}-plan.json').write_text(json.dumps(dict(tags=arms, binary='native03', read=False, period=0, sequence=True, points=ids, executable=frames.EXE['native03'])))


def help_cases(table):
    """what, file, change of its text. None deletes the file."""
    n, h, dusk = (next(iter(table[k])) for k in ((0, 'C2helpn'), (0, 'C2help'), (1, 'C2helpn')))
    sw = lambda a, b: lambda t: t.replace(a, b, 1)
    def hot(t):
        head, first, rest = t.split('\n', 2)
        c = first.split(',')
        c[head.split(',').index('heat_before')] = '1'
        return '\n'.join((head, ','.join(c), rest))
    return [
        ('help: C2helpn ran the library of C2help', f'logs/{HELPN}.json', sw(n, h)),
        ('help: C2help ran the library of C2helpn', f'logs/{HELP}.json', sw(h, n)),
        ('help: clear dusk library in daylight', f'logs/{HELPN}.json', sw(n, dusk)),
        ('help: F with a replacement library', f'logs/{LAST}.json', sw('"SKYARC_READ"', f'"MAC_SOURCE": "x", "MAC_DIGEST": "{h}", "SKYARC_READ"')),
        ('help: another library was bound', f'runs/{HELP}/multi.csv', sw(h, n)),
        ('help: heat 1 in a timing', f'logs/{HELP}.json', sw('"peak_heat": 0', '"peak_heat": 1')),
        ('help: heat 1 before one frame', f'runs/{HELP}/observed.csv', hot),
        ('help: last F missing', f'logs/{LAST}.json', None),
        ('help: other plan file', 'logs/seqhelp0-plan.json', sw('"C2helpn", "F", "C2help"', '"C2help", "F", "C2helpn"')),
    ]


def scripts():
    """what, check, text that must be refused"""
    h, s = (frames.P.M / 'tools/helper-bracket.sh').read_text(), (frames.P.M / 'tools/screen-series.sh').read_text()
    P.helper(h), P.screen(s)
    arms = ' '.join(P.HELP)
    edits = [
        (P.helper, h, 'old name seqhelper', 'name=seqhelp$p', 'name=seqhelper$p'),
        (P.helper, h, 'pair swapped', arms, arms.replace('C2helpn', '#').replace('C2help', 'C2helpn').replace('#', 'C2help')),
        (P.helper, h, 'not a mirror', arms, 'F F C2helpn F C2help F C2helpn F C2help F F'),
        (P.helper, h, 'single F at the end', arms, arms[:-2]),
        (P.helper, h, 'shared bracket', arms, 'F F C2helpn C2help F C2help C2helpn F F'),
        (P.helper, h, 'other range', '211 610 time', '211 609 time'),
        (P.helper, h, 'read instead of time', '211 610 time', '211 610 read'),
        (P.helper, h, 'other host', 'native03', 'native02'),
        (P.helper, h, 'second call', 'done', '  bash tools/seq.sh "$name" "$p" native03 211 610 time F F\ndone'),
        (P.screen, s, 'last F dropped', '  arms+=("$ref")\n', ''),
        (P.screen, s, 'no mirror', 'i=${#tech[@]}-1;i>=0;i--', 'i=0;i<${#tech[@]};i++'),
        (P.screen, s, 'other candidates', 'tech=(C2n C2 C2help)', 'tech=(C2n C2help C2)'),
        (P.screen, s, 'unknown list', '  *) exit 1;;', '  new) tech=(C2n);;\n  *) exit 1;;'),
    ]
    for check, text, what, old, new in edits:
        assert old in text, (what, 'nothing to change')
        yield f'{check.__name__}: {what}', check, text.replace(old, new, 1)


def main():
    (HERE / 'tmp').mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix='frames-', dir=HERE / 'tmp'))
    real, table, results = frames.M, frames.libraries(), []
    def note(what, e):
        print('ok  ' if e else 'MISS', what, '|', (e or '')[:150])
        results.append(bool(e))

    for what, check, text in scripts():
        try: check(text)
        except AssertionError as e: note(what, str(e) or 'refused')
        else: note(what, None)

    (root / 'logs').mkdir()
    for a in ARMS:
        (root / 'runs' / a).mkdir(parents=True)
        for f in FILES: shutil.copy(real / 'runs' / a / f, root / 'runs' / a / f)
        for s in ('.log', '.json'): shutil.copy(real / 'logs' / (a + s), root / 'logs' / (a + s))
    assert verdict(root) is None, verdict(root)
    for what, name, old, new in CASES:
        p = root / name
        good = p.read_text()
        if what == 'residency differs':
            i = good.index(old) + len(old)
            bad = good[:i] + '1' + good[i:]
        elif new == 'drop': bad = good.rstrip('\n').rsplit('\n', 1)[0] + '\n'
        else:
            assert old in good, (what, 'nothing to change')
            bad = good.replace(old, new, 1)
        assert bad != good, what
        p.write_text(bad)
        note(what, verdict(root))
        p.write_text(good)
    assert verdict(root) is None

    # The names of the queue, before any run is looked at.
    for n in ('seqhelper0', 'seqhelpe', 'seqhelp2', 'seqzz0', 'motionb0r1'): note(f'name {n}', verdict(root, n))

    assert (list(frames.SPAN), P.HELP) == (list(range(211, 611)), P.order('help', 0))
    one = root / 'help'
    build(real, one, P.HELP, table)
    note('help: 33 frames instead of 211..610', verdict(one, 'seqhelp0'))
    frames.SPAN = range(548, 581)
    build(real, root / 'help-ok', P.HELP, table)
    one = root / 'help-ok'
    assert verdict(one, 'seqhelp0') is None, verdict(one, 'seqhelp0')
    for what, name, change in help_cases(table):
        p = one / name
        good = p.read_text()
        if change:
            bad = change(good)
            assert bad != good, (what, 'nothing to change')
            p.write_text(bad)
        else: p.unlink()
        note(what, verdict(one, 'seqhelp0'))
        p.write_text(good)
    # Allowed on no page: the tables are those of F, all consistent, and the candidate is never drawn.
    p, old = one / 'logs' / f'{HELP}.json', {f: (one / 'runs' / HELP / f).read_text() for f in FILES}
    good = p.read_text()
    d = json.loads(good)
    d['env']['MAC_ALLOW'] = '0'
    p.write_text(json.dumps(d))
    for f in FILES: shutil.copy(one / 'runs' / LAST / f, one / 'runs' / HELP / f)
    e = verdict(one, 'seqhelp0')
    note('help: candidate never draws', e if e and 'never draws' in e else None)
    p.write_text(good)
    for f, t in old.items(): (one / 'runs' / HELP / f).write_text(t)
    assert verdict(one, 'seqhelp0') is None
    for i, arms in enumerate((['F', 'F', 'C2help', 'F', 'C2helpn', 'F', 'C2helpn', 'F', 'C2help', 'F', 'F'], P.HELP[1:])):
        build(real, root / f'help-order{i}', arms, table)
        note(f'help: arms {" ".join(arms)}', verdict(root / f'help-order{i}', 'seqhelp0'))
    print(f'{sum(results)}/{len(results)} refused, files in {root}')
    return not all(results)


if __name__ == '__main__': sys.exit(main())
