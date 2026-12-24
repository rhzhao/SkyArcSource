"""For the main thread: this starts rustc. CPU only, no cargo, no Metal device.
Patches a private copy of host3 under tmp/, runs the patched text, then breaks it on purpose.
Every build and every run has its own files, four at a time."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import csv, hashlib, io, json, os, re, shutil, subprocess, sys, tempfile

HERE = Path(__file__).resolve().parent
M = HERE.parents[2]
RUST = Path((M / 'work/host3/.local/rust-home').read_text().strip())
RUN = M / 'runs/prep01'
(HERE / 'tmp').mkdir(exist_ok=True)
T = Path(tempfile.mkdtemp(prefix='selftest-', dir=HERE / 'tmp'))
env = {k: v for k, v in os.environ.items() if not k.startswith(('MAC_', 'SKYARC_'))}
env.update(TMPDIR=str(T), RUSTUP_HOME=str(RUST / 'rustup'), CARGO_HOME=str(RUST / 'cargo'))
rustc = str(RUST / 'cargo/bin/rustc')
CFG = '#[cfg(all(test,target_os="macos"))]\n'


def run(*a, extra={}, ok=True):
    p = subprocess.run([str(x) for x in a], env={**env, **extra}, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=300)
    if ok and p.returncode:
        raise SystemExit(f'FAILED {Path(a[0]).name} {a[-3:]}\n{p.stdout[-3000:]}\n{p.stderr[-6000:]}')
    return p


def cut(s, a, b, keep_end=False):
    assert s.count(a) == 1, (a, s.count(a))
    i = s.index(a)
    j = s.index(b, i + len(a))
    return s[i:j + len(b) if keep_end else j]


def once(s, *pairs):
    for a, b in zip(pairs[::2], pairs[1::2]):
        assert s.count(a) == 1, (a, s.count(a))
        s = s.replace(a, b)
    return s


def prepare():
    """The patched private copy, and the harness around text cut from it."""
    host = T / 'host'
    apple = host / 'graphics/src/apple'
    apple.mkdir(parents=True)
    src = M / 'work/host3/graphics/src/apple'
    for f in ('geometry.rs', 'pipeline.rs', 'scene.rs', 'review.rs', 'mac_multi.rs', 'mac_clean.rs', 'mac_period.rs', 'mac_b_route.rs', 'mac_label_draws.csv'):
        shutil.copy(src / f, apple)
    shutil.copytree(src / 'bench219/F', apple / 'bench219/F')
    run(sys.executable, '-B', HERE / 'apply.py', host)
    assert run(sys.executable, '-B', HERE / 'apply.py', host, ok=False).returncode, 'second apply must fail'
    assert run(sys.executable, '-B', HERE / 'apply.py', M / 'work/host3', ok=False).returncode, 'work/host3 must be refused'
    g, p, s, r = ((apple / f'{f}.rs').read_text() for f in ('geometry', 'pipeline', 'scene', 'review'))
    (T / 'digest.rs').write_text(p[p.index('mod source_digest {\n') + len('mod source_digest {\n'):p.rindex('}')])
    digest = f'#[path="{T / "digest.rs"}"] mod source_digest;\n'
    link = cut(p, 'pub(super) const SAFE231', CFG + 'mod source_digest')
    for a in ('gp219', 'review', 'scene'): link = link.replace(f'super::{a}', f'crate::{a}')
    parts = {
        'UPLOAD': cut(g, '            clean231: (facade && mac_clean::requested())', '\n            }),\n', True),
        'LINK': link.replace('pub(super)', 'pub(crate)') + digest,
        'LAB': s[s.index('// Entire file is confined to a non-shipping'):],
        'ROWS': cut(r, '                    {\n                        assert_eq!(state.drawn_switches', '                    assert_eq!(id,2+period);'),
    }
    text = (HERE / 'src/harness.rs').read_text()
    for k, v in parts.items():
        text = once(text, f'@{k}@', v.replace('all(test,target_os="macos")', 'all()').replace('all(test, target_os="macos")', 'all()'))
    real = cut(p, 'const F231:', CFG + 'type Extra231').replace('all(test,target_os="macos")', 'all()').replace('pub(super) ', '')
    (apple / 'period.rs').write_text('mod mac_period;\n' + digest + real)
    return apple, text.replace('@DIR@', str(apple)), r


apple, text, review = prepare()
print('apply: patched once, second run and work/host3 refused')
pages = T / 'pages.csv'
log = [l.split(',')[1:] for l in (M / 'logs/prep01.log').read_text(errors='replace').splitlines() if l.startswith('MAC_PAGE,')][:22]
assert [int(x[0]) for x in log] == list(range(1, 23))
pages.write_text('\n'.join(','.join(x) for x in log) + '\n')


def unit(name, source=None):
    """rustc --test on one file. Returns the finished process."""
    f = apple / f'{name}.rs'
    if source: f.write_text(source)
    run(rustc, '--edition', '2021', '-A', 'warnings', '-O', '--test', f, '-o', T / name)
    return run(T / name, ok=False)


def build(name, body, *flags):
    # Beside the patched files, so include_str! resolves.
    f = apple / f'{name}.rs'
    f.write_text(body)
    run(rustc, '--edition', '2021', '-A', 'warnings', *flags, f, '-o', T / name)
    return name


SINGLE = {'MAC_ALLOW': 'f' * 32, 'MAC_ANY': '0', 'SKYARC_LAB_GATE': 'P1B'}
NO31 = format((1 << 128) - 1 - (1 << 31), 'x')
MODES = {
    'f': {}, 'single': {**SINGLE, 'MAC_RULE': 'set', 'MAC_ALLOW': NO31}, 'cleanfb': {**SINGLE, 'MAC_RULE': 'cleanfb'},
    'multi': {}, 'three': {}, 'overlap': {},
}
SAFE = {'MAC_MATH': 'safe', 'SKYARC_READ': '1'}
CASES = [(m, x, s) for s in (False, True) for x in ('0', '1') for m in MODES]


def go(name, mode, defer='0', safe=False, ok=True, extra={}):
    d = T / f'out-{name}-{mode}-{defer}-{int(safe)}'
    d.mkdir()
    return d, run(T / name, mode, pages, RUN / 'draws.csv', d, extra={**MODES[mode], 'MAC_DEFER': defer, **(SAFE if safe else {}), **extra}, ok=ok)


# Deliberately wrong hosts. Each must be caught by at least one case.
BAD = {
    'new column counts F or not F': ('self.slot_switches+=any;', 'self.slot_switches+=alt;'),
    'new draw column counts F or not F': ('self.slot_drawn+=any;', 'self.slot_drawn+=alt;'),
    'old column changes its meaning': ('self.slot_switches+=any;self.switches+=alt;', 'self.slot_switches+=any;self.switches+=any;'),
    'trace loses the slot': ('m.main_index_bytes219(),slot)', 'm.main_index_bytes219(),u8::from(slot!=0))'),
    'normal F in a safe run': ('pipes.safe231.as_ref().unwrap_or(&pipes.facade)', '&pipes.facade'),
    'normal F in a safe run, label check gone': ('pipes.safe231.as_ref().unwrap_or(&pipes.facade)', '&pipes.facade', 'if r.safe {assert!(chosen', 'if false {assert!(chosen'),
    'wrong pipeline for a slot': ('(&p.pipes[n],p.rules[n].name', '(&p.pipes[0],p.rules[n].name'),
    'overlap takes the first row': ('Some(p)=>pick(&p.rules,mask,same)', 'Some(p)=>pick(&p.rules[..1],mask,same)'),
    'mixed page admitted': ('pick(&p.rules,mask,same)', 'pick(&p.rules,mask,true)'),
    'failed selector admitted': ('Choice::takes(m.clean231)', 'm.clean231.map_or(true,|c|c.fb!=Some(false))'),
    'deferred page never binds': ('if !bound_here {', 'if false {'),
    'a draw is skipped': ('m.draw(e,ix.clone());', 'if draws!=1 {m.draw(e,ix.clone());}'),
}
period = (apple / 'mac_period.rs').read_text()
BADPERIOD = {
    'native03 rule: a live original excuses a frozen copy': ('for line in day.difference(&dusk) {', 'for line in day.difference(&dusk).filter(|l| !mine.contains(**l)) {'),
    'no check for a renamed sun': ('if !day.iter().any(sun) {', 'if false {'),
    'safe math allowed for timing': ('== Some("1") => Ok(true)', '!= Some("x") => Ok(true)'),
}
NEED = 'bitflags block core-foundation core-foundation-sys core-graphics-types foreign-types foreign-types-macros foreign-types-shared libc log malloc_buf metal objc paste'.split()


def types():
    """Same text against the real metal crate, as metadata only. Nothing runs."""
    deps = [x for n in NEED for x in (M / 'target/release/build').glob(f'{n}/*/out') if x.is_dir()]
    rlib = lambda n: sorted((M / 'target/release/build').glob(f'{n}/*/out/lib{n}-*.rlib'))[0]
    flags = [y for x in deps for y in ('-L', f'dependency={x}')]
    build('real', text, '--cfg', 'real', '--emit=metadata', '--extern', f'metal={rlib("metal")}', '--extern', f'objc={rlib("objc")}', *flags)


broken = {w: once(text, *p) for w, p in BAD.items()}
badperiod = {w: once(period, *p) for w, p in BADPERIOD.items()}
with ThreadPoolExecutor(4) as pool:
    good = pool.submit(build, 'harness', text)
    units = {f: pool.submit(unit, f) for f in ('mac_multi', 'mac_clean', 'mac_period', 'period')}
    bads = [pool.submit(build, f'bad{i}', t) for i, t in enumerate(broken.values())]
    badunits = [pool.submit(unit, f'badperiod{i}', t) for i, t in enumerate(badperiod.values())]
    check = pool.submit(types)
    check.result()
    print('type check against the metal crate: ok')
    for f, x in units.items():
        o = x.result()
        if o.returncode: raise SystemExit(f'{f}\n{o.stdout}\n{o.stderr}')
        print(f'{f}:', [l for l in o.stdout.splitlines() if l.startswith('test result')][0])
    slow = [pool.submit(run, T / 'period', f, '--ignored', '--exact', '--nocapture', extra={'MAC_LINEAGE': str(HERE / 'chain.tsv')}) for f in ('mac_lineage_files', 'mac_chain_files')]
    for x in slow:
        o = x.result()
        print(*[l for l in (o.stdout + o.stderr).splitlines() if '_OK,' in l and 'MAC_' in l])
        assert '_OK,' in o.stdout + o.stderr
    good.result()
    done = {c: pool.submit(go, 'harness', *c) for c in CASES}
    for (m, x, s), f in done.items():
        rows = list(csv.reader(io.StringIO(f.result()[1].stdout)))
        used = {n: sum(int(r[7]) for r in rows if r[4] == n) for n in sorted({r[4] for r in rows})}
        print(f'lab231 {m} defer={x} safe={int(s)}: {len(rows) // 22} frames, {sum(r[16] == "1" for r in rows)} binds, draws by library {used}')
    # The option changes which pipeline is bound, never the recorded rows.
    for m, x, s in CASES:
        for n in ('multi', 'draws', 'routes'):
            assert (done[m, x, s].result()[0] / f'{n}.body').read_text() == (done[m, x, False].result()[0] / f'{n}.body').read_text(), (m, x, n)
    for i, (why, f) in enumerate(zip(broken, bads)):
        f.result()
        tries = {c: pool.submit(go, f'bad{i}', *c, ok=False) for c in CASES}
        hit = [f'{m}/{x}{"/safe" if s else ""}' for (m, x, s), y in tries.items() if y.result()[1].returncode]
        assert hit, f'NOT DETECTED: {why}'
        print(f'negative control "{why}": caught by {", ".join(hit[:6])}{" ..." if len(hit) > 6 else ""}')
    for why, f in zip(badperiod, badunits):
        o = f.result()
        hit = re.findall(r'^test (\S+) \.\.\. FAILED', o.stdout, re.M)
        assert o.returncode and hit, f'NOT DETECTED: {why}'
        print(f'negative control "{why}": caught by {", ".join(hit)}')
assert go('harness', 'f', extra={**SAFE, 'SKYARC_READ': '0', 'MAC_DEFER': '0'}, ok=False)[1].returncode, 'safe without images must stop'

# check.py must accept consistent run folders and refuse edited ones.
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
import check as recheck
plan = (M / 'jobs/E1/r1/example/a-split.tsv').read_text()
lib = plan.split('\t')[3]
key = hashlib.sha256(plan.encode()).hexdigest()
(T / 'plan.tsv').write_text(plan)
head = {n: re.search(rf'writeln!\({v},"(serial,[^"{{]*)"\)', review)[1] for n, v in (('multi', 'multi'), ('draws', 'enc'), ('routes', 'active'))}
F, N = recheck.F[0], 0


def refused(files):
    """The finished check.py run on a folder with these files."""
    global N
    N += 1
    d = T / f'run{N}'
    d.mkdir()
    for n, t in files.items(): (d / n).write_text(t)
    p = run(sys.executable, '-B', '-c', f'import sys;sys.path.insert(0,{str(HERE)!r});import check;check.run({str(d)!r},{str(d / "log")!r})', ok=False)
    return p


for defer in ('0', '1'):
    for safe in (False, True):
        out = done['multi', defer, safe].result()[0]
        body = {n: (out / f'{n}.body').read_text().replace('AAAA', lib).replace('BBBB', lib).replace('PLAN', key).replace('FFFF', F) for n in head}
        serials = list(dict.fromkeys(l.split(',')[0] for l in body['routes'].splitlines()))
        lines = ''.join(f'MAC_MATH,{n},{w},{h},{a},{b}\n' for n, w, h, a, b in [('town', 'safe', lib, 0, 1), ('original', 'default', F, 2, 0), ('F', 'safe', F, 0, 1)])
        files = {
            'multi-plan.tsv': plan, **{f'{n}.csv': head[n] + '\n' + body[n] for n in head},
            'observed.csv': 'serial,rep,role,uploads,charged,heat,heat_before,read_blits\n' + ''.join(f'{n},0,read,3,9,0,0,1\n' for n in serials),
            'EXPERIMENT.txt': 'x MAC_MATH=safe' if safe else 'x', 'log': 'test a ... ok\n' + (lines if safe else ''),
            'run_meta.json': json.dumps({'name': 'x', 'exe_sha': 'e', 'env': {'SKYARC_READ': '1', 'SKYARC_PERIOD': '0', 'MAC_MULTI': str(T / 'plan.tsv'), **({'MAC_MATH': 'safe'} if safe else {})}}),
        }
        p0 = refused(files)
        assert p0.returncode == 0, p0.stderr
        print('check.py:', p0.stdout.strip().replace('\n', ' |'))
        change = lambda n, a, b: {**files, n: files[n].replace(a, b, 1)}
        # The last two routes.csv numbers are the new columns.
        row = files['routes.csv'].splitlines()
        c = row[1].split(',')
        edit = lambda i, v: {**files, 'routes.csv': '\n'.join([row[0], ','.join([*c[:i], str(v), *c[i + 1:]]), *row[2:]]) + '\n'}
        at = row[0].split(',').index
        bad = [edit(at('slot_switches'), c[at('page_switches')]), edit(at('page_switches'), c[at('slot_switches')]),
               edit(at('slot_drawn_switches'), int(c[at('slot_drawn_switches')]) + 1), edit(at('drawn_switches'), 99),
               change('EXPERIMENT.txt', 'x', 'x MAC_MATH=safe') if not safe else change('EXPERIMENT.txt', 'safe', 'no')]
        if safe:
            bad += [change('log', 'MAC_MATH,F,safe', 'MAC_MATH,F,fast'), change('log', f'MAC_MATH,town,safe,{lib},0,1\n', ''), change('log', ',2,0\n', ',0,1\n'),
                    change('log', f'town,safe,{lib},0,1', f'town,safe,{lib},2,0'), change('run_meta.json', '"MAC_MATH": "safe"', '"X": "safe"')]
        else: bad += [{**files, 'log': lines}]
        for i, b in enumerate(bad):
            assert b != files, i
            assert 'AssertionError' in refused(b).stderr, f'edited folder {i} was accepted'
        print(f'check.py: {len(bad)} edited folders refused')
print(f'all passed, files in {T}')
