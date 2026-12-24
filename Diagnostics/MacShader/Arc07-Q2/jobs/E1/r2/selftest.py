"""For the main thread: this starts rustc. CPU only, a few seconds.
Patches a private copy, then runs the patched text.
No cargo, no Metal device, no writes outside this job directory."""
from pathlib import Path
import csv, hashlib, io, os, re, shutil, subprocess, sys

HERE = Path(__file__).resolve().parent
M = HERE.parents[2]
RUST = Path((M / 'work/host2/.local/rust-home').read_text().strip())
T = HERE / 'tmp/selftest'
RUN = M / 'runs/prep01'
env = {**os.environ, 'TMPDIR': str(HERE / 'tmp'), 'RUSTUP_HOME': str(RUST / 'rustup'), 'CARGO_HOME': str(RUST / 'cargo')}
for k in list(env):
    if k.startswith(('MAC_', 'SKYARC_')):
        del env[k]
rustc = str(RUST / 'cargo/bin/rustc')


def run(*a, extra={}, ok=True):
    p = subprocess.run([str(x) for x in a], env={**env, **extra}, capture_output=True, text=True)
    if ok and p.returncode:
        sys.exit(f'FAILED {Path(a[0]).name} {a[-3:]}\n{p.stdout[-3000:]}\n{p.stderr[-6000:]}')
    return p


def cut(s, a, b, keep_end=False):
    assert s.count(a) == 1, (a, s.count(a))
    i = s.index(a)
    j = s.index(b, i + len(a))
    return s[i:j + len(b) if keep_end else j]


shutil.rmtree(T, ignore_errors=True)
host = T / 'host'
apple = host / 'graphics/src/apple'
apple.mkdir(parents=True)
src = M / 'work/host2/graphics/src/apple'
for f in ('geometry', 'pipeline', 'scene', 'review', 'mac_multi', 'mac_clean', 'mac_b_route'):
    shutil.copy(src / f'{f}.rs', apple)
shutil.copytree(src / 'bench219/F', apple / 'bench219/F')
run(sys.executable, '-B', HERE / 'apply.py', host)
assert run(sys.executable, '-B', HERE / 'apply.py', host, ok=False).returncode, 'second apply must fail'
assert run(sys.executable, '-B', HERE / 'apply.py', M / 'work/host2', ok=False).returncode, 'work/host2 must be refused'
print('apply: patched once, second run and work/host2 refused')

for f in ('mac_multi', 'mac_clean', 'mac_period'):
    run(rustc, '--edition', '2021', '-O', '--test', apple / f'{f}.rs', '-o', T / f)
    print(f'{f}:', [l for l in run(T / f).stdout.splitlines() if l.startswith('test result')][0])

g, p, s, r = ((apple / f'{f}.rs').read_text() for f in ('geometry', 'pipeline', 'scene', 'review'))
digest = p[p.index('mod source_digest {\n') + len('mod source_digest {\n'):p.rindex('}')]
(T / 'digest.rs').write_text(digest)
# The period tests on the real F sources and on every listed library.
real = cut(p, 'const F231:', '#[cfg(all(test,target_os="macos"))]\ntype Extra231').replace('all(test,target_os="macos")', 'all()')
(apple / 'period.rs').write_text('mod mac_period;\n#[path="' + str(T / 'digest.rs') + '"] mod source_digest;\n' + real.replace('pub(super) ', ''))
run(rustc, '--edition', '2021', '-A', 'warnings', '-O', '--test', apple / 'period.rs', '-o', T / 'period')
for a in ([], ['--ignored', '--nocapture']):
    o = run(T / 'period', *a, extra={'MAC_LINEAGE': str(HERE / 'lineage.tsv')})
    print('period:', [l for l in (o.stdout + o.stderr).splitlines() if l.startswith(('test result', 'MAC_LINEAGE_OK'))])
parts = {
    'UPLOAD': cut(g, '            clean231: (facade && mac_clean::requested())', '\n            }),\n', True),
    'LINK': cut(p, 'fn make231(', '#[cfg(all(test,target_os="macos"))]\nmod source_digest').replace('super::gp219', 'crate::gp219').replace('super::review', 'crate::review').replace('super::scene', 'crate::scene').replace('pub(super)', 'pub(crate)')
            + '#[path="' + str(T / 'digest.rs') + '"] mod source_digest;\n',
    'LAB': s[s.index('// Entire file is confined to a non-shipping'):],
    'ROWS': cut(r, '                    // Per page: the bound library agrees', '                    for (page,lo,hi,bytes,alt) in state.trace{'),
}
text = (HERE / 'src/harness.rs').read_text()
for k, v in parts.items():
    assert text.count(f'@{k}@') == 1
    text = text.replace(f'@{k}@', v.replace('all(test,target_os="macos")', 'all()').replace('all(test, target_os="macos")', 'all()'))
# Beside the patched files, so include_str! resolves.
text = text.replace('@DIR@', str(apple))
(apple / 'harness.rs').write_text(text)

pages = T / 'pages.csv'
log = [l.split(',')[1:] for l in (M / 'logs/prep01.log').read_text().splitlines() if l.startswith('MAC_PAGE,')][:22]
assert [int(x[0]) for x in log] == list(range(1, 23))
pages.write_text('\n'.join(','.join(x) for x in log) + '\n')


def build(name, body, *flags):
    f = apple / f'{name}.rs'
    f.write_text(body)
    return run(rustc, '--edition', '2021', '-A', 'warnings', *flags, f, '-o', T / name)


SINGLE = {'MAC_ALLOW': 'f' * 32, 'MAC_ANY': '0', 'SKYARC_LAB_GATE': 'P1B'}
NO31 = format((1 << 128) - 1 - (1 << 31), 'x')
MODES = {
    'f': {}, 'single': {**SINGLE, 'MAC_RULE': 'set', 'MAC_ALLOW': NO31}, 'cleanfb': {**SINGLE, 'MAC_RULE': 'cleanfb'},
    'multi': {}, 'three': {}, 'overlap': {},
}


DEFER = [(m, x) for x in ('0', '1') for m in MODES]


def go(binary, mode, defer='0', ok=True):
    d = T / f'out-{mode}'
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir()
    return run(T / binary, mode, pages, RUN / 'draws.csv', d, extra={**MODES[mode], 'MAC_DEFER': defer}, ok=ok)


build('harness', text)
for mode, defer in DEFER:
    out = list(csv.reader(io.StringIO(go('harness', mode, defer).stdout)))
    used = {n: sum(int(x[7]) for x in out if x[4] == n) for n in sorted({x[4] for x in out})}
    print(f'lab231 {mode} defer={defer}: {len(out) // 22} frames, {sum(x[16] == "1" for x in out)} binds, draws by library {used}')
assert go('harness', 'f', '2', ok=False).returncode, 'MAC_DEFER=2 must stop'

# check.py must accept a consistent run folder and refuse edited ones.
d = T / 'run'
d.mkdir()
plan = (M / 'jobs/E1/r1/example/a-split.tsv').read_text()
lib = plan.split('\t')[3]
head = re.search(r'"(serial,rep,page,slot,[^"]*)"', r)[1]
old = [x for x in csv.reader((RUN / 'draws.csv').open()) if x[1] == '1']
serials = list(dict.fromkeys(x[0] for x in old))


def recheck(files):
    for n, t in files.items():
        (d / n).write_text(t)
    return run(sys.executable, '-B', HERE / 'check.py', 'run', d, ok=False)


for defer in ('0', '1'):
    rows = go('harness', 'multi', defer).stdout.replace('AAAA', lib).replace('BBBB', lib)
    page = list(csv.reader(io.StringIO(rows)))
    slot = {(x[0], x[2]): x[3] for x in page}
    draws = [[x[0], '0', *x[2:6], str(int(slot[x[0], x[2]] != '0')), 'read'] for x in old]
    good = {
        'multi-plan.tsv': plan, 'multi.csv': head + '\n' + rows,
        'draws.csv': 'serial,rep,page,first_index,end_index,index_bytes,alternate,role\n' + ''.join(','.join(x) + '\n' for x in draws),
        'routes.csv': 'serial,rep,role,mode,shader,active_draws,facade_binds\n' + ''.join(
            f'{n},0,read,P1B,{hashlib.sha256(plan.encode()).hexdigest()},{sum(x[0] == n and x[6] == "1" for x in draws)},'
            f'{sum(x[0] == n and x[16] == "1" for x in page)}\n' for n in serials),
        'observed.csv': 'serial,rep,role,uploads,charged,heat,heat_before,read_blits\n' + ''.join(f'{n},0,read,3,9,0,0,1\n' for n in serials),
    }
    p0 = recheck(good)
    assert p0.returncode == 0, p0.stderr
    print('check.py run:', p0.stdout.strip())
    change = lambda n, a, b: {**good, n: good[n].replace(a, b, 1)}
    bad = [change('multi.csv', ',town,', ',wide,'), change('multi.csv', ',1fdc300000001,', ',1fdc380000001,'),
           {**good, 'draws.csv': good['draws.csv'].rsplit('\n', 2)[0] + '\n'}, change('draws.csv', ',1,read\n', ',0,read\n'),
           change('draws.csv', ',read\n', ',warm\n'), change('routes.csv', 'P1B,', 'P1B,0'), change('routes.csv', ',read,', ',time,'),
           {**good, 'routes.csv': good['routes.csv'].rsplit(',', 1)[0] + ',99\n'}, change('multi.csv', ',1\n', ',0\n'),
           change('observed.csv', ',1\n', ',0\n')]
    assert all(b != good and recheck(b).returncode for b in bad)
    print(f'check.py run: {len(bad)} edited folders refused')

# Deliberately wrong hosts. Each must be caught by at least one mode.
BAD = {
    'wrong pipeline for a slot': ('(&p.pipes[n],p.rules[n].name', '(&p.pipes[0],p.rules[n].name'),
    'overlap takes the first row': ('Some(p)=>pick(&p.rules,mask,same)', 'Some(p)=>pick(&p.rules[..1],mask,same)'),
    'mixed page admitted': ('pick(&p.rules,mask,same)', 'pick(&p.rules,mask,true)'),
    'failed selector admitted': ('Choice::takes(m.clean231)', 'm.clean231.map_or(true,|c|c.fb!=Some(false))'),
    'dedicated switch not counted': ('bound.replace(slot).is_some_and(|s|s!=slot)', 'bound.replace(slot).is_some_and(|s|(s!=0)!=(slot!=0))'),
    'initialization rows kept': ('self.rows.clear();', '', 'if measured {\n                let (clean', '{\n                let (clean'),
    'deferred page never binds': ('if !bound_here {', 'if false {'),
    'deferred page binds for every draw': ('                    bound_here=true;\n', ''),
    'empty deferred page counted as bound': ('bound_here && bound.replace(slot)', 'bound.replace(slot)'),
    'empty page binds in defer mode': ('let mut bound_here=!r.defer;', 'let mut bound_here=true;'),
    'a draw is skipped': ('m.draw(e,ix.clone());', 'if draws!=1 {m.draw(e,ix.clone());}'),
}
for why, pairs in BAD.items():
    broken = text
    for a, b in zip(pairs[::2], pairs[1::2]):
        assert text.count(a) == 1, (why, text.count(a))
        broken = broken.replace(a, b)
    build('bad', broken)
    hit = [f'{m}/{x}' for m, x in DEFER if go('bad', m, x, ok=False).returncode]
    assert hit, f'NOT DETECTED: {why}'
    print(f'negative control "{why}": caught by {", ".join(hit)}')

# Same text against the real metal crate, as metadata only. Nothing runs.
NEED = 'bitflags block core-foundation core-foundation-sys core-graphics-types foreign-types foreign-types-macros foreign-types-shared libc log malloc_buf metal objc paste'.split()
deps = [x for n in NEED for x in (M / 'target/release/build').glob(f'{n}/*/out') if x.is_dir()]
rlib = lambda n: sorted((M / 'target/release/build').glob(f'{n}/*/out/lib{n}-*.rlib'))[0]
flags = [y for x in deps for y in ('-L', f'dependency={x}')]
build('real', text, '--cfg', 'real', '--emit=metadata', '--extern', f'metal={rlib("metal")}', '--extern', f'objc={rlib("objc")}', *flags)
print('type check against the metal crate: ok')
