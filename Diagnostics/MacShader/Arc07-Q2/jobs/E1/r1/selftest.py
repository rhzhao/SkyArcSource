"""CPU only. Patches a private copy, then runs the patched text with rustc.
No cargo, no Metal device, no writes outside this job directory."""
from pathlib import Path
import csv, hashlib, io, os, re, shutil, subprocess, sys

HERE = Path(__file__).resolve().parent
M = HERE.parents[2]
RUST = Path((M / 'work/host/.local/rust-home').read_text().strip())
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
src = M / 'work/host/graphics/src/apple'
for f in ('geometry', 'pipeline', 'scene', 'review'):
    shutil.copy(src / f'{f}.rs', apple)
shutil.copytree(src / 'bench219/F', apple / 'bench219/F')
run(sys.executable, '-B', HERE / 'apply.py', host)
assert run(sys.executable, '-B', HERE / 'apply.py', host, ok=False).returncode, 'second apply must fail'
assert run(sys.executable, '-B', HERE / 'apply.py', M / 'work/host', ok=False).returncode, 'work/host must be refused'
print('apply: patched once, second run and work/host refused')

for f in ('mac_multi', 'mac_clean'):
    run(rustc, '--edition', '2021', '-O', '--test', apple / f'{f}.rs', '-o', T / f)
    print(f'{f}:', [l for l in run(T / f).stdout.splitlines() if l.startswith('test result')][0])

g, p, s, r = ((apple / f'{f}.rs').read_text() for f in ('geometry', 'pipeline', 'scene', 'review'))
parts = {
    'UPLOAD': cut(g, '            clean231: (facade && mac_clean::requested())', '\n            }),\n', True),
    'LINK': cut(p, 'fn make231(', '#[cfg(all(test,target_os="macos"))]\nmod source_digest').replace('super::gp219', 'crate::gp219').replace('super::review', 'crate::review').replace('pub(super)', 'pub(crate)')
            + '#[path="' + str(T / 'digest.rs') + '"] mod source_digest;\n',
    'LAB': s[s.index('// Entire file is confined to a non-shipping'):],
    'ROWS': cut(r, '                    // Per page: the bound library agrees', '                    for (page,lo,hi,bytes,alt) in state.trace{'),
}
(T / 'digest.rs').write_text(p[p.index('mod source_digest {\n') + len('mod source_digest {\n'):p.rindex('}')])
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


def go(binary, mode, ok=True):
    d = T / f'out-{mode}'
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir()
    return run(T / binary, mode, pages, RUN / 'draws.csv', d, extra=MODES[mode], ok=ok)


build('harness', text)
for mode in MODES:
    out = list(csv.reader(io.StringIO(go('harness', mode).stdout)))
    used = {n: sum(int(x[7]) for x in out if x[4] == n) for n in sorted({x[4] for x in out})}
    print(f'lab231 {mode}: {len(out) // 22} frames, draws by library {used}')

# check.py must accept a consistent run folder and refuse edited ones.
d = T / 'run'
d.mkdir()
plan = (HERE / 'example/a-split.tsv').read_text()
lib = plan.split('\t')[3]
rows = go('harness', 'multi').stdout.replace('AAAA', lib).replace('BBBB', lib)
slot = {(x[0], x[2]): x[3] for x in csv.reader(io.StringIO(rows))}
old = [x for x in csv.reader((RUN / 'draws.csv').open()) if x[1] == '1']
draws = [[x[0], '0', *x[2:6], str(int(slot[x[0], x[2]] != '0'))] for x in old]
head = re.search(r'"(serial,rep,page,slot,[^"]*)"', r)[1]
good = {
    'multi-plan.tsv': plan, 'multi.csv': head + '\n' + rows,
    'draws.csv': 'serial,rep,page,first_index,end_index,index_bytes,alternate\n' + ''.join(','.join(x) + '\n' for x in draws),
    'routes.csv': 'serial,rep,role,mode,shader,active_draws\n' + ''.join(
        f'{n},0,read,P1B,{hashlib.sha256(plan.encode()).hexdigest()},{sum(x[0] == n and x[6] == "1" for x in draws)}\n' for n in dict.fromkeys(x[0] for x in draws)),
}


def recheck(**change):
    for n, t in {**good, **{k.replace('_', '.'): v for k, v in change.items()}}.items():
        (d / n).write_text(t)
    return run(sys.executable, '-B', HERE / 'check.py', 'run', d, ok=False)


p0 = recheck()
assert p0.returncode == 0, p0.stderr
print('check.py run:', p0.stdout.strip())
bad = [dict(multi_csv=good['multi.csv'].replace(',town,', ',wide,', 1)), dict(multi_csv=good['multi.csv'].replace(',1fdc300000001,', ',1fdc380000001,', 1)),
       dict(draws_csv=good['draws.csv'].rsplit('\n', 2)[0] + '\n'), dict(draws_csv=good['draws.csv'].replace(',1\n', ',0\n', 1)),
       dict(routes_csv=good['routes.csv'].replace('P1B,', 'P1B,0', 1))]
assert all(recheck(**b).returncode for b in bad)
print(f'check.py run: {len(bad)} edited folders refused')

# Deliberately wrong hosts. Each must be caught by at least one mode.
BAD = {
    'wrong pipeline for a slot': ('(&p.pipes[n],p.rules[n].name', '(&p.pipes[0],p.rules[n].name'),
    'overlap takes the first row': ('Some(p)=>pick(&p.rules,mask,same)', 'Some(p)=>pick(&p.rules[..1],mask,same)'),
    'mixed page admitted': ('pick(&p.rules,mask,same)', 'pick(&p.rules,mask,true)'),
    'failed selector admitted': ('Choice::takes(m.clean231)', 'm.clean231.map_or(true,|c|c.fb!=Some(false))'),
    'dedicated switch not counted': ('bound.replace(slot).is_some_and(|s|s!=slot)', 'bound.replace(slot).is_some_and(|s|(s!=0)!=(slot!=0))'),
    'initialization rows kept': ('self.rows.clear();', '', 'if measured {\n                let (clean', '{\n                let (clean'),
    'a draw is skipped': ('m.draw(e,ix.clone());', 'if draws!=1 {m.draw(e,ix.clone());}'),
}
for why, pairs in BAD.items():
    broken = text
    for a, b in zip(pairs[::2], pairs[1::2]):
        assert text.count(a) == 1, (why, text.count(a))
        broken = broken.replace(a, b)
    build('bad', broken)
    hit = [m for m in MODES if go('bad', m, ok=False).returncode]
    assert hit, f'NOT DETECTED: {why}'
    print(f'negative control "{why}": caught by {", ".join(hit)}')

# Same text against the real metal crate, as metadata only. Nothing runs.
NEED = 'bitflags block core-foundation core-foundation-sys core-graphics-types foreign-types foreign-types-macros foreign-types-shared libc log malloc_buf metal objc paste'.split()
deps = [x for n in NEED for x in (M / 'target/release/build').glob(f'{n}/*/out') if x.is_dir()]
rlib = lambda n: sorted((M / 'target/release/build').glob(f'{n}/*/out/lib{n}-*.rlib'))[0]
flags = [y for x in deps for y in ('-L', f'dependency={x}')]
build('real', text, '--cfg', 'real', '--emit=metadata', '--extern', f'metal={rlib("metal")}', '--extern', f'objc={rlib("objc")}', *flags)
print('type check against the metal crate: ok')
