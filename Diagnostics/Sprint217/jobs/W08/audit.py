"""Read-only Sprint217 diagnostics. Python 3, no external dependencies."""
import csv, hashlib, itertools, json, sys
from pathlib import Path
W=Path(__file__).resolve().parent
D=W.parents[1]
LIMIT=112*1024*1024
manifest={}
def read(f):
    manifest[str(f)]=hashlib.sha256(f.read_bytes()).hexdigest()
    with f.open() as src:
        return list(csv.DictReader(src))
def check(ok,loc,msg):
    if not ok: raise ValueError(f'{loc}: {msg}')
def write(name,rows):
    with (W/name).open('w') as out:
        w=csv.DictWriter(out,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def phone():
    files=sorted((D/'phone216').glob('timing-216-*/data/flight.csv'))
    check(len(files)==4,'timing','expected four')
    summary=[]; events=[]
    for f in files:
        run=f.parents[1].name
        rows=read(f)
        last=None
        for line,r in enumerate(rows,2):
            where=f'{run}:{line}'
            check([r[k] for k in 'quality rt fx w h out_w out_h weather interrupted status'.split()]==
                  '1 1 1 1536 1081 2853 2007 0 0 4'.split(),where,'scope changed')
            check(r['streaming'] in ('0','1') and int(r['allocated_bytes'])>0,where,'invalid sample')
            check((int(r['id'])-1)//14==int(r['period']),where,'id/period')
            check(not last or r['id']!=last['id'] or float(r['t'])>float(last['t']),where,'time order')
            r['gpu_ms']=1000*(float(r['gpu_end_s'])-float(r['gpu_start_s']))
            check(r['gpu_ms']>0,where,'gpu interval')
            r['line']=line
            r['alloc']=int(r['allocated_bytes'])
            r['delta']=r['alloc']-last['alloc'] if last else None
            r['from_id']=last['id'] if last else ''
            last=r
        ids=list(dict.fromkeys(r['id'] for r in rows))
        meta=json.loads((f.parents[1]/'run.json').read_text())
        check(meta['run']==run and meta['build']==216 and meta['ids']==ids and meta['weather']==0,run,'manifest')
        start=14*int(rows[0]['period'])+1
        check(ids==[f'{i:02}' for i in range(start,start+14)],run,'route')
        def summarize(block,scope):
            a,b=block[0],block[-1]
            peak=max(block,key=lambda r:r['alloc'])
            lo=min(block,key=lambda r:r['alloc'])
            drops=[r for r in block if (r['delta'] or 0)<0]
            low=min(drops,key=lambda r:r['delta']) if drops else None
            record=dict(run=run,quality=a['quality'],period=a['period'],weather=a['weather'],
                        id=a['id'] if scope!='run' else 'all',scope=scope,
                        start_line=a['line'],end_line=b['line'],t_start=a['t'],t_end=b['t'],
                        thermal='/'.join(sorted({r['thermal'] for r in block})),n=len(block),
                        pending=sum(int(r['streaming']) for r in block),
                        gpu_total_ms=round(sum(r['gpu_ms'] for r in block),5),enter_delta=a['delta'],start=a['alloc'],floor=lo['alloc'],peak=peak['alloc'],
                        peak_line=peak['line'],peak_id=peak['id'],peak_t=peak['t'],end=b['alloc'],
                        peak_to_end=peak['alloc']-b['alloc'],largest_drop=low['delta'] if low else '',
                        drop_line=low['line'] if low else '')
            for p in ('0','1'):
                d=[r['delta'] for r in block if r['streaming']==p and r['delta']!=None]
                for key,sgn in [('up',1),('flat',0),('down',-1)]:
                    record[f'p{p}_{key}']=sum(((x>0)-(x<0))==sgn for x in d)
            summary.append(record)
        summarize(rows,'run')
        for id,group in itertools.groupby(rows,key=lambda r:r['id']):
            block=list(group)
            summarize(block,'leg')
            for label,l,h in [('warm',-10,0),('entry',0,.2),('cut',.2,.5),('steady',.5,100)]:
                part=[r for r in block if l<=float(r['t'])<h]
                if part:summarize(part,label)
            if id in ('20','21','27','28'):
                measured=[r for r in block if float(r['t'])>=0]
                win=max((measured[j:j+30] for j in range(len(measured)-29)),key=lambda w:sum(r['gpu_ms'] for r in w))
                summarize(win,'max30samples')
            if id=='28':
                summarize([r for r in block if 7.8<=float(r['t'])<=9.1],'7.8-9.1')
        for r in rows:
            if r['delta'] or r['id']!=r['from_id'] or r['id'] in ('20','21','27','28'):
                events.append(dict(run=run,**{k:r[k] for k in
                     'line from_id id period scene weather quality t x y z speed bank yaw pitch thermal streaming alloc delta gpu_ms'.split()}))
    write('phone.csv',summary);write('events.csv',events)
    for s in summary:
        if s['scope'] in ('run','7.8-9.1','max30samples') or s['scope']=='leg' and s['id'] in ('20','21','27','28'):
            print(*(s[k] for k in 'run scope id n pending start peak peak_line peak_id peak_t end largest_drop drop_line p0_up p0_down p1_flat'.split()))
def probe(stream,raw):
    check(len(stream)==len(raw)==690,'Nora','length')
    charge=active=jobs=lo=hi=0
    limit=LIMIT
    out=[]
    for i,(r,b) in enumerate(zip(stream,raw)):
        loc=f'stream.csv:{i+2}'
        def test(ok,msg):check(ok,loc,msg)
        v={k:int(x) for k,x in r.items() if not k.endswith(('_ms','_us'))}
        test(min(v.values())>=0,'negative')
        test(v['seq']==i and int(b['serial'])==i+1 and int(b['frame'])==i-60 and
             int(b['pending'])==v['pending'],'sequence/pending')
        test(v['pending']<=1 and not v['stopped'] and not v['settle'] and v['steps']==1,'outside moving profile')
        u,e=v['uploads'],v['evicted']
        a,c,d=v['upload_resident_bytes'],v['upload_charged_bytes'],v['evicted_bytes']
        test(0<=a<=c and (u>0)==(a>0)==(c>0) and (e>0)==(d>0),'byte semantics')
        test(e<=active and d<=charge and (e==active)==(d==charge),'eviction')
        test(v['gen_worker']<=2 and not v['gen_inline'] and
             v['gen_worker']==v['stale']+u+v['upload_skipped']+v['upload_failed'] and
             v['rejected']<=v['upload_skipped']+v['upload_failed'],'result accounting')
        test(v['gen_worker']<=jobs,'received before request')
        jobs+=v['requested']-v['gen_worker']
        test(jobs==v['jobs_in_flight']<=8 and (not jobs or v['pending']),'job balance')
        active+=u-e;charge+=c-d
        test(active==v['active']<=168,'slot balance')
        test(charge==v['charged_bytes']<=v['limit_bytes']<=limit,'charge balance')
        test((v['limit_bytes']<limit)==bool(v['upload_failed']),'limit change')
        limit=v['limit_bytes']
        # Evictions precede uploads. Removed length lies between 0 and its charge.
        lo=max(0,lo-d)+a
        hi=min(hi,charge-c)+a
        test(0<=lo<=hi<=charge,'bounds')
        out.append(dict(line=i+2,id=b['id'],frame=b['frame'],t=b['t'],quality=b['quality'],
                        period=b['period'],allocated=int(b['allocated']),
                        delta=int(b['allocated'])-int(raw[i-1]['allocated']) if i else None,
                        pending=v['pending'],uploads=u,evicted=e,add_length=a,add_charge=c,
                        removed_charge=d,active=active,charge=charge,lo=lo,hi=hi))
    return out
if __name__=='__main__':
    phone()
    path=D/'nora'/(sys.argv[1] if len(sys.argv)>1 else 'A-1-1-stages-fit2')
    check((path/'ok').is_file(),path,'not completed')
    stream=read(path/'stream.csv');raw=read(path/'raw.csv')
    key,period,q,mode,tag=json.loads((path/'run.json').read_text())['spec'].split(':')
    check(path.name=='-'.join([key,period,q,mode,tag]) and mode in ('stream','stages'),path,'spec')
    lib='hardware' if q=='2' else ('clear_dusk' if period=='1' else 'daylight')
    check(all((r['quality'],r['period'],r['lib'])==(q,period,lib) for r in raw),path,'library')
    result=probe(stream,raw)
    write('nora.csv',result)
    (W/'sha.json').write_text(json.dumps(manifest,indent=2))
    for key in ('uploads','evicted','add_length','add_charge','removed_charge'):
        print(key,sum(x[key] for x in result))
    for key in ('lo','hi','charge','active','allocated','removed_charge'):
        print('peak',key,max(result,key=lambda x:x[key]))
    print('tail',result[-1])
    for cond in (lambda x:x['uploads'] and not x['pending'],lambda x:x['uploads'] and x['delta']<=0,
                 lambda x:x['evicted'] and x['delta']>=0,lambda x:x['pending'] and not x['uploads']):
        found=list(filter(cond,result));print(len(found),found[:1])
    for k in ('seq','charged_bytes','active','upload_resident_bytes','limit_bytes','jobs_in_flight','stopped'):
        bad=[dict(x) for x in stream];bad[1][k]=str(int(bad[1][k])+10**9)
        try: probe(bad,raw)
        except ValueError as exc: print('rejected',k,exc)
        else: raise RuntimeError(k)
