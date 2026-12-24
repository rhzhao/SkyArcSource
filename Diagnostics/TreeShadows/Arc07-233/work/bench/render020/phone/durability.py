"""Independent, time-weighted inspection of uncut A1 timing traces.

Input folders are delivery.py outputs. Keep each repetition separate even when
the thermal labels match. Count only gaps internal to one measured segment.
"""
import argparse
import csv
import hashlib
import json
from collections import defaultdict
from itertools import groupby
from math import ceil, isclose, isfinite
from pathlib import Path


def read(path):
    with path.open(newline='') as stream:
        return list(csv.DictReader(stream))


def expect(ok, detail):
    if not ok:
        raise ValueError(detail)


def quantile(values, q):
    return sorted(values)[ceil(len(values) * q) - 1]


def write(path, rows):
    with path.open('x', newline='') as output:
        w = csv.DictWriter(output, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)


def review(folder):
    meta = json.loads((folder / 'run.json').read_text())
    path = Path(meta['source'])
    expect(hashlib.sha256(path.read_bytes()).hexdigest() == meta['hash'], path)
    expect(meta['mode'] in ('timing', 'city'), meta['mode'])
    reference = [r for r in read(folder/'legs.csv') if r['window'] == 'measured']
    rows = read(path)
    ids = [f'{i:02}' for i in range(1, 57) if meta['mode']=='timing' or (i-1)%14 in (5,6)]
    runs = [(k, list(g)) for k,g in groupby(rows, lambda r:r['id'])]
    expect([k for k,g in runs] == ids == [r['id'] for r in reference], meta['run'])
    expect(len(runs) == len(reference), path)
    output = []
    bundles = defaultdict(list)
    cuts = []
    prev = None
    details = dict(run=meta['run'], build=meta['build'], mode=meta['mode'])
    for (k, batch), ref in zip(runs, reference):
        expect(ref['valid']=='True' and all(r['status']=='4' and r['interrupted']=='0'
               and r['rt']==r['fx']==r['quality']=='1' and r['low_power']=='0' and
               r['w']=='1536' and r['h']=='1081' and r['out_w']=='2853' and r['out_h']=='2007'
               and int(r['period'])==(int(k)-1)//14 and r['city']==ref['city']
               for r in batch), k)
        frames = [r for r in batch if float(r['t'])>=0]
        times = [float(r['present_s']) for r in frames]
        gaps = [(b-a)*1000. for a,b in zip(times,times[1:])]
        expect(len(frames)==int(ref['frames']) and all(isfinite(v) and v>0 for v in gaps)
               and times[0]>0, k)
        # Count the half-open windows with an independent forward scan.
        j = 0
        counts = []
        for i,t in enumerate(times):
            if t+1>times[-1]:
                break
            while j<len(times) and times[j]<=t+1:
                j += 1
            counts.append((j-i-1,i))
        worst, start = min(counts)
        expect(worst == int(ref['worst_1s']) and
               isclose(1000*len(gaps)/sum(gaps),float(ref['fps']),abs_tol=1e-6), k)
        for q in (95,99):
            expect(isclose(quantile(gaps,q/100),float(ref['p'+str(q)]),abs_tol=1e-6),k)
        b = [float(r['present_s']) for r in batch]
        missing = sum(t<=0 for t in b)
        cross = (b[0]-prev)*1000 if prev and b[0]>0 else None
        expect(cross is None or cross>0, (k,'cut'))
        prev = b[-1]
        cuts.append(dict(**details,id=k,prior_to_entry_ms=cross,miss_presentation=missing,
                         warm_frames=len(batch)-len(frames)))
        longest = gaps.index(max(gaps))
        out = dict(**details, id=k, period=ref['period'], scene=ref['scene'], city=ref['city'],
                   frames=len(frames), seconds=sum(gaps)/1000, fps=float(ref['fps']),
                   worst_1s=worst, worst_t=frames[start]['t'], stream_frames=ref['worst_stream'],
                   mach_min=ref['mach_min'],mach_max=ref['mach_max'],
                   heat_min=ref['hmin'],heat_max=ref['hmax'],peak_mib=ref['peak_mib'],
                   p50=quantile(gaps,.5),p95=ref['p95'],p99=ref['p99'],
                   gt33_3=sum(d>33.3 for d in gaps),gt50=sum(d>50 for d in gaps),
                   gt100=sum(d>100 for d in gaps),longest_gap_ms=max(gaps),
                   longest_start=frames[longest]['t'],longest_end=frames[longest+1]['t'],
                   cpu_encode_p95=ref['enc_p95'],drawable_p95=ref['drawable_p95'],
                   gpu_complete_p95=ref['gpu_p95'],source=str(path),sha256=meta['hash'])
        output.append(out)
        for target,selected in [('all',True), ('city',ref['city']=='1'),
                                ('core',(int(k)-1)%14 in (5,6)),('mach',int(k)%14==0),
                                ('rise',(int(k)-1)%14==2)]:
            if selected:
                for period in ['*',ref['period']]:
                    bundles[target,period].append((out,gaps))
    summary = []
    for r in read(folder/'total.csv'):
        if r['window'] != 'measured':
            continue
        samples = bundles.pop((r['subset'],r['period']))
        v = [x for _,g in samples for x in g]
        expect(len(samples)==int(r['n']) and min(o['worst_1s'] for o,_ in samples)==int(r['worst_1s'])
               and isclose(len(v)*1000/sum(v),float(r['fps']),abs_tol=1e-6)
               and sum(x>50 for x in v)==int(r['gt50']) and sum(x>100 for x in v)==int(r['gt100']), r)
        summary.append(dict(**details, **r, p50=quantile(v,.50),intervals=len(v),
                            gt33_3=sum(x>33.3 for x in v),
                            avg45_legs=sum(o['fps']>=45. for o,_ in samples),
                            avg30_legs=sum(o['fps']>=30. for o,_ in samples),
                            worst30_legs=sum(o['worst_1s']>=30 for o,_ in samples)))
    expect(not bundles, list(bundles))
    return output,summary,cuts


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('out',type=Path)
    ap.add_argument('inputs',type=Path,nargs='+')
    args=ap.parse_args()
    data = [review(p) for p in args.inputs]
    expect(len({b[0][0]['run'] for b in data})==len(args.inputs),'duplicate run')
    args.out.mkdir(parents=True,exist_ok=False)
    for i,name in enumerate(['routes','summary','cuts']):
        rows = [x for block in data for x in block[i]]
        write(args.out/(name+'.csv'),rows)
        print(name, len(rows))
