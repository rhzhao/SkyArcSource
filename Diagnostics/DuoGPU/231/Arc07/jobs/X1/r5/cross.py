"""Pair the same repetition numbers across the two W processes. Descriptive only."""
from events import *
def compare(cap,g,cap2,g2,s,r,t):
    a=cap.files[g,s,r,t];b=cap2.files[g2,s,r,t]
    if a==b:return []
    left=cap.raw(g,s,r,t)
    right=cap2.raw(g2,s,r,t)
    return list(map(int,np.flatnonzero((left!=right).any(1) if t in AUX else left!=right)))
def execute():
    cap,cap2=Capture('formal'),Capture('repeat')
    g,g2='obs2-W','obs4-W'
    assert cap.cmd==cap2.cmd
    positions=defaultdict(set)
    allrows=[];log=[]
    totals=Counter()
    for s in FULL:
        lookup={}
        for r in range(4):
            assert all(cap.files[g,s,r,k]==cap2.files[g2,s,r,k] for k in SAVED+ZDATA+('planar',))
            for t in AUX+('main',):
                pair=t,cap.files[g,s,r,t],cap2.files[g2,s,r,t]
                if pair not in lookup:lookup[pair]=compare(cap,g,cap2,g2,s,r,t)
                for i in lookup[pair]:positions[s,i].add(r)
        ids=sorted(i for ss,i in positions if ss==s)
        if not ids:continue
        q=raw_at(cap,g,s,ids);u=raw_at(cap2,g2,s,ids)
        for slot,i in enumerate(ids):
            for r in sorted(positions[s,i]):
                a=make_record(g,s,r,i,q,slot);b=make_record(g2,s,r,i,u,slot)
                diff=[k for k in FIELDS if a[k]!=b[k]]
                assert a['key']==b['key'] and a['mainZ']==b['mainZ']
                change=int(a['bgra']!=b['bgra'])
                if diff==['first']:
                    assert a['first_depth']==a['ordered_depth']==b['ordered_depth']==b['first_depth']
                    assert (int(a['ordered'],16)&SID)<=min(int(a['first'],16),int(b['first'],16))
                    assert not change
                    outcome='first_only_same_ordered'
                elif any(t in diff for t in FIELDS[1:8]):
                    outcome='ray_changed'
                elif not diff:
                    assert change
                    outcome='main_only'
                else:outcome='other'
                totals[outcome]+=1
                if change and diff:totals['also_color']+=1
                log.append(dict(serial=s,x=a['x'],y=a['y'],rep=r,change_class=outcome,
                    main_changed=change,key=a['key'],first_W=a['first'],first_Wrepeat=b['first'],
                    ordered_W=a['ordered'],ordered_Wrepeat=b['ordered'],terrain_W=a['terrain'],terrain_Wrepeat=b['terrain'],
                    varied=' '.join(diff)))
                allrows.extend([a,b])
    by_class={k:len({(r['serial'],r['x'],r['y']) for r in log if r['change_class']==k}) for k in sorted(set(r['change_class'] for r in log))}
    print(dict(totals),by_class)
    if '--trial' in sys.argv:return
    publish('W_cross.csv',log)
    publish('W_cross_words.csv',allrows)
    finish('W_cross.json',dict(repetition_pairs=dict(totals),distinct_by_class=by_class,distinct_total=len(positions)))
if __name__=='__main__':execute()
