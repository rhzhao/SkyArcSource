"""List and read the saved colour bytes for recheck. BGRA8 sRGB, top-left origin, offset = 4*(y*width+x).
Changed run plus up to three reference runs with the same logged history, layer-complete ones first."""
import csv,hashlib,numpy as np
from pathlib import Path
from collections import defaultdict
M=Path(__file__).resolve().parents[3]/'maclab';rd=lambda p:list(csv.DictReader(open(p)))
R=rd('reads.csv');P=rd('points.csv');E=rd('events.csv');X={(r['run'],r['serial'],r['layer'],r['rep']):r for r in R};out=[];todo=[]
for e in E:
    s,run,rep=e['serial'],e['run'],e['reps_changed'];xy=sorted({(int(p['x']),int(p['y']))for p in P if p['serial']==s and run in p['runs_other'].replace('|',' ').split()});me=X[run,s,'final',rep]
    cand=[r for r in R if r['serial']==s and r['layer']=='final'and r['rep']==rep and r['run']!=run and r['history']==me['history']and r['sha']!=me['sha']and not any(q['run']==r['run']and q['serial']==s for q in E)]
    cand.sort(key=lambda r:((r['run'],s,'main',rep)not in X,r['run']));saved=(run,s,'main',rep)in X
    todo.append((s,run,rep,'main+planar+final'if saved else'final only, main colour was never saved',' '.join(r['run']for r in cand[:3])))
    for role,n in[('changed',run)]+[('reference',r['run'])for r in cand[:3]]:
        for l in('main','final','planar'):
            r=X.get((n,s,l,rep))
            if r is None:continue
            f=M/r['path'];assert hashlib.sha256(f.read_bytes()).hexdigest()==r['sha'];w=768 if l=='planar'else 1536;a=np.fromfile(f,'u1').reshape(-1,w,4)
            for x,y in(xy if l!='planar'else[(None,None)]):
                if x is None:out.append((s,role,n,rep,l,r['path'],r['sha'],'','','','whole layer equal across all F'));continue
                out.append((s,role,n,rep,l,r['path'],r['sha'],x,y,4*(y*w+x),' '.join(map(str,a[y,x]))))
with open('extract.csv','w')as f:w=csv.writer(f);w.writerow('serial role run rep layer path sha x y byte_offset bgra'.split());w.writerows(out)
with open('extract_events.csv','w')as f:w=csv.writer(f);w.writerow('serial changed_run rep available references'.split());w.writerows(todo)
for t in todo:print(*t,sep=' | ')
print(len(out),'rows, files rehashed')
