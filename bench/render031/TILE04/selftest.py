"""TILE04 self-test without the engine: patch a copy of four source files, then
run analyze.py on a synthetic run that imitates the probe's file formats.

  python3 -B selftest.py WORKDIR [RAW_CSV]

WORKDIR must not exist. RAW_CSV (read-only) supplies real Nora poses; the
synthetic stream model below is NOT the engine's and proves only the tooling.
"""
from pathlib import Path
import csv, json, math, shutil, subprocess, sys

HERE = Path(__file__).resolve().parent
TEMPLATE = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217/template')
SRC = ['graphics/src/apple/geometry.rs', 'graphics/src/apple/scene.rs',
       'graphics/src/apple/mod.rs', 'bench/render025/nora.rs']


def patch_test(work):
    root = work / 'root'
    for rel in SRC:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(TEMPLATE / rel, root / rel)
    sys.path.insert(0, str(HERE))
    import patch
    m = patch.apply(root)
    try:
        patch.apply(root)
        raise SystemExit('FAIL: second apply did not raise')
    except RuntimeError as e:
        print('ok second apply raises:', e)
    # Anchor drift must raise before anything is written.
    drift = work / 'drift'
    for rel in SRC:
        (drift / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(TEMPLATE / rel, drift / rel)
    g = drift / SRC[0]
    g.write_text(g.read_text().replace('* 1.15;', '* 1.25;'))
    before = {rel: (drift / rel).read_bytes() for rel in SRC}
    try:
        patch.apply(drift)
        raise SystemExit('FAIL: drift did not raise')
    except RuntimeError as e:
        print('ok drift raises:', e)
    assert all((drift / rel).read_bytes() == before[rel] for rel in SRC), 'drift run wrote files'
    assert not (drift / 'graphics/src/apple/tile04.rs').exists()
    for bad in ('frozen', 'lab', 'template'):
        try:
            patch.apply(TEMPLATE.parent / bad)
            raise SystemExit(f'FAIL: {bad} not refused')
        except RuntimeError as e:
            print('ok refused', bad)
    return m


def synth(run, raw_path):
    run.mkdir(parents=True)
    raw = list(csv.DictReader(open(raw_path, newline='')))
    shutil.copyfile(raw_path, run / 'raw.csv')
    (run / 'run.json').write_text(json.dumps(dict(spec='A:1:1:stream:synthetic', aircraft='Arc07')))
    side, span = 48, 24576.
    tiles = {i: ((i % side) * 1024 + 512 - span, (i // side) * 1024 + 512 - span) for i in range(side * side)}
    with open(run / 'tile04_static.csv', 'w') as f:
        f.write('kind,page,id,cx,cy,cz,radius,reach\n')
        for i, (x, z) in tiles.items():
            f.write(f'terrain,-1,{i},{x},0,{z},760,0\n')
        for k in range(40):
            f.write(f'city,0,{k},{-800 + 60 * k},0,{-2400 + 30 * k},90,3000\n')
    ev = open(run / 'tile04_events.csv', 'w')
    ev.write('adv,t_ms,event,id,bytes,dur_us,info\n')
    fr = open(run / 'tile04_frames.csv', 'w')
    fr.write('frame_seq,adv,t_ms,period,direct,px,py,pz,vx,vy,vz,ex,ey,ez,need,fine,fine_drawn,need_cov,miss,'
             'miss_cov,miss_inflight,miss_queued,miss_unplanned,fol_need,fol_miss,city_vis,city_drawn,bldg_on_miss,'
             'wanted,jobs,active,bytes,limit,pending,stopped,active_hash,probe_us,need_ids,miss_ids,bldg_miss_ids\n')
    wanted, jobs, active, done = {}, {}, set(), []
    cost = lambda i: 400_000 + 1000 * (i % 97)
    prev = None
    for k, r in enumerate(raw):
        t = k * 11.0
        p = (float(r['x']), float(r['z']))
        v = (0., 0.) if prev is None else ((p[0] - prev[0]) * 30, (p[1] - prev[1]) * 30)
        prev = p
        fut = (p[0] + v[0] * 1.15, p[1] + v[1] * 1.15)
        # completions from the worker: 3 frames each, one at a time
        if jobs:
            jid = min(jobs, key=jobs.get)
            if k - jobs[jid] >= 9:
                ev.write(f'{k},{t - 2:.3},gen_done,{jid},0,2500.0,\n')
                done.append(jid)
                del jobs[jid]
        for jid in done[:2]:
            kept = jid in wanted
            ev.write(f'{k},{t - 1:.3},complete,{jid},{cost(jid)},2500.0,{"kept" if kept else "stale"}\n')
            if kept:
                ev.write(f'{k},{t - .5:.3},upload,{jid},{cost(jid)},90.0,{cost(jid) - 4096}\n')
        uploaded = [j for j in done[:2] if j in wanted]
        done = done[2:]
        now = {}
        for i, (x, z) in tiles.items():
            d = math.hypot(x - p[0], z - p[1])
            a = math.hypot(x - fut[0], z - fut[1])
            if d < 2600 or a < 2800:
                now[i] = ('n' if d < 2600 else '') + ('a' if a < 2800 else '')
        for i in sorted(now):
            if i not in wanted:
                ev.write(f'{k},{t:.3},want_in,{i},0,0.0,{now[i]}:0:0\n')
        for i in sorted(set(wanted) - set(now)):
            ev.write(f'{k},{t:.3},want_out,{i},0,0.0,\n')
        wanted = now
        for i in sorted(active - set(wanted)):
            ev.write(f'{k},{t:.3},evict,{i},{cost(i)},0.0,\n')
        active &= set(wanted)
        for j in uploaded:
            active.add(j)
            ev.write(f'{k},{t:.3},resident,{j},{cost(j)},0.0,\n')
        full = False
        for i in sorted(wanted, key=lambda i: math.hypot(tiles[i][0] - p[0], tiles[i][1] - p[1])):
            if i in active or i in jobs or i in done:
                continue
            if len(jobs) >= 5:
                if not full:
                    ev.write(f'{k},{t:.3},queue_full,{i},0,0.0,\n')
                full = True
                break
            jobs[i] = k
            ev.write(f'{k},{t:.3},request,{i},0,0.0,\n')
        need = sorted(i for i, (x, z) in tiles.items() if math.hypot(x - p[0], z - p[1]) < 2000)
        miss = [i for i in need if i not in active]
        under = [i for i in miss if abs(tiles[i][0] + 600) < 900 and abs(tiles[i][1] + 2000) < 900]
        j = ';'.join
        fr.write(f"{k},{k},{t + 3:.3},{r['period']},1,{r['x']},{r['y']},{r['z']},{v[0]},0,{v[1]},"
                 f"{r['cx']},{r['cy']},{r['cz']},{len(need)},{len(need) - len(miss)},{len(need) - len(miss)},"
                 f"{0.01 * len(need):.6},{len(miss)},{0.01 * len(miss):.6},"
                 f"{sum(i in jobs for i in miss)},{sum(i in wanted and i not in jobs for i in miss)},"
                 f"{sum(i not in wanted for i in miss)},9,{len(miss) // 2},12,10,{len(under)},{len(wanted)},"
                 f"{len(jobs)},{len(active)},{sum(map(cost, active))},117440512,{int(bool(jobs))},0,"
                 f"{hash(tuple(sorted(active))) & 0xffffffffffffffff:016x},12.5,"
                 f"{j(map(str, need))},{j(map(str, miss))},{j(map(str, under))}\n")
    ev.close()
    fr.close()


if __name__ == '__main__':
    work = Path(sys.argv[1])
    raw = Path(sys.argv[2] if len(sys.argv) > 2 else
               '/Volumes/SkyArcStorage/Diagnostics/Metal217/nora/A-1-1-time-base01/raw.csv')
    work.mkdir(parents=True, exist_ok=False)
    patch_test(work)
    synth(work / 'runs' / 'syn1', raw)
    synth(work / 'runs' / 'syn2', raw)
    subprocess.run([sys.executable, '-B', str(HERE / 'analyze.py'), str(work / 'analysis'),
                    str(work / 'runs' / 'syn1'), str(work / 'runs' / 'syn2')], check=True)
    s = json.loads((work / 'analysis' / 'summary.json').read_text())
    r = s['runs'][0]
    c = r['checks']
    assert c['rows_equal'] and c['seq_ok'] and c['adv_equals_seq'] == 690 and c['pos_max_diff_m'] == 0, c
    assert c['period_match'] and c['fine_drawn_match'] and c['frames_expected'], c
    m = r['groups']['measured']['episodes']
    assert m['episodes'] == m['hits'] + m['late'], m
    t = r['traffic']
    assert t['counts']['resident'] == t['uploads'], t['counts']
    assert s['cross'][0]['identical_miss_frames'] == 690
    print('ok analysis', json.dumps({k: r['groups']['measured']['episodes'][k] for k in ('episodes', 'late', 'censored')}),
          'stale', t['stale_dropped'], 'wasted', t['wasted_evicted_unused'])
