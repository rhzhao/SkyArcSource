from pathlib import Path
import os,csv,collections
def validate(src):
    p=Path(src)
    def read(name):
        with (p/(name+'.csv')).open() as f:return list(csv.DictReader(f))
    rows=read('flight')
    measured=[r for r in rows if float(r['t'])>=0]
    print(p)
    print('rows',len(rows),'measured',len(measured),'bad',sum(int(r['status'])!=4 for r in rows),'pending',sum(int(r['streaming']) for r in rows))
    print('present nonpositive',[(r['id'],r['t']) for r in measured if float(r['present_s'])<=0][:5])
    print('settings',set(tuple(r[k] for k in ('quality','fx','rt','w','h','out_w','out_h','low_power','interrupted','thermal')) for r in rows))
    if (p/'stages.csv').is_file(): print(collections.Counter(r['stage'] for r in read('stages')))
if __name__=='__main__':
    import sys
    for p in sys.argv[1:]:validate(p)
