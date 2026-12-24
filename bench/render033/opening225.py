"""Additional launch / first-60 accounting. Descriptive only; leaves the frozen score unchanged."""
from score225 import *
import bisect,statistics
from decimal import Decimal
clock=10**8
def readtime(s):
    n=Decimal(s)*clock
    require(n.is_finite() and n==n.to_integral(),'timestamp rounding')
    return int(n)
def pct(samples,q):
    v=statistics.quantiles(samples,n=100,method='inclusive')
    return v[q-1]
def recompute(blocks):
    """Check all four cuts with independent bisection, tick counts, and inclusive quantiles."""
    rates=[];opening=[];cross=[]
    bygroup={g['block']:g for g in blocks['groups']}
    for r in blocks['runs']:
        group=bygroup[r['block']]
        root=nr/r['folder']
        dataset=root/'data'
        f=rows(dataset/'flight.csv');n=rows(dataset/'nora.csv');meta=load(dataset/'nora219.json')
        keys={k:r[k] for k in ('block','quality','period','heat','power','folder','kind','position','letter','arm')}
        keys.update(eligible=group['eligible'],warning=group['warning'])
        require(len(f)==len(n)==meta['rows']==r['n'],'count')
        require(not meta['recovery'] and not meta['end_low_power'] and not meta['interrupted'],'state')
        for a,e in zip(f,n):
            require(a['t']==e['t'] and a['id']==e['id'],'marker')
            require((a['low_power'],a['interrupted'],a['status'],e['present_seen'])==('0','0','4','1'),'history')
            require((float(a['present_s'])>0)==(e['displayed']=='1'),'present callback')
        positions=[readtime(x['t'])for x in f]
        shows=[readtime(x['present_s'])for x in f]
        submit=[readtime(x['submit_s'])for x in n]
        idx=bisect.bisect_left(positions,0)
        count_zero=sum(p==0 for p in shows)
        require(positions[0]==-2*clock and positions[-1]<21*clock and idx==r['lead'],'lead')
        require(count_zero==r['pre_roll_zero'] and shows[:count_zero]==[0]*count_zero and count_zero<idx,'unexplained unshown frame')
        require(all(x<y for x,y in zip(shows[count_zero:],shows[count_zero+1:])),'nonmonotone display timestamps')
        require(all(x<y for x,y in zip(submit,submit[1:])),'nonmonotone submit timestamps')
        for label,start,end in [('preroll',0,idx),('first60_submitted',0,60),('first60_formal',idx,idx+60)]:
            sel=slice(start,end)
            pending=n[sel]
            display=[v for v in shows[sel] if v>0]
            gs=[readtime(i['gpu_start_s'])for i in f[sel]]
            ge=[readtime(i['gpu_end_s'])for i in f[sel]]
            intervals=[(b-a)/1e5 for a,b in zip(display,display[1:])]
            require(end<=len(f) and len(intervals)>=2,'insufficient opening')
            opening.append(dict(**keys,phase=label,first_serial=start+1,last_serial=end,first_t=f[start]['t'],last_t=f[end-1]['t'],submitted=end-start,shown=len(display),zero=end-start-len(display),first_submit_to_first_positive_ms=(display[0]-submit[start])/1e5,first_positive_serial=shows.index(display[0])+1,first_gpu_ms=(ge[0]-gs[0])/1e5,gpu_p50_ms=median(y-x for x,y in zip(gs,ge))/1e5,encode_p95_ms=pct([float(x['encode_ms']) for x in f[sel]],95),p95_ms=pct(intervals,95),p99_ms=pct(intervals,99),longest_ms=max(intervals),fps=(len(display)-1)*clock/(display[-1]-display[0]),peak_alloc_mib=max(int(x['allocated_bytes']) for x in f[sel])/mib,peak_observed_mib=max(int(x['footprint_bytes']) for x in pending)/mib,peak_vm_age_ms=max(float(x['vm_age_ms']) for x in pending),uploads=sum(int(x['uploads']) for x in pending),charged_bytes=sum(int(x['charged_bytes']) for x in pending),scene_ms=r['scene_ms'],construction_ms=r['solar_ms'],startup_ms=r['startup_ms']))
        scored=[w for w in blocks['windows'] if w['folder']==r['folder']]
        require([w['cut_ms'] for w in scored]==[0,500,1000,2000],'cut range')
        for w in scored:
            first=bisect.bisect_left(positions,w['cut_ms']*clock//1000)
            p=shows[first:]
            last=bisect.bisect_right(p,p[-1]-clock)
            span=[bisect.bisect_right(p,x+clock)-i-1 for i,x in enumerate(p[:last])]
            stats=[(right-left)/1e5 for left,right in zip(p,p[1:])]
            lo=span.index(min(span))
            fields=dict(first=first+1,last=len(f),frames=len(p),intervals=len(stats),worst=min(span),eligible_starts=last,ties=span.count(min(span)),first_min_serial=lo+1+first,last_min_serial=lo+1+first+min(span),open_tick=p[lo],close_tick=p[lo]+clock,longest_ms=max(stats),elapsed_s=(p[-1]-p[0])/clock,fps=1000/fmean(stats),p95_ms=pct(stats,95),p99_ms=pct(stats,99))
            for k,v in fields.items():require(abs(w[k]-v)<1e-8,r['folder']+' different '+k)
            rates.append(dict(**keys,cut_ms=w['cut_ms'],**fields))
    for condition in sorted({(x['quality'],x['period'],x['heat'],x['power'])for x in opening if x['eligible'] and x['kind']=='test'}):
        data=[x for x in opening if x['eligible'] and x['kind']=='test' and (x['quality'],x['period'],x['heat'],x['power'])==condition]
        for label in ['preroll','first60_submitted','first60_formal']:
            for arm in ['A','S']:
                items=[x for x in data if x['phase']==label and x['arm']==arm]
                root=dict(zip(('quality','period','heat','power'),condition))
                root.update(phase=label,arm=arm,runs=len(items),unshown=sum(x['zero']for x in items))
                for k in ('submitted','shown','first_submit_to_first_positive_ms','first_gpu_ms','gpu_p50_ms','encode_p95_ms','p95_ms','p99_ms','longest_ms','fps','peak_alloc_mib','peak_observed_mib','uploads','charged_bytes','scene_ms','construction_ms','startup_ms'):
                    root[k]=fmean(x[k] for x in items)
                cross.append(root)
    return {'opening':opening,'opening-summary':cross,'timing-recomputed':rates}
if __name__=='__main__':
    results=recompute(run())
    print('Verified windows',len(results['timing-recomputed']),', opening records',len(results['opening']))
    for x in results['opening-summary']:
        if x['phase']=='first60_formal':print(x['quality'],x['period'],x['arm'],x['runs'],x['unshown'],'FPS',round(x['fps'],2),'scene',round(x['scene_ms'],1),'solar',round(x['construction_ms'],1))
    if 'export' in sys.argv:
        for name,data in results.items():c.output(L/(name+'.csv'),data)
