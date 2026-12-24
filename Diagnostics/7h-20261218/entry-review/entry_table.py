"""Summarize window.py raw results. Compare only complete triplets, on matching repetitions."""
import csv,sys
from collections import defaultdict
from pathlib import Path
from statistics import median
def read(root,name):
    with (root/(name+'.csv')).open() as f:
        return list(csv.DictReader(f))
def save(root,name,rows):
    with (root/(name+'.csv')).open('x',newline='') as f:
        out=csv.DictWriter(f,fieldnames=list(rows[0]));out.writeheader();out.writerows(rows)
def summarize(root):
    entries = read(root,'entries')
    pairs = read(root,'pairs')
    windows = {(r['id'],r['batch'],r['window']):r for r in read(root,'windows')}
    by_arm=defaultdict(list)
    matched = defaultdict(set)
    for r in pairs:
        if r['usable']=='1' and r['window']=='common_steady':
            assert r['A_seq']==r['X_seq'] and r['A_batch'][6:]==r['X_batch'][6:]
            matched[r['id'],r['heat'],r['A_batch'][6:]].add(r['entry'])
    metrics = 'first_wait_ms prep_ms jump_wait_ms full_fps full_p95_ms full_p99_ms full_worst_1s full_gt50 full_gt100 steady_fps steady_p95_ms steady_p99_ms steady_worst_1s steady_gt50 steady_gt100 pending_after_1s late_after_1s old_after_request delayed_uploads'.split()
    for r in entries:
        i,kind,h,b=r['id'],r['entry'],r['heat'],r['batch']
        if r['usable']!='1' or matched[i,h,b[6:]]!={'B','C'}:continue
        row={k:float(r[k]) for k in metrics}
        for label in ['full','steady']:
            w=windows[i,b,label]
            for k in 'upload_bytes upload_us build_us encode_p95_ms drawable_p95_ms peak_mib worst_start_ms gpu_p95_ms'.split():
                row[label+'_'+k]=float(w[k])
        by_arm[i,h,kind].append(row)
    table=[]
    for (i,h,k),grp in sorted(by_arm.items()):
        m={key:round(median(r[key] for r in grp),4) for key in grp[0]}
        vals=[r['steady_fps'] for r in grp]
        table.append(dict(id=i,heat=h,kind=k,n=len(grp),**m,low=round(min(vals),2),high=round(max(vals),2)))
        print(i,h,k,len(grp),*(round(m[key],1) for key in ('first_wait_ms','prep_ms','full_worst_1s','steady_fps','steady_p95_ms','steady_worst_1s','pending_after_1s','steady_upload_us')))
    assert table
    save(root,'triplets',table)
    return table
if __name__=='__main__':summarize(Path(sys.argv[1]))
