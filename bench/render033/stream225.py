"""Show the stream load remaining in each prespecified window and the actual overlap of Metal commands."""
from score225 import *
def inspect_runs(tables):
    strict={g['block']:g for g in tables['groups']}
    evidence=[]; overall=[]
    for a in tables['runs']:
        corpus=nr/a['folder']/'data'
        fl,tr,rt=[rows(corpus/name)for name in ['flight.csv','nora.csv','route218.csv']]
        tick=sw['ticks']
        require(len(fl)==len(tr)==len(rt)==a['n'],'incomplete data')
        group=strict[a['block']]
        cases=[]
        for i,(x,y,z) in enumerate(zip(fl,tr,rt),1):
            require(str(i)==y['serial']==z['serial'] and x['t']==y['t'] and x['id']==y['id'],'frame label')
            require(y['uploads']==z['uploads'] and y['charged_bytes']==z['charged'] and y['planar']==z['planar'],'route binding')
            g,h,s,p=map(tick,(x['gpu_start_s'],x['gpu_end_s'],y['submit_s'],x['present_s']))
            t=tick(x['t'])
            require(0<s<=g<h and (p>=h or t<0) and x['status']=='4'and x['low_power']=='0','clock')
            cases.append(dict(t=t,serial=i,submit=s,g=g,h=h,p=p,displayed=int(y['displayed']),inflight=int(y['in_flight']),upload=int(y['uploads']),cost=int(y['charged_bytes']),pending=int(x['streaming']),rejected=int(x['skips']),wait=float(x['drawable_ms']),cpu=float(x['cpu_ms']),encode=float(x['encode_ms'])))
        windows=[x for x in tables['windows']if x['run']==a['run']]
        for cut,stop in [(-2000,0),(0,21000),(500,21000),(1000,21000),(2000,21000)]:
            sample=[x for x in cases if cut*100000<=x['t']<stop*100000]
            def total(k):return sum(x[k]for x in sample)
            def elapsed(start,end):
                return median((x[end]-x[start])/1e5 for x in sample if x[end]>0)
            def last(k):
                return max((x['t']/HZ for x in sample if x[k]),default=None)
            if cut>=0:
                w=next(x for x in windows if x['cut_ms']==cut)
                require(w['frames']==len(sample)==total('displayed') and total('upload')==w['uploads'] and total('cost')==w['charged_bytes'],'window validation')
            info={k:a[k]for k in ('block','quality','period','heat','power','kind','order','arm','folder','run')}
            evidence.append(dict(**info,eligible=group['eligible'],warning=group['warning'],cut_ms=cut,stop_ms=stop,count=len(sample),displayed=total('displayed'),refused=total('rejected'),pending_frames=total('pending'),uploads=total('upload'),charged_bytes=total('cost'),upload_frames=sum(x['upload']>0 for x in sample),last_pending_s=last('pending'),last_upload_s=last('upload'),inflight_max=max(x['inflight']for x in sample),overlap_pairs=sum(x['h']>y['g']for x,y in zip(sample,sample[1:])),drawable_ms=median(x['wait'] for x in sample),encode_ms=median(x['encode']for x in sample),cpu_ms=median(x['cpu'] for x in sample),submit_to_gpu_ms=elapsed('submit','g'),gpu_duration_ms=elapsed('g','h'),gpu_end_to_show_ms=elapsed('h','p'),submit_to_show_ms=elapsed('submit','p')))
    for (q,p,heat,power,arm) in sorted(set((v['quality'],v['period'],v['heat'],v['power'],v['arm']) for v in evidence if v['eligible']and v['kind']=='test')):
        d=[r for r in evidence if r['eligible']and r['kind']=='test'and (r['quality'],r['period'],r['heat'],r['power'],r['arm'])==(q,p,heat,power,arm)]
        for cut in (-2000,0,500,1000,2000):
            w=[v for v in d if v['cut_ms']==cut]
            r=dict(quality=q,period=p,heat=heat,power=power,arm=arm,cut_ms=cut,runs=len(w),frames=sum(v['count']for v in w),shown=sum(v['displayed']for v in w),skips=sum(v['refused']for v in w),has_upload=sum(v['uploads']>0 for v in w),has_pending=sum(v['pending_frames']>0 for v in w),median_uploads=median(v['uploads']for v in w),median_mib=median(v['charged_bytes']/mib for v in w),min_last_upload_s=min((v['last_upload_s']for v in w if v['last_upload_s']!=None),default=None),max_last_upload_s=max((v['last_upload_s']for v in w if v['last_upload_s']!=None),default=None),overlap_pairs=sum(v['overlap_pairs']for v in w),all_pairs=sum(v['count']-1 for v in w))
            for k in ('drawable_ms','encode_ms','cpu_ms','submit_to_gpu_ms','gpu_duration_ms','gpu_end_to_show_ms','submit_to_show_ms'):r[k]=median(v[k]for v in w)
            overall.append(r)
    return {'streaming':evidence,'streaming-summary':overall}
if __name__=='__main__':
    summary=inspect_runs(run())
    for name,data in summary.items():
        print(name,len(data))
        if 'export' in sys.argv:c.output(L/(name+'.csv'),data)
    for x in summary['streaming-summary']:
        if x['cut_ms']==1000:print(x['quality'],x['period'],x['arm'],x['has_upload'],round(x['median_mib'],2),x['min_last_upload_s'],x['overlap_pairs'],x['all_pairs'])
