"""Secondary localization only. Partition each measured flight into the five existing camera labels."""
from score225 import *
from statistics import fmean,median
from bisect import bisect_right
from decimal import Decimal
def camera(tables):
    groups={g['block']:g for g in tables['groups']}
    byflight=defaultdict(list)
    for w in tables['windows']:byflight[w['folder']].append(w)
    slices=[];aggregate=[];slow=[]
    for r in tables['runs']:
        g=groups[r['block']]
        base=nr/r['folder']/'data'
        flight=rows(base/'flight.csv'); nora=rows(base/'nora.csv')
        require(len(flight)==len(nora)==r['n'],'count')
        fields={k:r[k]for k in ('block','folder','order','quality','period','heat','power','content','position','kind','arm','letter')}
        fields.update(eligible=g['eligible'],warning=g['warning'])
        data=[]
        for i,(z,v) in enumerate(zip(flight,nora),1):
            if Decimal(z['t'])<0:continue
            require(i==int(v['serial']) and z['id']==v['id'] and v['present_seen']==v['displayed']=='1','not displayed')
            data.append(dict(i=i,scene=z['scene'],marker=z['id'],t=sw['ticks'](z['t']),p=sw['ticks'](z['present_s']),
                 start=sw['ticks'](z['gpu_start_s']),end=sw['ticks'](z['gpu_end_s']),
                 up=int(v['uploads']),pending=int(z['streaming']),charged=int(v['charged_bytes']),mirror=int(v['planar'])))
        for w in byflight[r['folder']]:
            sample=[x for x in data if x['t']>=w['cut_ms']*100000]
            times=[a['p']for a in sample]
            require(len(sample)==w['frames'] and sample[0]["marker"]=="01",'window')
            run=[]
            for marker in na['LABELS']:
                part=[v for v in sample if v['marker']==marker]
                title=part[0]['scene']
                require(len(part)>=2 and part[-1]['i']-part[0]['i']+1==len(part) and all(z['scene']==title for z in part),'label mismatch')
                lengths=[(z['p']-a['p'])/1e5 for a,z in zip(part,part[1:])]
                require(min(lengths)>0,'bad display span')
                run.append(dict(**fields,cut_ms=w['cut_ms'],marker=marker,scene=title,
                      first=part[0]['i'],last=part[-1]['i'],first_t=part[0]['t']/HZ,last_t=part[-1]['t']/HZ,
                      frames=len(part),intervals=len(lengths),seconds=(part[-1]['p']-part[0]['p'])/HZ,
                      gpu_median_ms=median((a['end']-a['start'])/1e5 for a in part),
                      fps=1000/fmean(lengths),p95_ms=na['pct'](lengths,.95),p99_ms=na['pct'](lengths,.99),
                      longest_ms=max(lengths),uploads=sum(a['up']for a in part),
                      pending_frames=sum(bool(a['pending'])for a in part),charged_bytes=sum(a['charged']for a in part),
                      mirror_frames=sum(a['mirror']for a in part)))
            require(sum(a['frames']for a in run)==w['frames'] and sum(a['intervals'] for a in run)+4==w['intervals'],'label partition')
            cut_elapsed=sum(a['seconds']for a in run)
            spans={x['i']:x['p']for x in sample}
            transition=sum(spans[row['first']]-spans[row['first']-1] for row in run[1:])/HZ
            require(abs(cut_elapsed+transition-w['elapsed_s'])<1e-8 and sum(a['uploads']for a in run)==w['uploads'],'full window not recovered')
            slices+=run
            left=w['first_min_serial']-w['first'];right=w['last_min_serial']-w['first']
            require(len(times)>right>=left>=0 and right-left==w['worst'] and times[left]==w['open_tick'] and bisect_right(times,w['close_tick'])==right+1,'minimum window')
            lo=sample[left];hi=sample[right];sequence=sample[left+1:right+1]
            pred=sample[w['long_from']-w['first']];nxt=sample[w['long_to']-w['first']]
            require(nxt['i']==pred['i']+1 and (nxt['p']-pred['p'])/1e5==w['longest_ms'],'longest endpoint')
            slow.append(dict(**fields,cut_ms=w['cut_ms'],worst=w['worst'],ties=w['ties'],first_t=lo['t']/HZ,first_marker=lo['marker'],
                last_included_t=hi['t']/HZ,last_marker=hi['marker'],start_serial=lo['i'],last_serial=hi['i'],
                uploads_in_second=sum(x['up'] for x in sequence),pending_in_second=sum(bool(x['pending']) for x in sequence),
                max_gap_ms=w['longest_ms'],from_marker=pred['marker'],to_marker=nxt['marker'],from_t=pred['t']/HZ,to_t=nxt['t']/HZ,
                from_serial=pred['i'],to_serial=nxt['i'],upload_from=pred['up'],upload_to=nxt['up'],pending_from=pred['pending'],pending_to=nxt['pending'],
                charge_from=pred['charged'],charge_to=nxt['charged'],cross_markers_elapsed_s=transition))
    for x in tables['overview']:
        cond={k:x[k]for k in ('quality','period','heat','power','content','cut_ms')}
        armset=[y for y in slices if y['eligible'] and all(y[k]==v for k,v in cond.items())]
        require(sum(1 for y in armset if y['kind']=='test')==x['tests']*20,'wrong pairing')
        for marker in na['LABELS']:
            local=[y for y in armset if y['marker']==marker]
            g=defaultdict(list)
            for row in local:g[row['block']].append(row)
            require(len(g)==x['tests']+x['nulls'] and all(len(v)==4 for v in g.values()),'incomplete section')
            agg=dict(**cond,marker=marker,scene=local[0]['scene'],tests=x['tests'],nulls=x['nulls'],warnings=x['warning_blocks'],crossover=x['crossover'],noise_orders=x['noise_orders'])
            for k in ('frames','fps','gpu_median_ms','p95_ms','p99_ms','longest_ms','uploads','charged_bytes','pending_frames','mirror_frames'):
                dif=[];ctrl=[]
                for block,values in g.items():
                    a,d=[fmean(z[k] for z in values if z['letter']==h)for h in 'AB']
                    if groups[block]['kind']=='test':dif.append((a,d,d-a))
                    else:ctrl.append(abs(d-a))
                for name,vals in zip(('A','S','S_minus_A'),zip(*dif)):agg[name+'_'+k]=fmean(vals)
                agg['N_'+k]=max(ctrl) if x['noise_orders'] else None
                agg['both_negative_'+k]=x['crossover']and all(v[2]<0 for v in dif)
            aggregate.append(agg)
    return {'route-markers':slices,'route-marker-summary':aggregate,'slowest':slow}
if __name__=='__main__':
    d=camera(run())
    print({k:len(v) for k,v in d.items()})
    for v in d['route-marker-summary']:
        if v['cut_ms']==1000 and v['quality']==1 and v['period']==0:
            print(v['scene'],*[round(v['S_minus_A_'+k],3)for k in ('frames','fps','gpu_median_ms')])
