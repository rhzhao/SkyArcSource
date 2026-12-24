"""For the main thread. Python only, a few seconds: does frames.py refuse damaged runs?
Copies the text files of five finished arms of motionb0 into tmp/ and breaks one thing at a time."""
from pathlib import Path
import contextlib, io, json, shutil, sys, tempfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import frames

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


def verdict(root):
    frames.M, frames.HERE = root, root
    try:
        with contextlib.redirect_stdout(io.StringIO()): frames.series('motionb0')
    except (AssertionError, KeyError, ValueError) as e: return f'{type(e).__name__}: {e}'


def main():
    (HERE / 'tmp').mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix='frames-', dir=HERE / 'tmp'))
    real = frames.M
    (root / 'logs').mkdir()
    for a in ARMS:
        (root / 'runs' / a).mkdir(parents=True)
        for f in FILES: shutil.copy(real / 'runs' / a / f, root / 'runs' / a / f)
        for s in ('.log', '.json'): shutil.copy(real / 'logs' / (a + s), root / 'logs' / (a + s))
    assert verdict(root) is None, verdict(root)
    missed = []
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
        e = verdict(root)
        p.write_text(good)
        print('ok  ' if e else 'MISS', what, '|', (e or '')[:150])
        if not e: missed.append(what)
    assert verdict(root) is None
    print(f'{len(CASES) - len(missed)}/{len(CASES)} refused, files in {root}')
    return bool(missed)


if __name__ == '__main__': sys.exit(main())
