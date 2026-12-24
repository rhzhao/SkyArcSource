from pathlib import Path
D=Path(__file__).resolve().parents[1]
p=D/'adjudicate2.py'
s=(D/'review/adjudication-v1.py').read_text()
s=s.replace("['prior_uploads','prior_bytes','entry_overlap']","['prior_uploads','prior_bytes']")
s=s.replace("    if left['pending'] or right['pending']:", """    if y['meta']['mode']=='no-planar' and (right['planar_skipped']!=right['frames'] or right['planar'] or left['planar']!=left['frames'] or left['planar_skipped']):why.append('planar-mixed')
    warn=[]
    if left['entry_overlap']!=right['entry_overlap']:warn.append('gpu-entry-overlap')
    if left['pending'] or right['pending']:""").replace("why.append('pending-","warn.append('pending-").replace("c.update(role=reason","c.update(warning=' / '.join(warn),role=reason")
s=s.replace("    f=rows(P/'runs'/t", """    m=t['meta']
    c=ABLATE.index(m['mode'])
    k={2:'FK',4:'FTW',5:'FRQ',7:'FK'}.get(c)
    require(c==m['selector'] and m['selected_sha']==(certified(231)['diag'][k] if k else ''),'linked shader hash')
    f=rows(P/'runs'/t""")
s=s[:s.index("    d=next(")]+"""    out={};series={};both={};sizes={};status={};detail={}
    for y in modes:
        series[y]=s=[next((r['paired_delta'] for r in q if r['left']==n and r['right']==y and r['rank_eligible']),None) for n in names]
        v=[(n,x)for n,x in zip(names,s) if x is not None]
        if not v: status[y]='unmatched';continue
        if len(v)==1:
            x=v[0][1]
            status[y]='unconfirmed-repeat-needed' if 1<=x<=2.5 else 'low-confidence' if x>2.5 else 'single-under-threshold'
            continue
        # Bookend the intervention, never select the two most favourable references.
        u,l=v[0];w,h=v[-1]
        d=next((r for r in results if r['role']=='drift' and r['left']==u and r['right']==w and r['match']),None)
        if not d or not u<y<w:status[y]='no-controlled-bracket';continue
        res=[x for _,x in v]
        delta=d['paired_delta'];sizes[y]=abs(delta)
        detail[y]=dict(first=u,last=w,drift=delta)
        if min(res)<1<=max(res):status[y]='threshold-cross'
        elif max(res)<1:status[y]='below-threshold'
        elif abs(delta)>=min(res):status[y]='drift-sized'
        else:both[y]=dict(v);status[y]='direction-only'
    for y,p in both.items():
        for z,r in both.items():
            if y==z:continue
            if set(p)!=set(r):status[y]='different-references';continue
            ds=[p[n]-r[n] for n in p]
            if min(ds)<=0<=max(ds):status[y]='order-unstable'
            elif min(map(abs,ds))<=max(sizes[y],sizes[z]):status[y]='smaller-than-drift'
    return dict(refs=names,eligible_only=series,controlled=detail,eligible_status=status,
        ranked=[z for z in sorted(both,key=lambda k:min(both[k].values()),reverse=True) if status[z]=='direction-only'],can_claim_gain=False)
""" +s[s.index('def ledger('):]
s=s.replace('<.002,\'time\'','<.100,\'time\'')
s=s.replace("if edit=='state':r['tracking'][k]['state']='?'","if edit=='state':r['tracking'][k]['state']='?';assert comp(x,r,k)['match'] and 'pending-bin' in comp(x,r,k)['warning'];continue")
s=s.replace("    out=P/'analysis'/slug(sys.argv[1]);a.save(out,ts,ex)","""    out=P/'analysis'/slug(sys.argv[1]);save_safe(out,ts,ex)""")
old=(D/'analysis231.py').read_text()
old=old[old.index('def save('):old.index('    for d in pairs:')].replace('def save(','def save_safe(').replace('pairs=[compare(','pairs=[a.compare(').replace(' for k in WINDOWS]', ' for k in a.WINDOWS]')
old+="    put(out/'proof.json',dict(date=now(),analyzer=sha(Path(__file__)),consumption=tree(out)))\n"
s=s.replace('def main():',old+'def main():')
with p.open('x')as f:f.write(s)
