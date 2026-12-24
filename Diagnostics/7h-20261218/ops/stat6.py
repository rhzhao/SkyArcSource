from pathlib import Path
root=Path('bench/render020')
def edits(name,changes):
    p=root/name
    text=p.read_text()
    for a,b in changes:
        assert text.count(a)==1,(name,a)
        text=text.replace(a,b)
    p.write_text(text)
edits('phone/window.py',[
("""        if label.startswith('common'):
            start = max(low, SEC if label == 'common_steady' else 0)""","""        start = None
        if label.startswith('common') or label == 'settled':
            start = max(low, SEC if label == 'common_steady' else 0)
            if label == 'settled':
                # Individual readiness windows remain in windows.csv. For the
                # pair, require a shared, uninterrupted, post-upload suffix.
                # A later pending job cancels a previous readiness indication.
                def tail(frames):
                    last = max((i for i,q in enumerate(frames)
                                if pending(q) or q['uploads'] or q['upload_bytes']
                                or q['upload_us'] or q['evictions'] or not q['ready']), default=-1)
                    return frames[last+1]['route'] if last+1 < len(frames) else high+1
                start = max(start, tail(fa), tail(fb))"""),
("row = dict(key, window=label)", """row = dict(key, window=label, aligned_start_s=start/SEC if start is not None and start<=high else None,
                   aligned_end_s=high/SEC if start is not None and start<=high else None)"""),
("""        if not match['pose_ok']:
            reason.append('pose')""","""        if not match['pose_ok']:
            reason.append('pose')
        if start is not None and high-start < SEC:
            reason.append('short_route_overlap')""")])
edits('phone/window_test.py',[
('        self.assertEqual(len(tables[\'summary\']),18)',"""        self.assertEqual(len(tables['summary']),18)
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
        self.assertIn('short_route_overlap',named['settled']['reason'])""")])
edits('measure.py',[
("family = args.family or path.name.rstrip('0123456789') or path.name","""family = args.family or path.name.rstrip('0123456789') or path.name
        # A separate run loading no other variants does not reproduce PSO
        # memory, ordering or warmup history. Report that noise separately.
        if run['arms']=='A':
            family += '-only-A'""")])
edits('gate.py',[
('def main():','''def link_stages(results):
    # Only pair diagnostics within the same workload, arm, view and heat.
    # A stage regression triggers review even if the total improves. No row
    # lacking counters acquires a fabricated pass.
    stages = defaultdict(list)
    for r in results:
        if r['mode']=='stages' and r['series'].endswith('Phase'):
            stages[r['series'][:-5],r['id'],r['arm'],r['heat']].append(r)
    for r in results:
        if r['mode']=='stages':
            continue
        family=re.sub(r'(Fly|Fixed)$','',r['series'])
        counter=stages.get((family,r['id'],r['arm'],r['heat']),[])
        known=[c for c in counter if c['n'] and c['aa'] and c.get('gain_mirror_f_ms') is not None]
        flags=[]
        if any('mirror_f_ms' in c['result'].split() for c in known):
            flags.append('mirror-regression')
        if not any(c['n']>=3 and c['aa']>=3 and min(c['abba'],c['baab'])>0 and 0<c['aa_baab']<c['aa'] for c in known):
            flags.append('stage-limited')
        r['stage_check']=' '.join(flags) or 'reviewed'
        if r['result']=='check-images' and flags:
            r['result']='inspect '+' '.join(flags)
    return results

def main():'''),
('import csv, math, statistics as st, sys','import csv, math, statistics as st, sys, re'),
('results=list(screen(rows))','results=link_stages(list(screen(rows)))')])
