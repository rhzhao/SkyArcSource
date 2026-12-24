"""Read the finished Sprint217 fixed-camera stage capture. No GPU interaction."""
import csv, json, statistics as st
from pathlib import Path
from collections import defaultdict

d = Path(__file__).resolve().parents[2] / 'run' / 'Checked-stages-2-base'
assert (d / 'ok').is_file()
spec = json.loads((d / 'inputs.json').read_text())
assert (spec['base'], spec['left_sea'], spec['right_sea']) == ('AA', 0, 1)
def load(filename):
    with (d / filename).open(newline='') as f:
        return list(csv.DictReader(f))
raw = load('raw.csv')
records = {(r['id'],r['serial']): r for r in raw}
assert len(records) == len(raw)
stages = defaultdict(dict)
for r in load('stages.csv'):
    k = (r['id'],r['repeat'])
    assert k in records and r['stage'] not in stages[k]
    stages[k][r['stage']] = float(r['f_start_ms']), float(r['f_ms'])
groups = defaultdict(list)
for key,r in records.items():
    assert (r['lib'],r['quality'],r['weather'],r['vis'],r['rep'],r['sea']) == ('hardware','2','0','0','0',str(int(r['arm'] == 'B')))
    assert r['arm'] == 'ABBA'[int(r['slot'])]
    assert 'Survey and flight' in stages[key] and 'Cloud volume' in stages[key]
    groups[r['id'],r['arm']].append(key)
cloud = 'Cloud volume'
mist = 'Condensation'
jet = 'Articulated aircraft sunlight'
def overlap(c, m):
    a, w = c
    b, h = m
    return max(0., min(a+w, b+h) - max(a,b))
def median(values):
    a = list(values)
    return f'{st.median(a):.5f}' if a else ''
with open(Path(__file__).with_name('stages_summary.csv'), 'w', newline='') as out:
    w = csv.writer(out)
    w.writerow('id,arm,ms,n,heat,main_f_p50,mirror_n,mirror_f_p50,jet_light_f_p50,cloud_f_p50,cond_n,cond_f_p50,both_overlap_n,overlap_p50,jet_cloud_overlap_n,jet_cloud_overlap_p50,gpu_p50'.split(','))
    for (i,arm), ks in groups.items():
        assert len(ks)==8
        ms = {records[k]['ms'] for k in ks}
        assert len(ms)==1
        def values(name):
            return [stages[k][name][1] for k in ks if name in stages[k]]
        both = [overlap(stages[k][cloud],stages[k][mist]) for k in ks if mist in stages[k]]
        jet_cloud = [overlap(stages[k][cloud],stages[k][jet]) for k in ks if jet in stages[k]]
        mirror = values('Planar reflection')
        w.writerow([i,arm,next(iter(ms)),len(ks),'/'.join(sorted({records[k]['heat'] for k in ks})),median(values('Survey and flight')),len(mirror),median(mirror),median(values('Articulated aircraft sunlight')),median(values(cloud)),len(both),median(values(mist)),sum(t>0 for t in both),median(both),sum(t>0 for t in jet_cloud),median(jet_cloud),median(float(records[k]['gpu_ms']) for k in ks)])
print(len(records), 'frames', len(groups), 'arms', sum(map(len, stages.values())), 'stages')
