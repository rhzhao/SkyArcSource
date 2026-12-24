"""Summarize complete, heat-matched triplets using window.py's explicit pair links."""
import csv
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median


def read(root, name):
    with (root/(name+'.csv')).open() as f:
        return list(csv.DictReader(f))


def save(root, name, rows):
    with (root/(name+'.csv')).open('x', newline='') as f:
        out = csv.DictWriter(f, fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)


def index(rows, *columns):
    data = {}
    for row in rows:
        k = tuple(row[c] for c in columns)
        if k in data:
            raise ValueError(f'duplicate {k}')
        data[k] = row
    return data


def triplets(entries, pairs):
    """Every identity includes the source batch and sequence, even for repeated shots."""
    chosen = defaultdict(dict)
    windows = defaultdict(dict)
    for row in pairs:
        if row['window'] not in ('common','common_steady','full','steady','screen_full','route_zero','route_steady','steady_clean'):
            continue
        def key(prefix):
            return (row['build'], row['arm'], row['id'], row[prefix+'_batch'], row[prefix+'_seq'])
        a, x = key('A'), key('X')
        kind = row['entry']
        if row['window'] in windows[a,x,kind]:
            raise ValueError('duplicate pair window')
        windows[a,x,kind][row['window']]=row['usable']
        if row['window']!='common_steady' or row['usable']!='1':
            continue
        if kind not in ('B','C') or kind in chosen[a]:
            raise ValueError('ambiguous pair')
        for id_, want in [(a, 'A'), (x, kind)]:
            r = entries[id_]
            if r['usable'] != '1' or r['heat'] != row['heat'] or r['entry'] != want:
                raise ValueError('pair and entry identities disagree')
        chosen[a][kind] = x
    used = set()
    for a, mates in chosen.items():
        if set(mates) != {'B', 'C'}:
            continue
        fields = {'common','full','steady','common_steady','screen_full','route_zero','route_steady','steady_clean'}
        if not all(all(windows[a,x,k].get(name)=='1' for name in fields) for k,x in mates.items()):
            continue
        keys = (a, mates['B'], mates['C'])
        if used.intersection(keys):
            raise ValueError('reused source entry')
        used.update(keys)
        yield keys


def summarize(root):
    identity = ('build','arm','id','batch','seq')
    entries = index(read(root,'entries'), *identity)
    windows = index(read(root,'windows'), *identity, 'window')
    by_arm = defaultdict(list)
    metrics = ('prep_build_us prep_upload_bytes prep_upload_us prep_interior_gap_ms prep_max_gap_ms prep_frames prep_shown '
               'prep_skips prep_shown_later first_wait_ms next_display_ms prep_ms jump_wait_ms prep_peak_submit_ms '
               'prep_peak_cpu_ms prep_first_target_ms park_target_gap_ms prep_unpresented '
               'prep_missed_callbacks request_minus_zero_ms pending_after_1s late_after_1s '
               'old_after_request delayed_uploads park_todo').split()
    sources = []
    gains = defaultdict(list)
    pairs=read(root,'pairs')
    # The shared track interval differs for A/B and A/C. Keep those two
    # A baselines distinct rather than copying one into the other triplet.
    paired_windows=index(pairs,'build','arm','id','A_batch','A_seq','X_batch','X_seq','window')
    shared = []
    for cohort in triplets(entries, pairs):
        runs = {}
        for key in cohort:
            r = entries[key]
            row = {k:float(r[k]) if r[k] else None for k in metrics}
            for label in ('full','steady','screen_full','route_zero','route_steady','steady_clean'):
                win = windows[key+(label,)]
                for k in ('fps origin_fps p95_ms p99_ms worst_1s gt50 gt100 upload_bytes upload_us build_us '
                          'encode_p95_ms drawable_p95_ms peak_mib worst_start_ms gpu_p95_ms').split():
                    row[label+'_'+k] = float(win[k]) if win[k] else None
            runs[r['entry']]=row
            by_arm[r['build'],r['arm'],r['id'],r['heat'],r['entry']].append(row)
            sources.append(dict(zip(identity,key), heat=r['heat'],kind=r['entry'],
                                A_batch=cohort[0][3], A_seq=cohort[0][4], **row))
        for kind,mate in zip(('B','C'),cohort[1:]):
            for label in ('common','common_steady','settled'):
                row=paired_windows[cohort[0]+mate[3:]+(label,)]
                shared.append(row)
            # Calculate deltas inside each matched triple before aggregation.
            # Absolute medians in triplets.csv are for context only.
            diffs={}
            for field,x in runs[kind].items():
                a=runs['A'][field]
                diffs[field] = x-a if a is not None and x is not None else None
            gains[r['build'],r['arm'],r['id'],r['heat'],kind].append(diffs)
    table = []
    for (build,arm,i,h,k),grp in sorted(by_arm.items()):
        m = {key:round(median(r[key] for r in grp),4) if all(r[key] is not None for r in grp) else None
             for key in grp[0]}
        vals = [r['steady_fps'] for r in grp if r['steady_fps'] is not None]
        table.append(dict(id=i,build=build,arm=arm,heat=h,kind=k,n=len(grp),**m,
                          low=round(min(vals),2) if vals else None,high=round(max(vals),2) if vals else None))
        print(i,h,k,len(grp),*(m[key] for key in ('first_wait_ms','next_display_ms','prep_ms',
              'prep_peak_submit_ms','full_worst_1s','steady_fps','steady_p95_ms','steady_worst_1s',
              'pending_after_1s','steady_upload_us')))
    if not table:
        raise ValueError('no complete triplets')
    paired=[]
    for (build,arm,i,h,k),grp in sorted(gains.items()):
        delta={'delta_'+key:round(median(x[key] for x in grp),4) if all(x[key] is not None for x in grp) else None
               for key in grp[0]}
        paired.append(dict(id=i,build=build,arm=arm,heat=h,comparison=k+' minus A',n=len(grp),**delta))
    save(root,'triplet-windows',shared)
    save(root,'triplet-deltas',paired)
    save(root,'triplet-sources',sources)
    save(root,'triplets',table)
    return table


if __name__ == '__main__':
    summarize(Path(sys.argv[1]))
