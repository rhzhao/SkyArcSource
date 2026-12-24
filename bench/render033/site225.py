"""Fixed-view single-frame observations, deliberately kept separate from timed trials."""
from evidence import *
from statistics import median
def inspect_sites():
    lookup={}
    for p in sorted(outdir.glob('[0-9][0-9]-*.json')):
        info=load(p)
        d=nr/info['folder']/'data'
        run=extra(info)
        f=rows(d/'flight.csv')
        route=rows(d/'route218.csv')
        for i,(r,z) in enumerate(zip(f,route)):
            require(r['status']=='4' and z['serial']==str(i+1)and info['mode']=='photos','photo completion')
            key=(r['id'],info['arm'])
            require(key not in lookup,'reused shot')
            dt=(sw['ticks'](r['gpu_end_s'])-sw['ticks'](r['gpu_start_s']))/1e5
            require(dt>0,'bad GPU clock')
            a=info.get('answers',[None]*len(f))[i]
            if a:require(a['id']==r['id'] and a['serial']==i+3,'unmatched answer')
            lookup[key]=(dict(folder=info['folder'],run=info['run'],library=run['selected'],flags=run['selected_flags'],elapsed_ms=dt,thermal=r['thermal'],streaming=r['streaming'],uploads=z['uploads'],charged=z['charged'],sha=sha(d/(r['id']+'.png'))),a)
    result=[]; variant=[]
    visual=rows(L/'visual.csv')
    for row in visual[:28]:
        sid=row['number'];p=int(row['period'])
        a,s,probe=(lookup[(sid,arm)][0]for arm in 'ASP')
        info=lookup[(sid,'P')][1]
        cmp=visual[137+int(sid)]
        require(a['sha']==s['sha']==row['left_sha']==cmp['left_sha']!=probe['sha']==cmp['right_sha'] and cmp['tiles_same']=='True','unexpected pixels')
        require(a['library']=='A'and s['library']=='S07'and probe['library']=='S07P' and s['flags']==probe['flags']==(1<<p),'library mismatch')
        totals=info['light']+info['dark']
        n=totals+info['undecided']+info['unavailable']
        require(totals==info['coarse']+info['fine'] and info['any_diff']==info['major_diff']==info['bad_replay']==0,'wrong count')
        ds=dict(number=sid,diagnostic=cmp['number'],scene=row['scene'],period=p,city=int(row['city']),**info,sample_total=n,sample_hits=totals,sample_hit_ratio=totals/n if n else None,fine_share=info['fine']/totals if totals else None,delta_pixels=int(cmp['pixels']),probe_peak=int(cmp['peak']),a_s_equal=True,s_minus_a_ms=s['elapsed_ms']-a['elapsed_ms'],p_to_a=probe['elapsed_ms']/a['elapsed_ms'])
        for arm,x in zip('ASP',[a,s,probe]):
            for k,v in x.items():ds[arm+'_'+k]=v
        result.append(ds)
        if sid in ('06','20'):
            for arm in 'ASLXPNCI':
                x,ans=lookup[(sid,arm)]
                require(x['sha']==(a['sha']if arm in 'ASLX'else probe['sha']),'control rendered unexpectedly')
                variant.append(dict(number=sid,arm=arm,period=p,**x,a_equal=x['sha']==a['sha'],probe_equal=x['sha']==probe['sha'],compared=ans['compared']if ans else None,any_diff=ans['any_diff']if ans else None))
    summary=[]
    for p in range(2):
        period=[x for x in result if x['period']==p]
        for filt in ['all','city','other','answered','none']:
            sel=[x for x in period if {'all':True,'city':x['city']==1,'other':x['city']==0,'answered':x['compared']>0,'none':x['compared']==0}[filt]]
            tally={k:sum(x[k]for x in sel)for k in ('compared','any_diff','light','dark','undecided','unavailable','coarse','fine','sample_total','sample_hits')}
            values=[x['s_minus_a_ms']for x in sel]
            record=dict(period=p,subset=filt,count=len(sel),numbers=' '.join(x['number']for x in sel),**tally,positive_count=sum(v>0 for v in values),median_extra_ms=median(values),min_extra_ms=min(values),max_extra_ms=max(values),p_ratio_median=median(x['p_to_a']for x in sel))
            summary.append(record)
            print(p,filt,len(sel),record['positive_count'],round(median(values),3),tally['compared'],tally['coarse'],tally['fine'],tally['sample_total'])
    return {'single-frames':result,'single-controls':variant,'single-summary':summary}
if __name__=='__main__':
    for name,data in inspect_sites().items():
        if 'export' in sys.argv:c.output(L/(name+'.csv'),data)
