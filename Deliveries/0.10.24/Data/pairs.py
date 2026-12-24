"""Four independent launches per block, end-to-end presented intervals."""
import csv
import json
import statistics as st
import sys
from pathlib import Path

def table(path):
    with path.open() as f:
        return list(csv.DictReader(f))

def launch(root, label):
    [p] = (root / label).glob('city-*/run.json')
    m = json.loads(p.read_text())
    a = m['arm']
    assert a in (0, 1, 2, 3) and m['weather'] == 0 and m['ids'] == ['20','21']
    assert 'Validated rows' in (root/(label+'.log')).read_text()
    rows = table(p.parent/'data/flight.csv')
    assert all([int(r[k]) for k in ('arm','specialized','period','weather','rt','quality','fx','w','h','out_w','out_h','status','interrupted','low_power')] ==
               [a,1,1,0,1,1,1,1536,1081,2853,2007,4,0,0] for r in rows)
    results = {}
    for s in table(p.parent/'data/results.csv'):
        i = s['id']
        if i not in ('20','21','core'):
            continue
        frames = [r for r in rows if (i == 'core' or r['id']==i) and float(r['t']) >= 0]
        assert len(frames)==int(s['frames']) and not any(int(s[k]) for k in ('missing','bad_gpu'))
        assert min(float(r['present_s']) for r in frames)>0
        ms = 1000/float(s['fps'])
        results[i] = dict(label=label, build=m['build'],id=i,arm=a,frames=len(frames),ms=ms,
            fps=float(s['fps']),p95=float(s['p95']),worst=int(s['worst_1s']),
            stream=float(s['streaming_pct']),redraw=sum(int(r['leaf_redraw']) for r in frames),
            heat=''.join(sorted(set(r['thermal'] for r in rows))),skipped=int(s['skipped']),
            peak_mib=float(s['peak_mib']),run=m['run'])
    return results

def write(p, rows):
    with p.open('w') as f:
        w=csv.DictWriter(f,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)

def run(root, blocks):
    shots=[]
    pairs=[]
    for group in blocks:
        rows=[launch(root,group+str(j).zfill(2)) for j in range(1,5)]
        for i in ('20','21','core'):
            q=[r[i] for r in rows]
            shots.extend(q)
            seq=''.join(str(r['arm']) for r in q)
            assert seq==seq[::-1] and '0' in seq and len(set(r['build'] for r in q))==1
            if seq[0]!='0':
                q=q[1:3]+q[::3]
            else:
                q=q[::3]+q[1:3]
            def avg(k):
                return [st.mean(r[k] for r in arm) for arm in [q[:2],q[2:]]]
            drift=max(abs(a['ms']-b['ms'])/st.mean([a['ms'],b['ms']]) for a,b in [q[:2],q[2:]])
            reason=[]
            if set(r['heat'] for r in q)!={'2'}: reason.append('heat')
            if drift>=.10: reason.append('drift')
            if abs(avg('stream')[0]-avg('stream')[1])>10: reason.append('stream')
            a,b=avg('ms')
            pairs.append(dict(group=group,id=i,sequence=seq,valid=int(not reason),reason='+'.join(reason),
                        drift=round(drift,4),base_ms=a,alt_ms=b,gain=a-b,pct=100*(a-b)/a,
                        p95_gain=avg('p95')[0]-avg('p95')[1],worst_gain=avg('worst')[1]-avg('worst')[0]))
    write(root/'slots.csv',shots)
    write(root/'pairs.csv',pairs)
    for i in ('20','21','core'):
        print(i, ' '.join('{}={:+.2f}{}'.format(r['group'],r['gain'],r['reason']) for r in pairs if r['id']==i))
        valid=[p for p in pairs if p['id']==i and p['valid']]
        aa=[abs(r['gain']) for r in valid if r['sequence']=='0000']
        for arm in ['1','2','3']:
            q=[p for p in valid if arm in p['sequence']]
            if not q: continue
            med=lambda k: round(st.median(p[k] for p in q),3)
            ok=len(aa)>=3 and len(q)>=3 and len({p['sequence'] for p in q})==2 and med('gain')>max(aa) and (med('gain')>=.5 or med('pct')>=3)
            print(i,arm,len(q),'noise',len(aa),round(max(aa,default=0),2),'ms',med('gain'),'pct',med('pct'),'p95gain',med('p95_gain'),'pass',ok)

if __name__=='__main__':
    run(Path(sys.argv[1]),sys.argv[2])
