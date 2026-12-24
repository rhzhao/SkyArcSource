"""CPU-only synthetic tests. --fixture NEW_DIR saves an A/B/C example set."""
import csv
import json
import sys
import unittest
from collections import defaultdict
from pathlib import Path

sys.dont_write_bytecode = True
import window as w


def fixture(kind='A', seq=0):
    """Synthetic 06 shot. Forward motion is 183 m/s on the Z axis."""
    req = 100000 + 10000*seq
    prep = {'A':0, 'B':800, 'C':1900}[kind]
    offset = 5 if kind=='C' else 0
    stamp = lambda ms: f'{(req+ms)/1000:.8f}'
    rows = []
    def add(phase, at, t):
        f = phase == 'F'
        waiting = f and (at < 100 or at == 1200)
        loading = f and at in (0,975,1200)
        lost = f and kind == 'A' and (at < 100 or at == 300)
        present = '0.00000000' if lost else stamp(at+(40 if at==975 else 20))
        ready = int((phase == 'W' and at >= -75) or (f and at >= 825))
        far = phase == 'P'
        row = dict(w.FIXED, id='06', period='0', scene='低密度住宅', city='1', t=f'{t/1000:.5f}',
            x='460' if far else '2930', y='1270' if far else '195',
            z='-5250' if far else f'{-340-183*t/1000:.3f}', speed='205' if far else '183',
            mach='.5',bank='0',yaw='3',pitch='-19',cpu_ms='1.2',hud_ms='0.04',encode_ms='0.55',
            drawable_ms='0.2',thermal='1',allocated_bytes='104857600',streaming=str(int(waiting)),skips='0',
            step=str(seq),variant='A',block='A',slot='0',rep='0',pose='0',segment_s='0',
            present_s=present,gpu_start_s=stamp(at+6),gpu_end_s=stamp(at+16),
            entry=kind,enter_phase=phase,enter_t='' if far else f'{t/1000:.5f}',
            request_s=stamp(0),ready=str(ready),pending=str(int(waiting)),advance_s=stamp(at),
            commit_s=stamp(at+5),entry_seq=str(seq),phase_s='0',zero_s=stamp(-offset),
            uploads=str(int(loading)),upload_bytes='1000' if loading else '0',
            build_us='805' if loading else '0',upload_us='100' if loading else '0',
            evictions='1' if loading else '0',todo='8' if waiting else '0',line=len(rows)+2)
        rows.append(row)
    for at in range(-prep-2500, -prep-25, 25):
        add('P',at,2400)
    add('P',-prep-10,2400)
    for at in range(-prep,0,25):
        add('W' if kind=='B' else 'R',at,0 if kind=='B' else at+offset)
    for at in range(0,5000,25):
        add('F',at,at+offset)
    side = dict(entry_seq=str(seq), id='06',entry=kind, park_s=stamp(-prep-2500),jump_s=stamp(-prep),
        zero_s=stamp(-offset),request_s=stamp(0),first_present_s=stamp(120 if kind=='A' else 20),
        first_wait_s='0.12' if kind=='A' else '0.02',ready_s=stamp(-prep+4) if kind=='B' else '-1',
        settle_s=stamp(104),end_s=stamp(5000),preroll_s='1.895' if kind=='C' else '0',
        prep_timeout='0',frames='200',unpresented='5' if kind=='A' else '0',
        max_gap_s='0.05' if kind=='A' else '0.045')
    return rows,side


def analyze(data):
    rows,side = data
    tables = defaultdict(list)
    record = w.analyze(rows,'sim-'+rows[0]['entry'],'fixture',side,tables)
    return record,tables


class WindowTests(unittest.TestCase):
    def test_strict_thresholds_and_short_window(self):
        stats = w.clock_stats([x*w.MS for x in (1,51,151,252)],0)
        self.assertEqual((stats['gt50'],stats['gt100'],stats['p95_ms'],stats['p99_ms']), (2,1,101,101))
        self.assertIsNone(stats['fps'])
        self.assertIsNone(stats['worst_1s'])

    def test_first_wait_is_not_a_gap(self):
        stats = w.clock_stats([x*w.MS for x in range(1100,2500,25)],0)
        self.assertEqual((stats['first_wait_ms'],stats['worst_1s'],stats['present_worst_1s']), (1100,0,40))
        self.assertEqual(stats['gt50'],0)
        self.assertLess(stats['origin_fps'],stats['fps'])

    def test_unpresented_and_crossings(self):
        (a,_,windows,_),tables = analyze(fixture())
        self.assertEqual(a['reason'],'')
        self.assertEqual((a['first_wait_ms'],a['unpresented'],a['old_after_request']), (120,5,1))
        self.assertEqual((a['late_after_1s'],a['delayed_uploads']), (1,1))
        self.assertEqual((a['settle_ms'],a['ready_latch_ms'],a['pending_after_ready']), (104,830,1))
        self.assertEqual((windows['full']['shown'],windows['full']['upload_bytes']), (195,3000))
        self.assertEqual(windows['steady']['shown']-windows['steady_clean']['shown'],1)
        self.assertEqual(windows['steady']['upload_bytes'],1000)
        self.assertIsNone(windows['200-500ms']['fps'])
        self.assertTrue(any(c['boundaries']=='steady' and c['gap_ms']==45 for c in tables['crossings']))
        self.assertEqual(sum(windows[k]['frames'] for _,k in w.BINS),200)
        self.assertEqual(sum(windows[k]['shown'] for _,k in w.BINS),195)
        self.assertEqual(sum(windows[k]['gaps'] for _,k in w.BINS),191)

    def test_jump_preparation_and_route(self):
        records = [analyze(fixture(kind))[0] for kind in 'ABC']
        self.assertEqual([r[0]['jump_wait_ms'] for r in records], [120,820,1920])
        self.assertEqual(records[2][0]['request_minus_zero_ms'],5)
        tables = defaultdict(list)
        w.compare(records,tables)
        full = [q for q in tables['pairs'] if q['window']=='full']
        self.assertEqual(len(full),2,tables['failures'])
        self.assertTrue(all(q['usable'] and q['gain_first_wait_ms']==100 for q in full))
        self.assertEqual(full[1]['overlap_start_s'],.005)
        self.assertTrue(all(q['pose_ok'] for q in full))
        self.assertEqual(len(tables['summary']),18)
        settled=[q for q in tables['pairs'] if q['window']=='settled']
        self.assertTrue(all(q['aligned_start_s']>1.2 and q['usable'] for q in settled))
        self.assertTrue(all(q['A_pending_frames']==q['X_pending_frames']==0 for q in settled))
        self.assertTrue(all(q['A_upload_bytes']==q['X_upload_bytes']==0 for q in settled))

    def test_upload_during_last_second_invalidates_settled_tail_only(self):
        records = [analyze(fixture(kind))[0] for kind in 'AB']
        records[1][1][-6]['upload_bytes']=120
        tables = defaultdict(list)
        w.compare(records,tables)
        named = {q['window']:q for q in tables['pairs']}
        self.assertEqual(named['common']['usable'],1)
        self.assertEqual(named['settled']['usable'],0)
        self.assertIn('short_route_overlap',named['settled']['reason'])

    def test_skipped_run_cannot_shift_pairs(self):
        a, _ = analyze(fixture())
        b, _ = analyze(fixture('B'))
        a[0]['cycle'], b[0]['cycle'] = 2,3
        tables = defaultdict(list)
        w.compare([a, b], tables)
        self.assertFalse(tables['pairs'])
        b[0]['cycle'] = 2
        w.compare([a, b], tables)
        self.assertEqual(len(tables['pairs']), 9)

    def test_ambiguous_cycles_rejected(self):
        records = [analyze(fixture(k))[0] for k in 'AABC']
        tables = defaultdict(list)
        w.compare(records,tables)
        self.assertFalse(tables['pairs'])
        self.assertEqual(len(tables['failures']),4)

    def test_changed_pose(self):
        a,_ = analyze(fixture())
        rows,side = fixture('C')
        for q in rows:
            if q['enter_phase']=='F':
                q['x']='3300'
        c,_ = analyze((rows,side))
        tables = defaultdict(list)
        w.compare([a,c],tables)
        self.assertEqual(sum(r['usable'] for r in tables['pairs']),0)
        self.assertTrue(tables['failures'])

    def test_only_flight_csv(self):
        rows,_ = fixture('B')
        (a,_,_,_),_ = analyze((rows,None))
        self.assertEqual((a['usable'],a['sidecar'],a['settle_ms']), (1,0,105))

    def test_mixed_heat_and_corrupt_sidecar(self):
        rows,side = fixture('B')
        rows[0]['thermal']='0'
        side.update(frames='201',prep_timeout='1')
        (a,_,_,_),tables = analyze((rows,side))
        self.assertEqual(a['usable'],0)
        self.assertEqual(set(tables['failures'][0]['reason'].split()),{'heat','prep_timeout','entrance_counts'})

    def test_missing_callback(self):
        rows,side = fixture()
        rows[-200]['present_s']='-1'
        (a,_,_,_),_ = analyze((rows,side))
        self.assertEqual((a['usable'],a['no_callback'],a['unpresented']), (0,1,5))

    def test_flight_wait_excludes_already_queued(self):
        for kind in 'BC':
            rows,side = fixture(kind)
            rows[-201]['present_s']='100.01000000'
            (a,_,windows,_),_ = analyze((rows,side))
            self.assertEqual(a['reason'],'')
            self.assertEqual((a['first_wait_ms'],a['next_display_ms']), (20,10))
            self.assertEqual(windows['full']['queued_non_F'],0)
            self.assertEqual(windows['screen_full']['queued_non_F'],1)
            self.assertEqual(windows['steady_clean']['late_from_before'],0)
            self.assertEqual(windows['preload' if kind=='B' else 'preroll']['late_from_before'],0)
            self.assertEqual(windows['steady_clean']['score_offset_ms'],20)
            self.assertEqual(windows['steady_clean']['worst_1s'],40)
            self.assertEqual(windows['screen_route_zero']['first_wait_ms'],15 if kind=='C' else 10)
            rows[-201]['present_s']='-1'
            (a,_,_,_),_ = analyze((rows,side))
            self.assertIn('missing_prep_callback',a['reason'])
            self.assertFalse(a['usable'])

    def test_linked_triplets_use_identity_not_source_name(self):
        import entry_table as table
        # Repeated shot, different sequences and arms, arbitrary batch names.
        entries, pairs = {}, []
        for build in ('191','test'):
            for arm in ('A','D'):
                for seq in ('0','5'):
                    for kind in 'ABC':
                        key = (build,arm,'06','sample-'+kind,seq)
                        entries[key] = dict(usable='1',heat='2',entry=kind)
                        if kind != 'A':
                            pairs.append(dict(build=build,arm=arm,id='06',heat='2',entry=kind,
                                window='common_steady',usable='1',A_seq=seq,X_seq=seq,
                                A_batch='sample-A',X_batch='sample-'+kind))
        pairs=[dict(row,window=w) for row in pairs for w in
               ('common','common_steady','full','screen_full','steady','route_zero','route_steady','steady_clean')]
        self.assertEqual(len(list(table.triplets(entries,pairs))),8)
        pairs[3]['usable']='0'
        self.assertEqual(len(list(table.triplets(entries,pairs))),7)
        pairs[3]['usable']='1'
        self.assertEqual(len(list(table.triplets(entries,pairs[1:]))),7)
        with self.assertRaises(ValueError):
            list(table.triplets(entries,pairs+pairs[-1:]))
        with self.assertRaises(ValueError):
            table.index(pairs+pairs[:1], 'build','arm','id','A_batch','A_seq','entry')

    def test_missing_entire_flight(self):
        rows,side = fixture()
        for q in rows:
            if q['enter_phase']=='F':
                q['present_s']='0'
        side.update(first_wait_s='-1',first_present_s='-1',unpresented='200',max_gap_s='0')
        (a,_,_,_),tables = analyze((rows,side))
        self.assertEqual(a['unpresented'],200)
        self.assertIsNone(a['first_wait_ms'])
        self.assertIn('no_F_presentations',a['reason'])
        self.assertEqual(len(tables['events']),len(rows))

    def test_mismatched_temperature(self):
        a,_ = analyze(fixture())
        rows,side = fixture('C')
        for q in rows:
            q['thermal']='2'
        c,_ = analyze((rows,side))
        tables = defaultdict(list)
        w.compare([a,c],tables)
        self.assertFalse(tables['pairs'])
        self.assertEqual(len(tables['failures']),2)

    def test_delayed_steady_vs_unsettled(self):
        rows,side = fixture()
        for q in rows:
            if q['enter_phase']=='F':
                q.update(ready='0',pending='1',streaming='1',todo='1')
        side['settle_s']='-1'
        (a,_,windows,_),_ = analyze((rows,side))
        self.assertEqual(a['pending_after_1s'],160)
        self.assertEqual(a['late_pending'],1)
        self.assertIsNone(a['settle_ms'])
        self.assertNotIn('settled',windows)
        self.assertTrue(a['usable'])

    def test_nonmonotonic(self):
        with self.assertRaisesRegex(ValueError,'nonmonotonic'):
            w.clock_stats([12,12],0)


def save_fixtures(path):
    path.mkdir(parents=True,exist_ok=False)
    for kind in 'ABC':
        root = path/('sim-'+kind)
        (root/'data').mkdir(parents=True)
        (root/'run.json').write_text(json.dumps(dict(build='synthetic',ids=['06','06'],entry=kind)))
        rows,side = fixture(kind)
        rows2,side2 = fixture(kind,1)
        rows.extend(rows2)
        for row in rows:
            del row['line']
        for name,items in [('flight',rows),('entrance',[side,side2])]:
            with (root/'data'/(name+'.csv')).open('x',newline='') as f:
                writer = csv.DictWriter(f,fieldnames=items[0])
                writer.writeheader()
                writer.writerows(items)


if __name__ == '__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--fixture':
        save_fixtures(Path(sys.argv[2]))
    else:
        unittest.main()
