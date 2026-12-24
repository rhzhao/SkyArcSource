"""Self-check of tags.py and the proposed cd_ops.py. Reads files and hashes only: no compile, no GPU,
no driver, writes nothing outside this folder. Usage, from M:
  python3 -B jobs/D/r3/verify.py               before the hand-off
  python3 -B jobs/D/r3/verify.py --installed   also require that tools/cd_ops.py is the new file"""
import hashlib, runpy, shutil, sys, tempfile
from pathlib import Path
sys.dont_write_bytecode = True
H = Path(__file__).resolve().parent; M = H.parents[2]
assert sys.argv[1:] in ([], ['--installed']), __doc__
INSTALLED = bool(sys.argv[1:]); OLD_OPS = 'ef0da14fd67a2e7ea9394a5e92d2c8a6fe4a6ba5f3ca97708db99bd99c2547e6'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
bad, count = [], 0
def check(ok, what):
    global count
    count += 1
    if not ok: bad.append(what); print('BAD', what)
def load(p): return runpy.run_path(str(p))
def refused(f, args, word, kw=None, kind=ValueError):
    """True only when the call is refused for the named reason."""
    try: f(*args, **(kw or {}))
    except kind as e: return str(e).startswith(word)
    except Exception as e: print('   other error', repr(e))
    return False

new, old = load(H / 'tags.py'), load(M / 'jobs/D/r2/tags.py'); config, PINS = new['config'], new['PINS']
P = 'native03'; ARMS = list(new['DIR'])

# 1. Candidates are the r2 originals: r2's own list, and the pins agree with that list.
listed = dict(reversed(l.split(None, 1)) for l in (M / 'jobs/D/r2/SHA256SUMS').read_text().splitlines())
check(all(sha(M / 'jobs/D/r2' / n) == h for n, h in listed.items()), 'an r2 file changed')
check({n: h for n, h in listed.items() if n.endswith('.metal')} == PINS and len(PINS) == 14, 'pins differ from the r2 list')

# 2. Accepted: every arm and period gives what r2 gave. DW alone adds the read lock.
for tag in ARMS:
    for period in (0, 1):
        for read in ((1, True) if tag == 'DW' else (None, 0, 1, False, True)):
            want = dict(old['config'](tag, period, P), **({'SKYARC_READ': '1'} if tag == 'DW' else {}))
            check(config(tag, period, P, read=read) == want, f'accept {tag} {period} {read}')

# 3. Refused, each for its own reason.
for period in (-1, 2, True, False, 0.0, 1.0, '0', '1', None): check(refused(config, ('DB', period, P), 'period'), f'period {period!r}')
for binary in ('native01', 'native02', 'native04', 'native05', 'x01', 'x04', 'native', 'NATIVE03', 'native03 ', '../archive/native03', '', None, b'native03'):
    check(refused(config, ('DB', 0, binary), 'program'), f'program {binary!r}')
for tag in ('DBg', 'DR0g', 'DWg', 'D0', 'D1', 'D', 'DW0', 'db', 'DB ', '', None, ['DB']): check(refused(config, (tag, 0, P), 'tag'), f'tag {tag!r}')
for read in (None, 0, False):
    for period in (0, 1): check(refused(config, ('DW', period, P), 'read', dict(read=read)), f'DW read {read!r}')
check(refused(config, ('DW', 0, P), 'read'), 'DW without read')
for tag in ('DB', 'DW'):
    for read in (2, -1, 1.0, '1', '', b'1'): check(refused(config, (tag, 0, P), 'read', dict(read=read)), f'{tag} read {read!r}')

# 4. Digest: edited copies in a private folder. The originals are only read.
(H / 'tmp').mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=H / 'tmp') as t:
    t = Path(t); g = config.__globals__; keep = g['R2'], g['ARCHIVE']; (t / 'archive').mkdir()
    for n in PINS: (t / n).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(M / 'jobs/D/r2' / n, t / n)
    try:
        g['R2'] = t; check(config('DB', 0, P)['MAC_DIGEST'] == PINS['daylight.metal'], 'clean copy accepted')
        b = (t / 'daylight.metal').read_bytes()
        (t / 'daylight.metal').write_bytes(b + b'\n'); check(refused(config, ('DB', 0, P), 'digest'), 'one byte more')
        (t / 'daylight.metal').write_bytes((t / 'clear_dusk.metal').read_bytes()); check(refused(config, ('DB', 0, P), 'digest'), 'dusk in place of day')
        (t / 'daylight.metal').write_bytes((t / 'null/both/daylight.metal').read_bytes()); check(refused(config, ('DB', 0, P), 'digest'), 'null in place of DB')
        (t / 'daylight.metal').unlink(); check(refused(config, ('DB', 0, P), 'digest'), 'missing file')
        g['R2'], g['ARCHIVE'] = keep[0], t / 'archive'; check(refused(config, ('DB', 0, P), 'digest'), 'missing program')
        (t / 'archive' / P).write_bytes(b'another program'); check(refused(config, ('DB', 0, P), 'digest'), 'another program, same name')
    finally: g['R2'], g['ARCHIVE'] = keep

# 5. The same inputs pass r2, so the cases above can tell the two apart.
def passes(*a):
    try: return bool(old['config'](*a))
    except Exception: return False
for a in (('DB', -1, P), ('DB', True, P), ('DB', False, P), ('DB', 0, 'native01'), ('DB', 0, 'native04'), ('DW', 0, P), ('DW', 1, P)):
    check(passes(*a), f'r2 was expected to accept {a}')

# 6. Hand-off file, run as if it stood in tools/. Command lines have the shape of run4.py's.
def ops(text):
    g = {'__name__': 'cd_ops', '__file__': str(M / 'tools/cd_ops.py')}; exec(compile(text, 'cd_ops', 'exec'), g); return g['config']
def under(argv, f, *a):
    keep, sys.argv = sys.argv, argv
    try: return f(*a)
    finally: sys.argv = keep
cur = M / 'tools/cd_ops.py'; now = sha(cur); mine = sha(H / 'cd_ops.py')
check(now == mine if INSTALLED else now in (mine, OLD_OPS), 'tools/cd_ops.py is neither the old nor the new file' if not INSTALLED else 'tools/cd_ops.py is not installed')
route = ops((H / 'cd_ops.py').read_text()); time_, read_ = ['run4.py', 'lab', 'DB', '--period', '0'], ['run4.py', 'lab', 'DB', 'DW', '--read']
for tag in ARMS:
    for period in (0, 1):
        check(under(read_, route, tag, period, P) == config(tag, period, P, read=1), f'cd_ops read {tag} {period}')
        if tag == 'DW': check(refused(lambda *a: under(time_, route, *a), (tag, period, P), 'read'), f'cd_ops timing {tag} {period}')
        else: check(under(time_, route, tag, period, P) == config(tag, period, P, read=0), f'cd_ops timing {tag} {period}')
check(refused(lambda *a: under(['run4.py', 'lab', 'DW', '--rea'], route, *a), ('DW', 0, P), 'read'), 'shortened --rea is not a statement')
check(refused(lambda *a: under(read_, route, *a), ('DB', 0, 'native04'), 'program'), 'cd_ops native04 without a digest')
for period in (True, -1, 1.0): check(refused(lambda *a: under(read_, route, *a), ('DB', period, P), '', kind=AssertionError), f'cd_ops period {period!r}')
c = load(M / 'jobs/C/r2/tags.py')['config']
for tag in ('C2', 'C2n'):
    for period in (0, 1): check(under(time_, route, tag, period, P) == c(tag, period, P), f'cd_ops leaves {tag} {period} alone')

print(f'{count - len(bad)} of {count} ok, cd_ops', 'installed' if now == mine else 'not installed yet'); print('PASS' if not bad else 'FAIL'); sys.exit(bool(bad))
