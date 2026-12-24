"""Match shader samples by half-open intervals and compare the independently recovered serial and view."""
from align import *
def ms_ns(v):
    q=Decimal(v)*10**6
    need(q==int(q),'non-integral ns')
    return int(q)
def load_join(frames,out):
    loc=M/'join2'
    lines={k:rows(loc/(k+'.csv')) for k in ('parts','commands','encoders')}
    pp=lines['parts']
    # Deliberately ignore serial, frame, eligible and origin when fitting boundaries.
    by_cmd=defaultdict(list)
    for row in pp:by_cmd[row['cmd']].append((int(row['lo']),int(row['hi'])))
    bounds=sorted((min(a for a,b in v),max(b for a,b in v),k) for k,v in by_cmd.items())
    scores=[]
    for lag in range(len(frames)-len(bounds)+1):
        offsets=[frames[i+lag][ab]-z for i,(a,b,cmd) in enumerate(bounds,1) for ab,z in (('a',a),('b',b))]
        center=median(offsets)
        errs=[abs(x-center) for x in offsets]
        scores.append(dict(lag=lag,offset_ns=center,mad_ns=median(errs),p95_abs_ns=qtile(errs,.95),p99_abs_ns=qtile(errs,.99),max_abs_ns=max(errs)))
    scores.sort(key=lambda r:r['mad_ns'])
    need(scores[0]['mad_ns']<scores[1]['mad_ns'],'ambiguous clock')
    write(out/'command_lags.csv',scores)
    lag,origin=scores[0]['lag'],int(scores[0]['offset_ns'])
    serial_of={cmd:i+lag for i,(a,b,cmd) in enumerate(bounds,1)}
    cmd={v['cmd']:v for v in lines['commands']}
    enc={v['enc']:v for v in lines['encoders']}
    need(len(cmd)==len(lines['commands'])==len(serial_of) and len(enc)==len(lines['encoders']),'duplicate IDs')
    excluded={}
    err=[]
    for a,b,k in bounds:
        t=cmd[k]
        i=serial_of[k]
        f=frames[i]
        need(i==int(t['serial']) and int(t['frame'])==i-lag and int(t['origin_ns'])==origin and Decimal(t['t'])==Decimal(f['t']),'command alignment')
        ea,eb=f['a']-origin-a,f['b']-origin-b
        need((ea,eb)==(int(t['start_diff_ns']),int(t['end_diff_ns'])) and ms_ns(t['gpu_ms'])==f['b']-f['a'] and ms_ns(t['union_ms'])==union(by_cmd[k]),'command extent')
        if t['eligible']=='True':err.extend((ea,eb))
        else:excluded[i]=t['excluded']
    counts=Counter(e['cmd'] for e in enc.values())
    for k,v in cmd.items():need(counts[k]==int(v['encoders']),'encoder counts')
    for v in [*enc.values(),*pp]:
        c=cmd[v['cmd']]
        need(v['serial']==c['serial'] and v['frame']==c['frame'] and v['eligible']==c['eligible'] and Decimal(v['t'])==Decimal(c['t']),'cross table mismatch')
    parts=[]
    by_enc=defaultdict(list)
    for v in pp:
        e=enc[v['enc']]
        need(v['cmd']==e['cmd'] and v['stage']==e['stage'],'encoder labels')
        p=Part(int(v['lo']),int(v['hi']),serial_of[v['cmd']],v['cmd'],v['enc'],v['stage'],v['channel'],v['eligible']=='True')
        need(p.ch in (V,F) and p.a<p.b,'part range')
        parts.append(p)
        by_enc[p.enc].append(p)
    parts.sort()
    need(len(set(parts))==len(parts),'duplicate parts')
    for k,e in enc.items():
        spans=by_enc[k]
        for ch in (F,V):
            subset=[(p.a,p.b) for p in spans if p.ch==ch]
            need(len(subset)==int(e[ch.lower()+'_n']) and union(subset)==ms_ns(e[ch.lower()+'_ms']),'channel length')
        need(union([(p.a,p.b) for p in spans])==ms_ns(e['union_ms']),'union mismatch')
    return parts,enc,origin,dict(commands=len(bounds),first_serial=lag+1,last_serial=lag+len(bounds),parts=len(parts),
                         encoders=len(enc),sync_top_two=scores[:2],eligible_ns_error_range=[min(err),max(err)],excluded=excluded)
def registry_table(reg,samples,out):
    sample_by_key=defaultdict(list)
    for r in samples:sample_by_key[(r.ch,r.name)].append(r)
    results=[]
    for (c,n),rs in sorted(reg.items()):
        ix=sample_by_key[c,n]
        results.append(dict(channel=c,shader=n,registry_n=len(rs),pc_ranges=len(set((r['pc-start'],r['pc-end']) for r in rs)),
                            first_registry=min(int(r['timestamp']) for r in rs),last_registry=max(int(r['timestamp']) for r in rs),
                            sample_n=len(ix),first_ns=min((r.a for r in ix),default=''),last_ns=max((r.b for r in ix),default=''),
                            sum_sample_ns=sum(r.d for r in ix),median_sample_ns=median(r.d for r in ix) if ix else ''))
    results.sort(key=lambda r:-r['sum_sample_ns'])
    write(out/'registry.csv',results)
    keys=[r for r in results if r['sample_n']]
    return dict(registry_rows=sum(len(v) for v in reg.values()),registry_keys=len(reg),sampled_keys=len(keys),
                sampled_keys_multi_pc=sum(r['pc_ranges']>1 for r in keys),rows_multi_pc=sum(r['sample_n'] for r in keys if r['pc_ranges']>1),
                registered_only_keys=len(reg)-len(keys),interval_start=min(r.a for r in samples),interval_end=max(r.b for r in samples))
def attribution(frames,samples,assigned,view,parts,enc,origin,out):
    report={}
    mapped=defaultdict(list)
    records=[]
    split=[]
    for ch in (F,V):
        ps=[p for p in parts if p.ch==ch]
        starts=[p.a for p in ps]
        # The maximum preceding end lets us enumerate *all* positive intersections without an arbitrary window.
        last=0
        ends=[]
        for p in ps:
            last=max(last,p.b)
            ends.append(last)
        counts=Counter()
        sizes=Counter()
        for r in samples:
            if r.ch!=ch:continue
            candidates=[p for p in ps[bisect.bisect_right(ends,r.a):bisect.bisect_left(starts,r.b)] if p.b>r.a]
            contains=[p for p in candidates if p.contains(r)]
            denom=[p for p in candidates if r.lo<=p.d<=r.hi]
            need(len(contains)==len(denom)==1 and contains[0]==denom[0],'refuse ambiguous attribution')
            p=contains[0]
            need(r.d*10**11//p.d==ns(r.percent),'decimal recovery')
            f=frames[p.serial]
            need(f['submit']<=origin+r.a and f['a']<=origin+r.a<origin+r.b<=f['b'],'sample outside command')
            if ch==F:need(assigned[r.line]==p.serial,'independent frame mismatch')
            if r.line in view:need(view[r.line]==p.stage,'view mismatch')
            if p.stage in (MAIN,MIRROR) and ch==F:need(view.get(r.line)==p.stage,'missing view classification')
            e=enc[p.enc]
            siblings=ms_ns(e[ch.lower()+'_ms'])
            all_enc=ms_ns(e['union_ms'])
            command_span=f['b']-f['a']
            sizes[len(candidates)]+=1
            counts['rows']+=1
            counts['eligible']+=int(p.eligible)
            counts['single_D']+=int(r.lo==r.hi)
            counts['same_channel_sum_fits']+=int(r.lo<=siblings<=r.hi)
            counts['whole_encoder_union_fits']+=int(r.lo<=all_enc<=r.hi)
            counts['command_span_fits']+=int(r.lo<=command_span<=r.hi)
            counts['nearest_round_vs_trunc_differ']+=int((2*r.d*10**11+p.d)//(2*p.d)!=ns(r.percent))
            counts['within_exact_gpu_interval']+=int(f['a']<=origin+r.a and origin+r.b<=f['b'])
            mapped[p].append(r)
            item=dict(csv_line=r.line,serial=p.serial,e2_frame=e['frame'],t=f['t'],eligible=p.eligible,cmd=p.cmd,enc=p.enc,stage=p.stage,channel=p.ch,
                      shader=r.name,start_ns=r.a,end_ns=r.b,duration_ns=r.d,pct_of_kick=r.percent,
                      part_lo_ns=p.a,part_hi_ns=p.b,part_ns=p.d,D_min_ns=r.lo,D_max_ns=r.hi,overlap_candidates=len(candidates),
                      encoder_channel_ns=siblings,encoder_union_ns=all_enc,serial_from_shader_anchors=assigned.get(r.line,''),
                      stage_from_shader_anchors=view.get(r.line,''))
            records.append(item)
            if int(e[ch.lower()+'_n'])>1:split.append(item)
        report[ch]=dict(**counts,intersections=dict(sizes))
    need(len(records)==len(samples),'lost samples')
    write(out/'samples.csv',sorted(records,key=lambda r:r['csv_line']))
    write(out/'split.csv',sorted(split,key=lambda r:r['csv_line']))
    return mapped,report
