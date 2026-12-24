#!/usr/bin/env python3
"""Positive and negative controls for proof.py. Reads finished text records, changes copies in memory only.

  python3 -B controls.py        writes controls.json, exit 0 only if every good batch passes and every fault is caught for its own reason

Real batches: q2x0 q2x1 q2xi0 q2xi1 t2x0up t2xi0up (the last one holds a real rejected run and its r1 retry).
Made-up batches: continuous runs, because no real one exists yet. Built from the host's own print statements
(work/x4 review.rs) and also shown to E1's sealed checker. They prove the rules, not that motionx or seqx is good.
After a planted change the record is sealed again (file digests, run_meta.json, receipts where they would follow),
so a fault is found by its meaning and not merely because a digest moved.
"""
import contextlib, copy, csv, io, json, re, sys, tempfile
import datetime as dt
from pathlib import Path
import proof as P

H = Path(__file__).resolve().parent


def fresh(b):
    c = dict(b); c['siblings'] = dict(b['siblings']); c['bin'] = dict(b['bin']); c['lineage'] = dict(b['lineage'])
    c['runs'] = {k: {**v, 'text': dict(v['text']), 'size': dict(v['size']), 'sha': dict(v['sha'])} for k, v in b['runs'].items()}
    return c


def pick(b, tag, i=0): return [n for n in b['runs'] if n.endswith('-'+tag)][i]


def seal(b, n, record=None):
    """Bring digests, run_meta and the log-side copy back in line with changed texts."""
    ev = b['runs'][n]; d = record or json.loads(ev['json'])
    for k, t in ev['text'].items():
        if ev['sha'].get(k) and k in d['files']: ev['sha'][k] = d['files'][k] = P.sha(t)
    ev['json'] = ev['meta'] = b['siblings'][n] = json.dumps(d, indent=2)+'\n'


def cells(name, change, where=lambda i, r: True):
    """Edit one CSV of one run."""
    def go(b, n):
        ev = b['runs'][n]; head, body = P.table(ev['text'][name]); out = io.StringIO(); w = csv.DictWriter(out, head, lineterminator='\n'); w.writeheader(); hit = 0
        for i, r in enumerate(body):
            r = dict(r)
            if where(i, r): r.update(change(r) if callable(change) else change); hit += 1
            w.writerow(r)
        assert hit; ev['text'][name] = out.getvalue()
    return go


def logs(old, new, count=0):
    def go(b, n):
        ev = b['runs'][n]; t = re.sub(old, new, ev['log'], count=count, flags=re.M); assert t != ev['log'], old; ev['log'] = t
    return go


def rec(**v):
    def go(b, n):
        d = json.loads(b['runs'][n]['json'])
        for k, x in v.items():
            if k == 'env': d['env'].update(x); [d['env'].pop(q) for q, y in x.items() if y is None]
            else: d[k] = x
        b['runs'][n]['json'] = json.dumps(d)
    return go


def do(tag, *acts, i=0):
    def go(b):
        n = pick(b, tag, i)
        for a in acts: a(b, n)
        seal(b, n)
    return go


def everywhere(*acts):
    def go(b):
        for n in list(b['runs']):
            for a in acts: a(b, n)
            seal(b, n)
    return go


def swap_text(b, n, other, keep=()):
    """n keeps its name but holds other's evidence."""
    for k in ('text', 'log', 'size', 'sha'):
        if k not in keep: b['runs'][n][k] = copy.copy(b['runs'][other][k])


def relabel(tag, other):
    """The record says `tag`; switch.csv and log are those of `other`."""
    def go(b):
        n, o = pick(b, tag), pick(b, other); b['runs'][n]['text']['switch.csv'] = b['runs'][o]['text']['switch.csv']; b['runs'][n]['log'] = b['runs'][o]['log']; seal(b, n)
    return go


def listed(f):
    def go(b): t = f(b['list']); assert t != b['list']; b['list'] = t
    return go


def rename(b, old, new):
    b['runs'][new] = b['runs'].pop(old); b['siblings'][new] = b['siblings'].pop(old); b['list'] = b['list'].replace(old+',', new+',')
    if b['xproof']: b['xproof'] = b['xproof'].replace(old+',', new+',')
    d = json.loads(b['runs'][new]['json']); d['name'] = d['env']['SKYARC_TEST_ID'] = new
    b['runs'][new]['json'] = json.dumps(d); seal(b, new)
    b['runs'] = {r['run']: b['runs'][r['run']] for r in P.table(b['list'])[1]}


def drop(tag):
    def go(b):
        n = pick(b, tag); del b['runs'][n], b['siblings'][n]
        for k in ('list', 'xproof'):
            if b[k]: b[k] = ''.join(l for l in b[k].splitlines(True) if not l.startswith(n+','))
    return go


def retry_original(b):
    """The trap: the rejected 05-XI2 left exit 0, a log and tables. List it, with its real files, instead of r1-05-XI2."""
    good = 't2xi0upr1-05-XI2'; old = 't2xi0up-05-XI2'; ev = b['runs'].pop(good); d = json.loads(b['siblings'][old])
    root = P.M/'runs'/old
    ev.update(json=b['siblings'][old], meta='', log=(P.M/f'logs/{old}.log').read_text(), mtime=(P.M/f'logs/{old}.log').stat().st_mtime, text={k: (root/k).read_text() for k in ev['text']})
    b['runs'][old] = ev; b['list'] = b['list'].replace(good, old)
    b['runs'] = {r['run']: b['runs'][r['run']] for r in P.table(b['list'])[1]}
    assert d['exit'] == 0 and 'complete' not in d


def retry_both(b):
    old = 't2xi0up-05-XI2'; d = json.loads(b['siblings']['t2xi0upr1-05-XI2']); d.update(name=old, start='2026-12-22T16:59:45.900000-08:00'); d['env']['SKYARC_TEST_ID'] = old; b['siblings'][old] = json.dumps(d)


def sibling(name, **v):
    def go(b): d = json.loads(b['siblings'][name]); d.update(v); b['siblings'][name] = json.dumps(d)
    return go


# ---------------------------------------------------------------- made-up continuous batches
def made(name, tags, p, read, pts=range(306, 311)):
    """Text of a finished continuous x04 batch, from the print statements of review.rs."""
    pts = list(pts); b = dict(name=name, runs={}, siblings={}, bin={'x04': P.HOST['x04'][1]}, lineage={}); rows, xp = [], []; clock = 1.8e9; names = []
    donor = json.loads((P.M/'logs/q2x0-01-XF.json').read_text()); platform = (P.M/'runs/q2x0-01-XF/platform.txt').read_text()
    csvt = lambda head, body: head+'\n'+''.join(','.join(map(str, r))+'\n' for r in body)
    for i, tag in enumerate(tags, 1):
        n = f'{name}-{i:02d}-{tag}'; names.append(n); kind, arm, src, res = P.libs(tag, p); role = 'read' if read else 'time'; F = P.LIB[p]['F']; lib = p+2
        f3 = tuple(P.low(kind in t) for t in ('CDN', 'DN', 'CD')); tm = lambda s: f'{(s-1)/30-2:.7f}'; g = lambda s: 100+s/30
        text = {'platform.txt': platform,
            'observed.csv': csvt('serial,t,rep,role,library,origin,sha,rt,planar,uploads,charged,eye_x,eye_y,eye_z,px,py,pz,cpu_ms,gpu_start,gpu_end,gpu_ms,heat,allocated,heat_before,read_blits',
                [(s, tm(s), 0, role, lib, 'F', F, 'true', 'true', s % 2, 64*(s % 2), 0, 0, 0, 6.5*s, 371, -2703, '0.200000', f'{g(s):.9f}', f'{g(s)+.009:.9f}', '9.000000', 0, 1728856064, 0, 3*read) for s in pts]),
            'routes.csv': csvt('serial,rep,role,mode,library,shader,pages,active_draws,switches', [(s, 0, role, 'F', lib, F, 22, 0, 0) for s in pts]),
            'draws.csv': csvt('serial,rep,page,first_index,end_index,index_bytes,alternate', [(s, 0, 1, 0, 165738, 4, 0) for s in pts[:-1]]),
            'switch.csv': csvt('serial,rep,role,variant,aux,resolve,mask,applied,src,resolve_arm,resolve_sha', [(s, 0, role, kind, *f3, 0 if kind == 'F' else j+1, src, arm, res) for j, s in enumerate(pts)])}
        host = next(l for l in (P.M/f'logs/q2x{p}-01-XF.log').read_text().splitlines() if l.startswith('Duo219 requested='))
        log = [f'running 1 test\ntest apple::review::arc07_research231 ... MAC_Q2 target=macos desktop=true pid={900+i} read={P.low(read)} warm=0 reps=1', host]
        if kind != 'F': log.append(f'xresolve kind={kind} resolve={arm} sha={src if arm == "none" else res} store={src} period={P.PERIOD[p]}')
        log.append('Arc07 "Apple M5 Pro" '+host)
        proof = ('none',)*3 if kind == 'F' else (arm, src, res)
        for j in range(4): log += [f'MAC_SEQ_WARM,{pts[0]},{j},0,0', f'MAC_SEQ_X,{pts[0]},{j},{kind},{0 if kind == "F" else j+1},'+','.join(proof)]
        log += [f'MAC_SEQ,{s},{2+4*(s-1)},9,{s:016x}' for s in pts]+['ok', '', 'test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 303 filtered out; finished in 9.0s', '']
        size, dig = {k: len(t) for k, t in text.items()}, {k: P.sha(t) for k, t in text.items()}; pics = {}
        if read:
            for sub, z in P.SIZE.items():
                for s in pts: pics[(sub+'/' if sub else '')+f'{s:02d}-0000.bgra'] = z
        size.update(pics, **{'run_meta.json': 1}); dig.update({k: P.sha(n+k) for k in pics}, **{'run_meta.json': '-'})
        at = lambda s: dt.datetime.fromtimestamp(clock+s, dt.timezone.utc).isoformat()
        d = {**donor, **dict(name=n, tag=tag, period=p, read=read, seq=True, start=at(0), end=at(9), preflight=[[at(-2), {}]], formal=len(pts), peak_heat=0,
             files={k: v for k, v in dig.items() if '/' not in k and k != 'run_meta.json'}, taps={k: v for k, v in dig.items() if '/' in k},
             env=P.environment(n, tag, 'x04', p, ','.join(map(str, pts)), read, 0, 1, True, read, None))}
        b['runs'][n] = dict(json='', meta='', log='\n'.join(log), mtime=clock+9, text=text, size=size, sha=dig); seal(b, n, d); clock += 20
        rows.append((n, 'x04', tag, p, read, len(pts), 0, 5, 0, 0, 0, 0, 0, 0)); xp.append((n, kind, p, F, src, arm, res, 0 if kind == 'F' else len(pts), len(pts)))
    b['list'] = csvt('run,binary,tag,period,read,n,heat,samples,any_uploads,cpu_encode,max_alloc_mib,hits,draws,tri_pct', rows)
    b['xproof'] = csvt('run,variant,period,F,store,resolve,digest,applied,formal', xp)
    ref = [i for i, t in enumerate(tags) if t == 'XF']; pairs = [(k, i) for lo, hi in zip(ref, ref[1:]) for i in range(lo+1, hi+1) for k in ([lo] if i == hi else [lo, hi])]
    b['seqproof'] = ''.join(f'{names[k]} {names[i]} 0 {names[k]}: ok\npairs=5 same_start=True\n \n' for k, i in pairs)
    return b


def through_sealed(b):
    """The made-up batch must satisfy E1/E2's sealed readers through proof.sealed(), and a spoilt copy must not."""
    (H/'tmp').mkdir(exist_ok=True); runs = P.audit(b)[1]; home = P.M
    with tempfile.TemporaryDirectory(dir=H/'tmp') as t:
        t = Path(t); (t/'runs').mkdir(); (t/'logs').mkdir(); (t/'jobs').symlink_to(home/'jobs')
        for r, ev in b['runs'].items():
            (t/'runs'/r).mkdir(); (t/f'logs/{r}.log').write_text(ev['log'])
            for k, v in ev['text'].items(): (t/'runs'/r/k).write_text(v)
        try:
            P.M = t; good, n = P.sealed(b, runs); victim = pick(b, 'X2'); q = t/f'logs/{victim}.log'
            q.write_text(q.read_text().replace('MAC_SEQ_X,306,2,D,3,r2', 'MAC_SEQ_X,306,2,D,3,r1')); spoilt, _ = P.sealed(b, runs)
        finally: P.M = home
    assert good == [] and [v[:2] for v in spoilt] == [('SEALED', victim)], (good, spoilt)
    return n


def moved_sources():
    """One watched file at a time gets another digest."""
    true = P.file_sha; n = 0; assert P.sources() == []
    for f in ('jobs/X/r2/pins.json', 'jobs/X/r2/check.py', 'jobs/E1/x2/check.py', 'work/x4/graphics/src/apple/scene.rs', 'work/x4/graphics/src/apple/xresolve_r2_clear_dusk.metal',
              'work/host3/graphics/src/apple/bench219/F/clear_dusk.metal', 'jobs/X/r2/forward/r2/clear_dusk.metal'):
        try: P.file_sha = lambda p: '0'*64 if Path(p) == P.M/f else true(p); bad = P.sources()
        finally: P.file_sha = true
        assert len(bad) == 1 and bad[0][0] == 'SOURCE', (f, bad); n += 1
    host = P.HOST['x04']
    try: P.HOST['x04'] = (host[0], '0'*64, host[2]); bad = P.sources()
    finally: P.HOST['x04'] = host
    assert [v[0] for v in bad] == ['SOURCE'], bad
    return n+1


LAST = lambda i, r: r['serial'] == '610' and r['role'] == 'read'
D0, D1 = P.LIB
FAULTS = [
    # batch, name, code that must appear, change
    # Period
    ('q2x1', 'dusk_log_says_daylight', 'PERIOD', do('X2', logs('period=clear_dusk', 'period=daylight'))),
    ('q2x1', 'dusk_log_without_period', 'PERIOD', do('X2', logs(' period=clear_dusk', ''))),
    ('q2x1', 'day_resolve_at_dusk', 'SHADER', do('X2', cells('switch.csv', dict(resolve_sha=D0['r2'])))),
    ('q2x1', 'day_store_at_dusk', 'SHADER', do('X2', cells('switch.csv', dict(src=D0['store'])))),
    ('q2x1', 'day_pair_in_log_at_dusk', 'LINK', do('X2', logs(D1['r2'], D0['r2']), logs(D1['store'], D0['store']))),
    ('q2x1', 'one_row_day_library', 'PERIOD', do('X1', cells('observed.csv', dict(library='2'), LAST))),
    ('q2x1', 'record_period_flipped', 'ENV LINK LIST MIX PERIOD SHADER XPROOF', do('X2', rec(period=0))),
    ('q2xi1', 'forward_log_period', 'PERIOD', do('XI2', logs('^MAC_PERIOD,single,1', 'MAC_PERIOD,single,0'))),
    ('q2xi1', 'forward_day_library_at_dusk', 'LINK PERIOD', do('XI2', logs(D1['f_r2'], D0['f_r2']))),
    ('q2xi0', 'forward_other_manifest', 'LINEAGE', do('XI', logs('^(MAC_PERIOD,single,0,[0-9a-f]+),[0-9a-f]+', r'\1,'+'0'*64))),
    # Arm, tag, switch
    ('q2x0', 'X1_evidence_called_X2', 'ARM SHADER LINK', relabel('X2', 'X1')),
    ('q2x0', 'X2_evidence_called_X1', 'ARM SHADER LINK', relabel('X1', 'X2')),
    ('q2x0', 'XD_evidence_called_X2', 'ARM SHADER LINK', relabel('X2', 'XD')),
    ('q2x0', 'XB_evidence_called_XC', 'ARM LINK SWITCH', relabel('XC', 'XB')),
    ('q2x0', 'F_evidence_called_XB', 'ARM SHADER LINK SWITCH', relabel('XB', 'XF')),
    ('q2x0', 'one_row_other_arm', 'ARM', do('X2', cells('switch.csv', dict(resolve_arm='r1'), LAST))),
    ('q2x0', 'one_row_other_digest', 'SHADER', do('X2', cells('switch.csv', dict(resolve_sha=D0['r1']), LAST))),
    ('q2x0', 'log_other_arm', 'LINK', do('X2', logs('resolve=r2', 'resolve=r1'))),
    ('q2x0', 'log_two_libraries', 'LINK', do('X2', logs('^(xresolve .*)$', r'\1\n\1'))),
    ('q2x0', 'baseline_built_X', 'LINK', do('XF', logs('^Scene init', 'xresolve kind=B resolve=none sha=0 store=0 period=daylight\nScene init'))),
    ('q2x0', 'mask_off', 'SWITCH', do('X2', cells('switch.csv', dict(mask='false')))),
    ('q2x0', 'a_frame_skipped_X', 'SWITCH', do('X2', cells('switch.csv', lambda r: dict(applied=str(int(r['applied'])-1)), LAST))),
    ('q2x0', 'env_other_arm', 'ENV', do('X2', rec(env=dict(SKYARC_X_RESOLVE='r1')))),
    ('q2x0', 'env_extra_switch', 'ENV', do('X2', rec(env=dict(MAC_SEQUENCE='1')))),
    ('q2x0', 'env_missing_arm', 'ENV', do('X2', rec(env=dict(SKYARC_X_RESOLVE=None)))),
    ('q2x0', 'tag_not_in_name', 'ARM ENV LINK LIST PLAN SHADER TAG XPROOF', do('X2', rec(tag='X1'))),
    ('q2x0', 'wrong_binary', 'BINARY', do('X2', rec(exe_sha='0'*64))),
    ('q2x0', 'wrong_directory', 'BINARY', do('X2', rec(cwd=str(P.M/'work/x2')))),
    ('q2x0', 'binary_replaced_on_disk', 'BINARY', lambda b: b['bin'].update(x04='0'*64)),
    ('q2x0', 'host_program', 'SHADER', do('X2', cells('observed.csv', dict(sha=D1['F']), LAST))),
    ('q2x0', 'route_program', 'SHADER', do('X2', cells('routes.csv', dict(shader=D0['f_r2']), LAST))),
    ('q2x0', 'forward_library_in_X', 'LINK', do('X2', logs('^Scene init', 'MAC_LINK,P1B,2,0,facade_fs,ALT,none,1\nScene init'))),
    ('q2xi0', 'forward_wrong_library', 'SHADER', do('XI2', cells('routes.csv', dict(shader=D0['f_r1'])))),
    ('q2xi0', 'forward_page_fell_back', 'SHADER', do('XI2', cells('multi.csv', dict(slot='0', digest=D0['F']), lambda i, r: i == 7))),
    ('q2xi0', 'forward_draw_fell_back', 'DRAWS SHADER', do('XI2', cells('draws.csv', dict(alternate='0'), lambda i, r: i == 7))),
    # Taps, pictures, files
    ('q2x0', 'one_run_without_taps', 'MIX PICTURES TAP', do('X2', rec(env=dict(SKYARC_TAP='no')))),
    ('q2x0', 'one_row_one_blit', 'TAP', do('X2', cells('observed.csv', dict(read_blits='1'), LAST))),
    ('q2x0', 'tap_picture_lost', 'PICTURES FILES', do('X2', lambda b, n: b['runs'][n]['size'].pop('main/590-0001.bgra'))),
    ('q2x0', 'picture_short', 'PICTURES', do('X2', lambda b, n: b['runs'][n]['size'].update({'590-0001.bgra': 4}))),
    ('q2x0', 'picture_changed', 'FILES', do('X2', lambda b, n: b['runs'][n]['sha'].update({'590-0001.bgra': '0'*64}))),
    ('q2x0', 'picture_added', 'PICTURES FILES', do('X2', lambda b, n: b['runs'][n]['size'].update({'591-0001.bgra': P.SIZE['']}))),
    ('q2x0', 'table_changed_later', 'FILES', lambda b: b['runs'][pick(b, 'X2')]['sha'].update({'switch.csv': '0'*64})),
    ('q2x0', 'meta_differs', 'FILES', lambda b: b['runs'][pick(b, 'X2')].update(meta='{}')),
    ('q2x0', 'log_of_another_time', 'LOG', lambda b: b['runs'][pick(b, 'X2')].update(mtime=b['runs'][pick(b, 'XB')]['mtime'])),
    ('q2x0', 'log_failed_test', 'LOG', do('X2', logs('1 passed; 0 failed', '0 passed; 1 failed'))),
    ('q2x0', 'log_other_mode', 'LOG', do('X2', logs('read=true warm=1', 'read=false warm=2'))),
    # Rows, pairing, order
    ('q2x0', 'row_order', 'ROWS', do('X2', cells('observed.csv', dict(serial='611'), LAST))),
    ('q2x0', 'route_row_order', 'ROWS', do('X2', cells('routes.csv', dict(serial='611'), LAST))),
    ('q2x0', 'other_pose', 'PAIR', do('X2', cells('observed.csv', dict(eye_x='0'), LAST))),
    ('q2x0', 'other_draw_range', 'PAIR', do('X2', cells('draws.csv', dict(end_index='3'), lambda i, r: i == 7))),
    ('q2x0', 'draw_marked_as_trial', 'DRAWS SHADER', do('X2', cells('draws.csv', dict(alternate='1'), lambda i, r: i == 7))),
    ('q2x0', 'arm_missing', 'LIST PLAN', drop('XD')),
    ('q2x0', 'closing_baseline_missing', 'ORDER PLAN', lambda b: drop_last(b)),
    ('q2x0', 'other_batch_listed', 'LIST TAG', lambda b: rename(b, 'q2x0-06-X2', 'q2x9-06-X2')),
    ('q2x0', 'list_repeats_a_run', 'LIST', listed(lambda t: t+t.splitlines(True)[-1])),
    ('q2x0', 'list_wrong_tag', 'LIST', listed(lambda t: t.replace('q2x0-06-X2,x04,X2', 'q2x0-06-X2,x04,X1'))),
    ('q2x0', 'heat', 'HEAT', do('X2', cells('observed.csv', dict(heat_before='2'), LAST))),
    ('q2x0', 'compiler_overlap', 'STATE', do('X2', rec(overlap=[['t', {'cargo': 1}]]))),
    ('q2x0', 'other_driver', 'MIX', do('X2', rec(driver='0'*64))),
    ('q2x0', 'runs_overlap', 'ORDER', do('X2', rec(start='2026-12-22T16:56:00.000000-08:00'))),
    ('q2x0', 'xproof_missing', 'XPROOF', lambda b: b.update(xproof=None)),
    ('q2x0', 'xproof_other_digest', 'XPROOF', lambda b: b.update(xproof=b['xproof'].replace(D0['r2'], D0['r1']))),
    # Timing
    ('t2x0up', 'one_warm_frame', 'LOG ROWS WARM', do('X2', rec(env=dict(SKYARC_WARM='1')))),
    ('t2x0up', 'upload_in_timed_frame', 'WARM PAIR', do('X2', cells('observed.csv', dict(uploads='1'), lambda i, r: i == 11 and r['role'] == 'time' and r['uploads'] == '0'))),
    ('t2x0up', 'read_in_timing', 'TAP', do('X2', cells('observed.csv', dict(read_blits='1'), lambda i, r: i == 11 and r['role'] == 'time'))),
    ('t2x0up', 'gpu_ms_edited', 'ROWS', do('X2', cells('observed.csv', dict(gpu_ms='1.0'), lambda i, r: i == 11))),
    ('t2x0up', 'XN_in_timing', 'XN PLAN', lambda b: as_xn(b)),
    ('q2x0', 'XN_changed_nothing', 'XN', lambda b: dead_xn(b)),
    # Retries, on the real rejected run
    ('t2xi0up', 'rejected_original_listed', 'RECORD RETRY STATE', retry_original),
    ('t2xi0up', 'both_tries_accepted', 'RETRY', retry_both),
    ('t2xi0up', 'retry_hidden', 'RETRY', lambda b: b['siblings'].update({'t2xi0upr2-05-XI2': b['siblings']['t2xi0up-05-XI2']})),
    ('t2xi0up', 'rejected_without_reason', 'RETRY', sibling('t2xi0up-05-XI2', overlap=[])),
    ('t2xi0up', 'rejected_after_accepted', 'RETRY', sibling('t2xi0up-05-XI2', start='2026-12-22T18:00:00.000000-08:00')),
    ('t2xi0up', 'extra_number_unlisted', 'RETRY', lambda b: b['siblings'].update({'t2xi0up-07-XI2': b['siblings']['t2xi0up-05-XI2']})),
    # Continuous
    ('seqtime', 'gap', 'SEQ', everywhere(lambda b, n: renumber(b, n))),
    ('seqtime', 'preheat_lost', 'SEQ', do('X2', logs(r'^MAC_SEQ_WARM,306,3.*\n', ''))),
    ('seqtime', 'preheat_other_arm', 'SEQ', do('X2', logs(r'^(MAC_SEQ_X,306,2,D,3),r2', r'\1,r1'))),
    ('seqtime', 'preheat_forward', 'SEQ', do('X2', logs(r'^MAC_SEQ_X,306,0,D,1,.*', 'MAC_SEQ_X,306,0,F,0,none,none,none'))),
    ('seqtime', 'pose_line_lost', 'SEQ PAIR', do('X2', logs(r'^MAC_SEQ,308.*\n', ''))),
    ('seqtime', 'residency_differs', 'PAIR', do('X2', logs(r'^(MAC_SEQ,308,\d+),9', r'\1,8'))),
    ('seqtime', 'jump', 'SEQ PAIR', do('X2', cells('observed.csv', dict(px='0'), lambda i, r: i == 2))),
    ('seqtime', 'flag_missing', 'ENV', do('X2', rec(env=dict(MAC_SEQUENCE=None)))),
    ('seqtime', 'pair_receipt_missing', 'SEQPROOF', lambda b: b.update(seqproof=None)),
    ('seqtime', 'pair_receipt_failed', 'SEQPROOF', lambda b: b.update(seqproof=b['seqproof'].replace(' 0 ', ' 1 ', 1))),
    ('seqtime', 'pair_receipt_partial', 'SEQPROOF', lambda b: b.update(seqproof=b['seqproof'].split('\n \n', 1)[1])),
    ('seqtime', 'fixed_run_mixed_in', 'LOG ROWS', do('X2', rec(seq=False, env=dict(MAC_SEQUENCE=None, SKYARC_WARM='2', SKYARC_REPS='7')))),
    ('seqtime', 'picture_run_mixed_in', 'LIST MIX', lambda b: mix_modes(b)),
    ('seqtime', 'arm_count_offset', 'SWITCH', do('X2', cells('switch.csv', lambda r: dict(applied=str(int(r['applied'])+4))))),
    ('seqread', 'tap_picture_lost', 'PICTURES FILES', do('X2', lambda b, n: b['runs'][n]['size'].pop('planar/308-0000.bgra'))),
    ('seqread', 'dusk_as_day', 'PERIOD', do('X1', logs('period=clear_dusk', 'period=daylight'))),
    ('q2x0', 'continuous_lines_in_fixed', 'PAIR SEQ', do('X2', logs('^Scene init', 'MAC_SEQ,211,842,9,0\nScene init'))),
]


def mix_modes(b):
    """A sound continuous picture run of the same arm, inside a timing batch."""
    n = pick(b, 'X2'); o = made('seqtime', ['XF', 'X1', 'X2', 'XF'], 0, True); b['runs'][n] = o['runs'][n]; b['siblings'][n] = o['siblings'][n]


def dead_xn(b):
    n = pick(b, 'XN'); f = json.loads(b['runs'][pick(b, 'XF')]['json']); d = json.loads(b['runs'][n]['json'])
    for k in ('files', 'taps'):
        for q, h in f[k].items():
            if q.endswith('.bgra'): d[k][q] = h; b['runs'][n]['sha'].pop(q, None)
    seal(b, n, d)


def drop_last(b):
    n = list(b['runs'])[-1]; del b['runs'][n], b['siblings'][n]
    for k in ('list', 'xproof'): b[k] = ''.join(l for l in b[k].splitlines(True) if not l.startswith(n+','))


def as_xn(b):
    """A consistent XN run, evidence and all, in a timing batch."""
    old = 't2x0up-06-XD'; new = 't2x0up-06-XN'; rename(b, old, new); ev = b['runs'][new]
    cells('switch.csv', dict(variant='N', mask='false'))(b, new); logs('xresolve kind=D', 'xresolve kind=N')(b, new); rec(tag='XN', env=dict(SKYARC_XFULL='N'))(b, new); seal(b, new)
    b['list'] = b['list'].replace(new+',x04,XD', new+',x04,XN'); b['xproof'] = b['xproof'].replace(new+',D', new+',N'); assert ev


def renumber(b, n):
    ev = b['runs'][n]
    for f in ('observed.csv', 'routes.csv', 'switch.csv', 'draws.csv'): ev['text'][f] = re.sub('^310,', '311,', ev['text'][f], flags=re.M)
    ev['text']['observed.csv'] = re.sub(r'^311,[^,]+', f'311,{310/30-2:.7f}', ev['text']['observed.csv'], flags=re.M)
    ev['log'] = re.sub('^MAC_SEQ,310,1238', 'MAC_SEQ,311,1242', ev['log'], flags=re.M); rec(env=dict(SKYARC_POINTS='306,307,308,309,311'))(b, n)


def main():
    good, real = {}, ['q2x0', 'q2x1', 'q2xi0', 'q2xi1', 't2x0up', 't2xi0up']
    for n in real: good[n] = P.load(n, digests=False)
    good['seqtime'] = made('seqtime', ['XF', 'X1', 'X2', 'XF'], 0, False); good['seqread'] = made('seqread', ['XF', 'X1', 'X2', 'XF'], 1, True)
    fail = 0; result = dict(checker=P.file_sha(P.__file__), good={}, faults=[])
    for n, b in good.items():
        bad, runs, _ = P.audit(b); result['good'][n] = len(runs); fail += bool(bad)
        if bad: print('GOOD BATCH REJECTED', n, bad[:5])
    pairs = through_sealed(good['seqtime']); moved = moved_sources(); seen = set(); names = set()
    for base, name, codes, change in FAULTS:
        assert (base, name) not in names; names.add((base, name))
        b = fresh(good[base]); change(b); bad = P.audit(b)[0]; got = {v[0] for v in bad}; codes = set(codes.split()); ok = codes == got; fail += not ok; seen |= got
        result['faults'].append(dict(batch=base, fault=name, expected=sorted(codes), found=sorted(got), ok=ok, first=list(bad[0]) if bad else None))
        if not ok: print('MISSED' if not bad else 'WRONG REASON', base, name, 'expected', sorted(codes), 'found', sorted(got), bad[:3])
    # The untouched originals still pass, so no fault leaked into the next.
    for n, b in good.items(): fail += bool(P.audit(b)[0])
    codes = set(re.findall(r"(?:say|need)\((?:[^\n]*?, )?'([A-Z]+)', ", Path(P.__file__).read_text()))
    idle = sorted(codes-seen-{'SOURCE', 'SEALED', 'DN'}); fail += bool(idle)
    try: P.load('motionx_not_there'); fail += 1; print('MISSED unproduced batch')
    except FileNotFoundError: pass
    result.update(e1_pairs=pairs, moved_sources=moved, codes_seen=sorted(seen), codes_never_hit=idle, ok=not fail)
    (H/'controls.json').write_text(json.dumps(result, indent=1, ensure_ascii=False)+'\n')
    print(f"controls {'ok' if not fail else 'FAIL'}: {len(real)} real and 2 made-up batches pass, {sum(f['ok'] for f in result['faults'])}/{len(FAULTS)} faults caught for the expected reasons, {moved} moved sources caught, {pairs} made-up pairs also pass E1/E2 and a spoilt one does not" + (f', codes never hit {idle}' if idle else ''))
    return int(bool(fail))


if __name__ == '__main__': sys.exit(main())
