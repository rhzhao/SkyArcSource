"""Does extra_check.py accept the frozen batches and refuse everything else? Python only, for the main thread.
All runs here are SYNTHETIC: made up in tmp/, empty sparse pictures, invented times. They test the checker and prove nothing
about the renderer. No run of the archive is read or changed. Needs jobs/A/r2/slots and r5b/libraries.tsv. tmp/ is left in place."""
from pathlib import Path
import contextlib, csv, io, json, os, shutil, sys, tempfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import extra_check as E

F = E.F
FROZEN = E.SPEC
# Written a second time by hand, so a slip in extra_check.py does not pass unseen.
WANT = {'repa': ('native03', False, 211, 610, 400, 'F F a_R2N F a_R2W F a_R2C F a_W1 F a_W1 F a_R2C F a_R2W F a_R2N F F'),
        'repx': ('x04', False, 211, 610, 400, 'XF XF XB XF XD XF X1 XF X1 XF XD XF XB XF XF'),
        'xold': ('x04', True, 306, 339, 34, 'XF XD X1 XF'), 'xlake': ('x04', True, 420, 449, 30, 'XF XD X1 XF'),
        'xeast': ('x04', True, 548, 579, 32, 'XF XD X1 XF'), 'xlast': ('x04', True, 580, 610, 31, 'XF XD X1 XF')}
# Facade page masks 1..22 of F, as in the finished runs
MASKS = ('1fdc300000001 1001c02306000001 c00200000001 24005e84304000001 1001002300000001 9001c82303000001 1402300000001 1402300000001 '
         '1402300000001 c0005fea307000001 1c02303000001 1992300000001 1092300000001 1092300000001 1092300000001 1092300000001 '
         '1092300000001 82001c92302000001 11011ffebc1814041 1001fb2300000001 1000402304000001 a05c00306000001').split()
ALL = tuple(range(1, 23))


def table(path, head, rows):
    with open(path, 'w', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(head.split(','))
        w.writerows(rows)


def make(root, name, spec=None, drawn=ALL):
    """A complete made-up batch: logs, plan, runs, lineage. drawn: the pages with a draw."""
    spec = spec or E.SPEC[name]
    ids, per, role = list(spec.frames), spec.period, 'read' if spec.read else 'time'
    native = spec.binary == 'native03'
    for x in ('logs', 'runs', 'archive/lineage'): (root / x).mkdir(parents=True, exist_ok=True)
    for i, tag in enumerate(spec.arms, 1):
        run = f'{name}-{i:02}-{tag}'
        d = root / 'runs' / run
        d.mkdir()
        env, f_arm = E.env_of(spec, tag, run), tag in ('F', 'XF')
        books = [F.P.PIN[per], *F.digests(env)]
        slot = F.slot_of(env) if native else lambda m, u: 0
        slots = [slot(int(m, 16), True) for m in MASKS]
        used = [slots[p - 1] for p in drawn]
        size = lambda p: 300 + 3 * p
        table(d / 'observed.csv', 'serial,t,rep,role,library,origin,sha,rt,planar,uploads,charged,eye_x,eye_y,eye_z,px,py,pz,cpu_ms,gpu_start,gpu_end,gpu_ms,heat,allocated,heat_before,read_blits',
              [[s, f'{s / 30:.7f}', 0, role, per + 2, 'F', F.P.PIN[per], 'true', 'true', 0, 0, -29, 4, 5, s, 100, -s, '1.0', f'{1000 + s / 50:.9f}', f'{1000 + s / 50 + .005:.9f}',
                '5.000000', 0, 1, 0, 3 if spec.read else 0] for s in ids])
        table(d / 'draws.csv', 'serial,rep,page,first_index,end_index,index_bytes,alternate', [[s, 0, p, 1000 * p, 1000 * p + size(p), 4, int(slots[p - 1] > 0)] for s in ids for p in drawn])
        log = [f'MAC_SEQ_WARM,{ids[0]},{k},{0 if k else 75},{0 if k else 117364488}' for k in range(4)]
        if native:
            table(d / 'routes.csv', 'serial,rep,role,mode,library,shader,pages,active_draws,page_switches,drawn_switches,control,facade_binds',
                  [[s, 0, role, env['SKYARC_LAB_GATE'], per + 2, E.sha(Path(env['MAC_MULTI']).read_bytes()) if 'MAC_MULTI' in env else F.P.PIN[per], 22, sum(n > 0 for n in used), F.flips([n > 0 for n in slots]), F.flips([n > 0 for n in used]), env['SKYARC_CONTROL'], 22] for s in ids])
            rows, last_bind, last_draw = [], None, None
            for p, (m, n) in enumerate(zip(MASKS, slots), 1):
                bind, draw = int(last_bind not in (None, n)), int(p in drawn and last_draw not in (None, n))
                last_bind = n
                if p in drawn: last_draw = n
                rows.append([p, n, 'made-up', books[n], m, int(p in drawn), size(p) if p in drawn else 0, role, 'made-up', 1, bind, draw, '-', 0, 1])
            table(d / 'multi.csv', 'serial,rep,page,slot,name,digest,mask,draws,indices,role,reason,uniform,bind_switch,draw_switch,clean,clean_ns,bound', [[s, 0, *r] for s in ids for r in rows])
        else:
            kind, arm, src, digest = E.x_proof(tag, per)
            table(d / 'routes.csv', 'serial,rep,role,mode,library,shader,pages,active_draws,switches', [[s, 0, role, 'F', per + 2, F.P.PIN[per], 22, 0, 0] for s in ids])
            flags = [str(kind in x).lower() for x in ('CDN', 'DN', 'CD')]
            table(d / 'switch.csv', 'serial,rep,role,variant,aux,resolve,mask,applied,src,resolve_arm,resolve_sha', [[s, 0, role, kind, *flags, 0 if f_arm else k, src, arm, digest] for k, s in enumerate(ids, 1)])
            proof = 'none,none,none' if f_arm else f'{arm},{src},{digest}'
            log += [f'MAC_SEQ_X,{ids[0]},{k},{kind},{0 if f_arm else k + 1},{proof}' for k in range(4)]
            if not f_arm: log.append(f'xresolve kind={kind} resolve={arm} sha={src if arm == "none" else digest} store={src} period={E.PERIODS[per]}')
        log += [f'MAC_SEQ,{s},{2 + 4 * (s - 1)},75,00000000made0up0' for s in ids]
        (root / 'logs' / f'{run}.log').write_text('\n'.join(log) + '\n')
        names = [f'{s:02d}-0000.bgra' for s in ids] if spec.read else []
        for sub, n in (('.', F.X2.FULL), ('main', F.X2.FULL), ('planar', F.X2.PLANAR)):
            if names: (d / sub).mkdir(exist_ok=True)
            for x in names:
                with open(d / sub / x, 'wb') as f: f.truncate(n)
        meta = dict(name=run, tag=tag, period=per, read=spec.read, seq=True, binary=spec.binary, exe_sha=F.EXE[spec.binary], cwd=str(E.BASE / 'work' / E.WORK[spec.binary]),
                    cmd=[str(E.BASE / 'archive' / spec.binary), *E.CMD], env=env, lineage=None, start=f'{i:02}a', end=f'{i:02}b', driver='made-up driver', guard='made-up guard',
                    exit=0, overlap=[], complete=True, peak_heat=0, formal=len(ids), alternate=sum(n > 0 for n in used) * len(ids), gpu_mean=None if spec.read else 5.,
                    files={x: 'made-up' for x in ('observed.csv', *names)}, taps={f'{k}/{x}': 'made-up' for k in ('main', 'planar') for x in names})
        if 'MAC_MULTI' in env:
            b = Path(env['MAC_MULTI']).read_bytes()
            (d / 'multi-plan.tsv').write_bytes(b)
            text = '\n'.join(['period\tbase_sha256\tsha256\tdusk_sha256\tpath', *[f'{per}\t{F.P.PIN[per]}\t{h}\tmade-up\tmade-up' for h in dict.fromkeys(books[1:])]]) + '\n'
            meta.update(manifest=E.sha(b), active_slots=sorted({n for n in used if n}), lineage=E.sha(text.encode()))
            (root / 'archive/lineage' / f'{meta["lineage"]}.tsv').write_text(text)
            env['MAC_LINEAGE'] = str(E.BASE / 'archive/lineage' / f'{meta["lineage"]}.tsv')
        (root / 'logs' / f'{run}.json').write_text(json.dumps(meta, indent=2))
    (root / 'logs' / f'{name}-plan.json').write_text(json.dumps(dict(tags=spec.arms, binary=spec.binary, read=spec.read, period=per, sequence=True, points=ids,
                                                                    executable=F.EXE[spec.binary], driver='made-up driver', guard='made-up guard')))


def verdict(root, name):
    """(error or None, printed text)"""
    F.M = F.HERE = root
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out): E.batch(name)
    except (AssertionError, KeyError, ValueError, TypeError, OSError) as e: return f'{type(e).__name__}: {e}', out.getvalue()
    return None, out.getvalue()


def js(change):
    def go(p):
        d = json.loads(p.read_text())
        change(d)
        p.write_text(json.dumps(d, indent=2))
    return go


def cell(col, value, row=0):
    """One value of one CSV row."""
    def go(p):
        with open(p, newline='') as f: rows = list(csv.reader(f))
        rows[1:][row][rows[0].index(col)] = value
        with open(p, 'w', newline='') as f: csv.writer(f, lineterminator='\n').writerows(rows)
    return go


def env(**kw): return js(lambda d: d['env'].update(kw))
def field(**kw): return js(lambda d: d.update(kw))
def text(old, new): return lambda p: p.write_text(p.read_text().replace(old, new, 1))
def cut(p): p.write_text(p.read_text().rstrip('\n').rsplit('\n', 1)[0] + '\n')


def cases():
    """batch, what, word of the refusal, file, change. Without a change the file is deleted."""
    n, w, c = 'repa0-03-a_R2N', 'repa0-05-a_R2W', 'repa0-07-a_R2C'
    b, x, xf = 'repx0-03-XB', 'repx0-07-X1', 'repx0-02-XF'
    r = 'xold0-02-XD'
    dusk = E.XLIB[1][0]
    return [
        ('repa0', 'last F missing', 'missing arms', 'logs/repa0-19-F.json', None),
        ('repa0', 'no plan file', 'plan file is missing', 'logs/repa0-plan.json', None),
        ('repa0', 'plan with another order', 'plan file differs', 'logs/repa0-plan.json', js(lambda d: d['tags'].reverse() or d['tags'].insert(0, 'F'))),
        ('repa0', 'plan with other points', 'plan file differs', 'logs/repa0-plan.json', js(lambda d: d['points'].pop())),
        ('repa0', 'driver changed inside the batch', 'driver or guard', f'logs/{c}.json', field(driver='other')),
        ('repa0', 'unexplained unfinished arm', 'unaccounted attempt', f'logs/{c}.json', field(complete=False)),
        ('repa0', 'other executable', 'other host or command', f'logs/{c}.json', field(exe_sha='f' * 64)),
        ('repa0', 'other host name', 'other host or command', f'logs/{c}.json', field(binary='native04')),
        ('repa0', 'record of the other period', 'record differs', f'logs/{c}.json', field(period=1)),
        ('repa0', 'warm frames', "environment differs in ['SKYARC_WARM']", f'logs/{c}.json', env(SKYARC_WARM='2')),
        ('repa0', 'lazy binding', "environment differs in ['MAC_DEFER']", f'logs/{c}.json', env(MAC_DEFER='1')),
        ('repa0', 'a_R2C with the table of a_R2W', "environment differs in ['MAC_MULTI']", f'logs/{c}.json', env(MAC_MULTI=E.table_of('a_R2W', 0))),
        ('repa0', 'clear dusk table in daylight', "environment differs in ['MAC_MULTI']", f'logs/{c}.json', env(MAC_MULTI=E.table_of('a_R2C', 1))),
        ('repa0', 'F with a slot table', 'environment differs', 'logs/repa0-02-F.json', env(MAC_MULTI=E.table_of('a_R2C', 0))),
        ('repa0', 'table copy of the run differs', 'other slot table', f'runs/{n}/multi-plan.tsv', cut),
        ('repa0', 'route of another table', 'routes.csv shows', f'runs/{n}/routes.csv', cell('shader', 'e' * 64)),
        ('repa0', 'lineage of another table', 'lineage', f'logs/{n}.json', field(lineage='0' * 64)),
        ('repa0', 'recorded slots incomplete', 'active slots', f'logs/{w}.json', field(active_slots=[1, 3])),
        ('repa0', 'heat 1 in the record of a timing', 'heat 1', f'logs/{w}.json', field(peak_heat=1)),
        ('repa0', 'heat 1 before one frame', 'heat', f'runs/{w}/observed.csv', cell('heat_before', '1')),
        ('repa0', 'other library bound', 'another library than slot', f'runs/{c}/multi.csv', cell('digest', 'e' * 64, 4)),
        ('repa0', 'page in the wrong slot', 'slot 0', f'runs/{c}/multi.csv', cell('slot', '0', 4)),
        ('repa0', 'one frame lost', 'frames', f'runs/{w}/observed.csv', cut),
        ('repa0', 'picture in a timing', 'pictures on disk', f'runs/{w}/0211-0000.bgra', lambda p: p.write_bytes(b'x')),
        ('repx0', 'XB ran as XD', 'environment differs', f'logs/{b}.json', env(SKYARC_XFULL='D')),
        ('repx0', 'X1 with the base resolve', 'environment differs', f'logs/{x}.json', env(SKYARC_X_RESOLVE='base')),
        ('repx0', 'taps in a timing', "environment differs in ['SKYARC_TAP']", f'logs/{x}.json', env(SKYARC_TAP='yes')),
        ('repx0', 'X1 row shows the base resolve', 'X work is not X1', f'runs/{x}/switch.csv', cell('resolve_arm', 'base')),
        ('repx0', 'X skipped the last frame', 'X work is not X1', f'runs/{x}/switch.csv', cell('applied', '2', -1)),
        ('repx0', 'clear dusk store in daylight', 'X work is not XB', f'runs/{b}/switch.csv', cell('src', dusk)),
        ('repx0', 'X applied in F', 'X work is not XF', f'runs/{xf}/switch.csv', cell('applied', '1')),
        ('repx0', 'preheat without X', 'preheat proof', f'logs/{x}.log', text('MAC_SEQ_X,211,3,', 'MAC_SEQ_Y,211,3,')),
        ('repx0', 'other library compiled', 'compiled library', f'logs/{x}.log', text('xresolve kind=D resolve=r1', 'xresolve kind=D resolve=r2')),
        ('repx0', 'a facade left F', 'F route', f'runs/{x}/routes.csv', cell('active_draws', '1')),
        ('repx0', 'other pose', 'pose differs', f'runs/{x}/observed.csv', cell('px', '1', 1)),
        ('xold0', 'one layer only', "environment differs in ['SKYARC_TAP']", f'logs/{r}.json', env(SKYARC_TAP='no')),
        ('xold0', 'one planar picture missing', 'pictures in planar', f'runs/{r}/planar/306-0000.bgra', None),
        ('xold0', 'short main picture', 'pictures in main', f'runs/{r}/main/306-0000.bgra', lambda p: os.truncate(p, 4)),
        ('xold0', 'final picture missing', 'pictures on disk', f'runs/{r}/306-0000.bgra', None),
        ('xold0', 'layer missing in the record', 'recorded pictures', f'logs/{r}.json', js(lambda d: d['taps'].popitem())),
        ('xold0', 'read run used as a timing', 'no timing', f'logs/{r}.json', field(gpu_mean=5.)),
        ('xold0', 'heat 2 in a read run', 'heat 2', f'logs/{r}.json', field(peak_heat=2)),
        ('xold0', 'one read blit instead of three', 'row read 1', f'runs/{r}/observed.csv', cell('read_blits', '1')),
    ]


def main():
    (HERE / 'tmp').mkdir(exist_ok=True)
    root, results = Path(tempfile.mkdtemp(prefix='extra-', dir=HERE / 'tmp')), []

    def refuse(what, where, name, word):
        e = verdict(where, name)[0]
        good = bool(e) and word in e
        results.append(good)
        print('ok  ' if good else 'MISS', f'{name}: {what} |', (e or 'accepted')[:170])

    assert set(FROZEN) == {f'{k}{p}' for k in WANT for p in (0, 1)}
    for k, (binary, read, a, b, count, arms) in WANT.items():
        for p in (0, 1):
            s = FROZEN[f'{k}{p}']
            assert (s.binary, s.period, s.read, s.frames[0], s.frames[-1], len(s.frames), ' '.join(s.arms)) == (binary, p, read, a, b, count, arms), k
    P = F.P
    assert FROZEN['repa0'].arms == P.order('a', 0) and FROZEN['repa1'].arms == P.order('a', 1), 'repa is not in the order of seqa'

    # Every batch passes: one native and one X timing and all reads in full length, the other two timings with three frames.
    short = {k: s._replace(frames=s.frames[:3]) for k, s in FROZEN.items()}
    for name in FROZEN:
        E.SPEC = short if name in ('repa1', 'repx0') else FROZEN
        make(root / 'good', name)
        e, said = verdict(root / 'good', name)
        assert e is None, f'{name}: {e}'
        read = FROZEN[name].read
        assert f'ACCEPTED {name}:' in said and ('NOT A TIMING' in said) == read, said
        head = (root / 'good/out' / f'{name}-frames.csv').read_text().splitlines()[0]
        assert ('_ms' in head) != read, head
        print('pass', name, len(E.SPEC[name].frames), 'made-up frames')

    E.SPEC = short
    small = root / 'small'
    for name in ('repa0', 'repx0', 'xold0'):
        make(small, name)
        assert verdict(small, name)[0] is None, verdict(small, name)
    for name, what, word, file, change in cases():
        p = small / file
        old = p.read_bytes() if p.exists() and p.suffix != '.bgra' else None
        size = p.stat().st_size if p.exists() else None
        if change is None: p.unlink()
        else:
            change(p)
            assert old is None or p.read_bytes() != old, (what, 'nothing changed')
        refuse(what, small, name, word)
        if old is not None: p.write_bytes(old)
        elif size is None: p.unlink()
        else:
            with open(p, 'wb') as f: f.truncate(size)
    for name in ('repa0', 'repx0', 'xold0'): assert verdict(small, name)[0] is None, name

    # Retries: a thermal rejection is fine, a second finished run is not.
    src, again = small / 'logs/repa0-03-a_R2N.json', small / 'logs/repa0r1-03-a_R2N.json'
    shutil.copy(src, again)
    refuse('arm finished twice', small, 'repa0', 'finished twice')
    field(name=again.stem, complete=False, rejected='thermal')(again)
    e, said = verdict(small, 'repa0')
    assert e is None and again.stem in said, e
    again.rename(small / 'logs/repa0r1-04-a_R2N.json')
    refuse('retry under another arm', small, 'repa0', 'not the planned label')

    # Whole batches that are consistent in themselves but not the frozen ones.
    s = short['repa0']
    for i, (name, what, word, spec, drawn) in enumerate((
            ('repa0', 'two candidates exchanged', 'not the planned label', s._replace(arms='F F a_R2W F a_R2N F a_R2C F a_W1 F a_W1 F a_R2C F a_R2N F a_R2W F F'.split()), ALL),
            ('repa0', 'slots h and o never draw', 'active slots', s, (6, 7, 8, 9, 10)),
            ('repa0', 'clear dusk under the daylight name', 'plan file differs', s._replace(period=1), ALL),
            ('repa0', 'range one frame later', 'plan file differs', s._replace(frames=range(212, 215)), ALL),
            ('xlake0', 'range one frame later', 'plan file differs', short['xlake0']._replace(frames=range(421, 424)), ALL),
            ('xlast1', 'timing instead of pictures', 'plan file differs', short['xlast1']._replace(read=False), ALL),
            ('repx1', 'pictures instead of timing', 'plan file differs', short['repx1']._replace(read=True), ALL),
            ('xeast0', 'labels of motionx', 'not the planned label', short['xeast0']._replace(arms='XF X1 XD XF'.split()), ALL))):
        make(root / f'other{i}', name, spec, drawn)
        refuse(what, root / f'other{i}', name, word)
        if 'never draw' in what:  # the same with a forged record: the draws themselves must refuse it
            for p in (root / f'other{i}/logs').glob('repa0-*-a_*.json'): js(lambda d: d.update(active_slots=list(range(1, E.SLOTS[d['tag']] + 1))))(p)
            refuse(what + ', record forged', root / f'other{i}', name, 'slots [1, 2] never draw')
    for name in ('repa2', 'repa', 'xold', 'seqa0', 'motionx0', 'repa0r1'): refuse('name', small, name, 'not in the frozen table')
    print(f'{sum(results)}/{len(results)} refused for the expected reason, 12 synthetic batches accepted, files in {root}')
    return not all(results)


if __name__ == '__main__': sys.exit(main())
