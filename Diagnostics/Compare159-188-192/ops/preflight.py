import os,csv
from pathlib import Path
d=Path(os.environ['D']);base=Path(os.environ['DEL'])
for v in [188,159,192]:
 for m in ['native','balanced']:
    for lab in ['run1','hot','repeat','full','closing']:
        p=d/'raw'/str(v)/m/lab
        if not p.is_dir():continue
        line=[]
        for mode in ['photos','stages','timing']:
            q=p/mode
            if not q.is_dir(): continue
            if (q/'valid.json').exists():line.append(mode+' OK');continue
            if not (q/'launch.log').exists():line.append(mode+' starting');continue
            t=(q/'launch.log').read_text(errors='replace').splitlines()
            steps=[s for s in t if s.startswith('Duo ') and s[4:6].isdigit()]
            line.append(mode+' '+(steps[-1][:7] if steps else '-')+' / '+str(len(steps))+' '+str(sum('pending' in x for x in t))+' pending. '+str(t[-1:] or [''])[0:66])
        print(v,m,lab,*line)
