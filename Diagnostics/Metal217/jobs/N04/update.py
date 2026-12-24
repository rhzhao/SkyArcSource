p='audit.py'
s=open(p).read().replace('statistics as st, ','').replace('pers=[];','').replace('pairs=[];','').replace('dropped=set();','')
s=s.replace("meta={'source':source()}","meta={'source':source()}\nchecks=[];retries=[];ahead_summary=[];shadow=[];summary=[]")
s=s.replace("    for e in read(run/'tile04_events.csv'):", """    skipped_before={};failures=[];generation=defaultdict(list);requests=Counter();units=Counter()
    for e in read(run/'tile04_events.csv'):
        if e['event']=='gen_done':generation[int(e['id'])].append(float(e['t_ms']))""")
s=s.replace("elif typ=='gen_done':gen[k]=t", "elif typ=='gen_done':pass")
s=s.replace("elif typ=='request':job[k]=(i,t);sent.add(k)", """elif typ=='request':
                assert k not in job
                gen[k]=generation[k][requests[k]] if len(generation[k])>requests[k] else math.inf
                requests[k]+=1
                job[k]=(i,t);sent.add(k)""")
s=s.replace("                assert (info=='kept')", """                assert gen[k]<=t
                if gen[k]<when:units['reverse']+=1
                assert (info=='kept')""")
s=s.replace("                skipped.add(k)", """                skipped.add(k)
                fail=dict(run=name,id=k,frame=frame,charged=size,gen_us=dur,uploaded=None,used=None)
                fail['gen_us']=next(d for ev,x,_,_,_,d in events[i] if x==k and ev=='complete')
                failures.append(fail);skipped_before[k]=fail""")
s=s.replace('                us.append(u);',"""                assert (size-int(info))%16==0
                if k in skipped_before:
                    q=skipped_before.pop(k)
                    assert q['charged']==size
                    q['uploaded']=frame
                us.append(u);""")
s=s.replace("gen.get(k,-1)>=job[k][1] and gen[k]<=", "gen[k]<=")
s=s.replace("        assert (u['id']", """        u['reported_queue_ms']=v['queue_ms']
        assert (u['id']""")
s=s.replace("    uploads.extend(us)", """    uploads.extend(us)
    for q in failures:
        if q['uploaded']!=None:
            q['used']=int(next(u['main'] for u in us if u['id']==q['id'] and u['frame']==q['uploaded'])>0)
    retries.extend(failures)
    for label,vals in [('lead+flight',fut),('flight',[a for a in fut if a['frame']>=0]),('flight>zero',[a for a in fut if a['frame']>=0 and a['past_zero']])]:
        future_need=[a for a in vals if a['first_need']!=None]
        ahead_summary.append(dict(run=name,window=label,entries=len(vals),request=sum(a['request'] for a in vals),skip=sum(a['skip'] for a in vals),upload=sum(a['upload'] for a in vals),need_later=len(future_need),need_in_plan=sum(a['first_need']<a['end'] for a in future_need),lag=stats([a['first_need']-a['frame'] for a in future_need])))
    for label,vals in [('evicted',[u for u in us if not u['main'] and u['evict']!=None]),('end',[u for u in us if not u['main'] and u['evict']==None])]:
        tree=[u for u in vals if u['fol_tree']]
        shadow.append(dict(run=name,window=label,count=len(vals),charged=sum(u['charged'] for u in vals),resident=sum(u['resident'] for u in vals),tree=len(tree),tree_resident=sum(u['resident'] for u in tree),tree_ids=[u['id'] for u in tree]))
    queued=[float(v['queue_ms']) for v in ou if v['queue_ms']]
    redeployed=[q for q in failures if q['uploaded']!=None]
    checks.append(dict(run=name,uploads=len(us),negative=sum(x<0 for x in queued),absent=len(us)-len(queued),min_ms=min(queued),done_before_request=units['reverse'],budget_skip=len(failures),retry_upload=len(redeployed),retry_used=sum(q['used'] for q in redeployed),retry_gen_ms=round(sum(q['gen_us'] for q in redeployed)/1e3,3),retry_cost=sum(q['charged'] for q in redeployed),pending_end=len(job)))
    assert len(job)==1
    assert all(r['city_drawn']==fr[i]['city_drawn'] and r['city_vis']==fr[i]['city_vis'] for i,r in enumerate(rr))""")
s=s.replace("    for win,start,end in windows:\n        subrows", """    fs=[r for r in rows if r['frame']>=0]
    flights=[r for r in es if r['start']>=0]
    serving=[r for r in misslog if r['run']==name and r['frame']>=0 and r['request']!='']
    summary.append(dict(run=name,ep=len(flights),initial=dict(Counter(r['initial'] for r in flights)),later_ready=sum(r['ready']!=None for r in flights),earlier_ahead=sum(r['previous_extra'] for r in flights),reported_prediction=sum(r['predicted'] for r in flights),pending_budget_only=sum(r['pending'] and r['miss']==r['budget'] for r in fs),last_block_or_skip=max(r['frame'] for r in rows if r['blocked']+r['skip']),request_age=dict(Counter(r['frame']-r['request'] for r in serving)),main_same_as_ref=sum(r['miss_ids']==fr[i]['miss_ids'] for i,r in enumerate(rr) if i>=60),active_same_as_ref=sum(r['active_hash']==fr[i]['active_hash'] for i,r in enumerate(rr) if i>=60)))
    for win,start,end in windows:
        subrows""")
s=s.replace("('inputs',registry)","('checks',checks),('retries',retries),('ahead_summary',ahead_summary),('shadow',shadow),('summary',summary),('inputs',registry)")
s=s.replace("meta['shared']=", """assert all(sha(D/'proof/AA'/lib)==expected for lib,expected in refmeta['libs'].items())
meta['shared']=""")
open(p,'w').write(s)
