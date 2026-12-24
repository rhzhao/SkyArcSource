"""Windowed timeline statistics. Every duration refers to a displayed interval or a named GPU part."""
from join import *
def pct(n,d):
    return round(n*100/d,9) if d else ''
def ratio_stats(values):
    if not values:return ('','','')
    return tuple(round(x,9) for x in (min(values),median(values),max(values)))
def cover(p,rs):
    need(len(rs)==len(set(r.name for r in rs)),'multiple same-label events within a part')
    need(all(p.contains(r) for r in rs),'out of bounds')
    spans=sorted((r.a,r.b) for r in rs)
    u=union(spans)
    d=sum(r.d for r in rs)
    last=p.a
    max_gap=0
    for a,b in spans:
        max_gap=max(max_gap,a-last)
        last=max(last,b)
    max_gap=max(max_gap,p.b-last)
    need(0<=u<=min(p.d,d),'sample coverage')
    return dict(serial=p.serial,eligible=p.eligible,cmd=p.cmd,enc=p.enc,stage=p.stage,channel=p.ch,lo=p.a,hi=p.b,
                part_ns=p.d,rows=len(rs),sample_sum_ns=d,union_ns=u,overlap_excess_ns=d-u,
                uncovered_ns=p.d-u,longest_gap_ns=max_gap,sample_sum_pct=pct(d,p.d),union_pct=pct(u,p.d))
def list_windows(frames,parts,mapped):
    seen=sorted(set(p.serial for p in mapped))
    need(seen==list(range(seen[0],seen[-1]+1)),'gap in captured serials')
    valid=set(p.serial for p in parts if p.eligible)
    def window(lo,hi):
        return [s for s,f in frames.items() if Decimal(lo)<=Decimal(f['t'])<Decimal(hi)]
    result={'raw':seen,'interior':[s for s in seen[2:-1] if s in valid]}
    for key,lo,hi in [('old','7.37','9.60'),('old_pre','7.37','8.60'),('dome','8.60','9.60'),
                      ('east','16.30','17.30'),('east_first','16.30','16.80'),('east_last','16.80','17.30')]:
        vals=window(lo,hi)
        need(vals and set(vals)<=set(result['interior']),'missing planned windows')
        result[key]=vals
    need(result['old']==result['old_pre']+result['dome'] and result['east']==result['east_first']+result['east_last'],'partition')
    for key,t in (('near_8_8','8.80'),('near_16_8','16.80')):
        s=min(frames.keys(),key=lambda s:abs(Decimal(frames[s]['t'])-Decimal(t)))
        need(s in result['interior'],'missing nearby pose')
        result[key]=[s]
    return result
def func_stats(window,stage,ch,name,items,np,nframes):
    durations=[r.d for p,r,_ in items]
    per_frame=Counter()
    for p,r,_ in items:per_frame[p.serial]+=r.d
    ps=[float(r.percent) for p,r,_ in items]
    descending=sorted(per_frame.items(),key=lambda kv:(-kv[1],kv[0]))
    long=[(p,r,others) for p,r,others in items if r.d>=1_000_000]
    d=sum(durations)
    overlap=lambda r,others:any(z.a<r.b and z.b>r.a for z in others if z!=r)
    nested=lambda r,others:any(r.a<=z.a and z.b<=r.b for z in others if z!=r)
    def share(k):return pct(sum(ns for s,ns in descending[:k]),d)
    def serials(ts):return '|'.join(map(str,ts))
    return dict(window=window,stage=stage,channel=ch,shader=name,window_serials=nframes,stage_parts=np,
            hit_serials=len(per_frame),samples=len(items),sum_sample_ns=d,median_sample_ns=median(durations),p95_sample_ns=qtile(durations,.95),
            max_sample_ns=max(durations),median_kick_pct=round(median(ps),9),p95_kick_pct=qtile(ps,.95),
            top1_serial=descending[0][0],top5_serials=serials(s for s,v in descending[:5]),top1_pct=share(1),top5_pct=share(5),
            ge1ms_n=len(long),ge1ms_pct=pct(sum(r.d for p,r,t in long),d),ge1ms_serials=serials(p.serial for p,r,t in long),
            overlap_n=sum(overlap(r,t) for p,r,t in items),has_nested_n=sum(nested(r,t) for p,r,t in items),
            ge1ms_overlap_n=sum(overlap(r,t) for p,r,t in long),ge1ms_has_nested_n=sum(nested(r,t) for p,r,t in long))
def stage_stats(window,stage,ch,ps,coverage,nframes):
    c=[coverage[p] for p in ps]
    present=[r for r in c if r['rows']]
    def sums(k):return sum(r[k] for r in c)
    whole=sums('part_ns')
    lo,md,hi=ratio_stats([r['sample_sum_pct'] for r in present])
    mn,med,mx=ratio_stats([r['union_pct'] for r in present])
    return dict(window=window,stage=stage,channel=ch,window_serials=nframes,part_serials=len(set(p.serial for p in ps)),
                parts=len(ps),hit_parts=len(present),samples=sums('rows'),part_ns=whole,sample_sum_ns=sums('sample_sum_ns'),
                sum_of_union_ns=sums('union_ns'),overlap_excess_ns=sums('overlap_excess_ns'),uncovered_ns=sums('uncovered_ns'),
                sample_sum_pct=pct(sums('sample_sum_ns'),whole),union_pct=pct(sums('union_ns'),whole),
                min_hit_sum_pct=lo,median_hit_sum_pct=md,max_hit_sum_pct=hi,min_hit_union_pct=mn,median_hit_union_pct=med,max_hit_union_pct=mx,
                median_hit_longest_gap_ns=median(t['longest_gap_ns'] for t in present) if present else '')
def compute(frames,samples,parts,mapped,out):
    windows=list_windows(frames,parts,mapped)
    panel=[]
    frames_set=set(windows['raw'])
    coverage={p:cover(p,mapped.get(p,[])) for p in parts if p.serial in frames_set}
    coverrows=[]
    for p,c in coverage.items():
        f=frames[p.serial]
        is_scene=p.stage in (MAIN,MIRROR)
        more={}
        if is_scene:
            for r in mapped.get(p,[]):
                if r.fn in ('facade_fs','facade_vs','facade_clip_fs','land_fs','settlement_vs','terrain_fs','land_vs','grove_vs','tree_fs','ridge_vs','ridge_fs'):
                    more[r.fn+'_ns']=r.d
        coverrows.append({**c,'t':f['t'],'uploads':f['uploads'],'charged_bytes':f['charged_bytes'],'face_draws_submitted':f['face_draws'],
                  'face_tris_submitted':f['face_tris'],'base_draws_submitted':f['base_draws'],'base_tris_submitted':f['base_tris'],
                  **{k+'_ns':more.get(k+'_ns','') for k in ('facade_fs','facade_vs','facade_clip_fs','land_fs','settlement_vs','terrain_fs','land_vs','grove_vs','tree_fs','ridge_vs','ridge_fs')}})
    write(out/'parts_coverage.csv',coverrows)
    funcs=[]
    stages=[]
    for key,serials in windows.items():
        selected=set(serials)
        observed=[p for p in coverage if p.serial in selected]
        ff=[frames[s] for s in serials]
        panel.append(dict(window=key,serial_n=len(serials),first_serial=serials[0],last_serial=serials[-1],first_t=ff[0]['t'],last_t=ff[-1]['t'],
                 uploads=sum(x['uploads'] for x in ff),upload_frames=sum(x['uploads']>0 for x in ff),charged_bytes=sum(x['charged_bytes'] for x in ff),
                 power='|'.join(sorted(set(x['power'] for x in ff))),thermal='|'.join(sorted(set(str(x['thermal']) for x in ff))),
                 planar=sum(x['planar'] for x in ff),serials_ineligible=len(set(p.serial for p in observed if not p.eligible)),
                 face_draws_sum=sum(x['face_draws'] for x in ff),face_tris_sum=sum(x['face_tris'] for x in ff),
                 base_draws_sum=sum(x['base_draws'] for x in ff),base_tris_sum=sum(x['base_tris'] for x in ff)))
        group=defaultdict(list)
        for p in observed:group[(p.stage,p.ch)].append(p)
        for (stage,ch),ps in sorted(group.items()):
            if stage in (MAIN,MIRROR) and key!='raw':
                need(set(p.serial for p in ps if mapped.get(p))==selected,'missing expected interior scene part')
            stages.append(stage_stats(key,stage,ch,ps,coverage,len(serials)))
            buckets=defaultdict(list)
            for p in ps:
                items=mapped.get(p,[])
                for r in items:buckets[r.name].append((p,r,items))
            sub=[func_stats(key,stage,ch,n,vals,len(ps),len(serials)) for n,vals in buckets.items()]
            funcs.extend(sorted(sub,key=lambda r:-r['sum_sample_ns']))
    need(sum(r['samples'] for r in funcs if r['window']=='raw')==len(samples),'accounting total')
    need(all(c['sample_sum_ns']>=c['union_ns'] for c in coverage.values()),'coverage bounds')
    write(out/'windows.csv',panel)
    write(out/'functions.csv',funcs)
    write(out/'stages.csv',stages)
    return dict(coverage_parts=len(coverrows),sampled_parts=sum(x['rows']>0 for x in coverrows),
                at_most_one_row_per_part_channel_display_name=True,windows={k:len(v) for k,v in windows.items()})
def main():
    out=fresh(sys.argv[1:],'results')
    src=(ROOT/(sys.argv[2] if len(sys.argv)>2 else 'rows')).resolve()
    need(src.parent==ROOT,'local input only')
    auth,frames,reg,samples=load_data(src)
    assigned,view,clocks=align_clocks(samples,frames,out)
    parts,enc,origin,ref=load_join(frames,out)
    catalog=registry_table(reg,samples,out)
    mapped,attribution_checks=attribution(frames,samples,assigned,view,parts,enc,origin,out)
    stats=compute(frames,samples,parts,mapped,out)
    for path,sha in list(PINS.items()):digest(Path(path),sha)
    checks=dict(target=auth,registry=catalog,independent_shader_match=clocks,independent_command_match=ref,
                shader_minus_command_origin_ns=clocks['origin_median_ns']-origin,
                assignment=attribution_checks,tables=stats,pins=PINS)
    (out/'checks.json').write_text(json.dumps(checks,indent=2,ensure_ascii=False)+'\n')
    print('OK',len(samples),'samples;',len(view),'independent scene rows;',len(mapped),'sampled parts;',
          resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'peak RSS, Darwin bytes')
if __name__=='__main__':main()
