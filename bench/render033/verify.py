"""Offline proof of run origin, actual Metal branch, GPU answer and display intervals."""
from acquire import *
import statistics
pins=load(Y/'libraries223.json')
na=runpy.run_path(str(W/'platform/Apple/duo-nora.py'))
sw=runpy.run_path(str(Path(os.environ['K'])/'steady_windows.py'))
sw['check']()
base=na['BASE']
names=na['LIBS']
old_check=na['check_libraries']
outdir=H/'results'/str(b)
outdir.mkdir(exist_ok=True,parents=True)
reskey='b7223c8befd5f07a'
def check_solar(lab,arm,library,modern):
    require(arm=='A' and modern and lab['requested']=='A' and lab['actual']=='S07' and lab['partial']=='solar','bad solar identity')
    require(lab['seal_version']==2 and lab['seal']==na['generation'](lab),'bad seal')
    require(set(lab['libs'])==set(names),'missing library metadata')
    for i,key in enumerate(names):
        v=lab['libs'][key]
        origin=v['origin']
        require(v['id']==i and type(v['loaded']) is bool and not v['error'] and not v['note'],'bad compilation')
        if not v['loaded']:
            require(i not in (0,library) and (origin,v['sha256'])==('-',''),'unloaded')
        elif origin=='A':
            require(i!=library and v['sha256']==base[i],'wrong base sha')
        else:
            require(i in (1,2,3) and origin=='S07' and v['sha256']==pins[key][origin],'wrong 07 sha')
    return 'S07',lab['libs'][names[library]]['sha256']
def telemetry(d,meta,origin):
    # Upstream Nora only knows A/legacy experiments. Extend JUST its library
    # verifier for the solar overlay; other checks (CRC, path, scene, GPU, clock)
    # are original and unchanged. All origins are checked against logs below.
    fn=na['validate']
    fn.__globals__['check_libraries']=check_solar if origin=='S07' else old_check
    try: result=fn(d)
    finally:fn.__globals__['check_libraries']=old_check
    return result
def log_one(txt,pat):
    found=re.findall('^'+pat,txt,re.M)
    require(len(found)==1,f'{pat}: expected 1 got {len(found)}')
    return found[0]
def route_check(log,ar,period,lib,origin,route,app):
    line=log_one(log,'Duo219 requested=.*$')
    require('rt=[name="Apple A20 Pro GPU"' in line and 'apple9=true rt=true rt_render=true requested=true active=true reason="ok"' in line,'no hardware RT')
    vals=dict(s.split('=',1) for s in line.split(' rt=[')[0].split() if '=' in s)
    require(vals['actual']==origin and vals['requested']=='A' and vals['res']==reskey and vals['apple']==base[0] and vals['post']=='799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9','invalid header')
    libs=[]
    for i,k in enumerate(names[1:],1):
        # m2core::source: hardware and daylight accept both directions, ClearDusk only DUSK.
        built_period=1-period if ar=='X' else period
        target=origin if i in (1,2) or (i==3 and built_period==1) else 'A'
        got=vals[k].split(':')
        if got==['-','-']:
            require(i!=lib,'selected library absent')
        else:
            require(got==[target, base[i] if target=='A' else pins[k][target]],f'{k} mixed or unexpected origin')
        if app:
            v=app['lab']['libs'][k]
            require(got==[v['origin'],v['sha256'] or '-'],'app/log mismatch')
        libs.append(got)
    actual=libs[lib-1]
    require(all([r['library_origin'],r['library_sha256']]==actual and int(r['library'])==lib and r['requested']==r['arm']=='A' and r['resources']==reskey and r['actual']==origin and int(r['serial'])==i for i,r in enumerate(route,1)),'route drift')
    return actual[-1]
def answer_rows(log,ar,flight,lib):
    records=re.findall(r'^S07GPU serial=(\d+) status=4 bins=(\[.*?\])(?: gpu=([\d.]+),([\d.]+))?$',log,re.M)
    require(len(records)==len(flight)+2 and {int(r[0]) for r in records}==set(range(1,len(flight)+3)),'GPU evidence coverage')
    def dat(x):
        v=json.loads(x[1]);require(len(v)==64 and all(type(n)==int and 0<=n<2**32 for n in v),'invalid GPU evidence')
        return v
    records.sort(key=lambda x:int(x[0]))
    results=[]
    for i,r in enumerate(flight):
        if b>=225:
            match=[x for x in records if abs(float(x[2])-float(r['gpu_start_s']))<1.1e-8 and abs(float(x[3])-float(r['gpu_end_s']))<1.1e-8]
            require(len(match)==1 and int(match[0][0])==i+3,'numbered GPU command mismatch '+r['id'])
        v=dat(records[i+2])
        require(all(n==0 for n in v[16:32]),'planar unexpected')
        require(sum(v[1:5])==sum(v[9:12])==v[lib+8] and v[1]+v[2]==sum(v[5:8]) and v[7]==0,'accounting')
        if ar!='C':require(v[8]==v[12]==0 and not any(v[32:]),'wrong table result')
        if ar=='C':require(v[8]==v[12]==v[13]>0 and v[32] in (1,2),'canary not detected')
        if ar=='I':require(not any(v),'inert wrote')
        if ar=='N':require(v[4]>0 and v[13]==0 and not any(v[1:4]),'negative failed')
        if b>=225:require(v[13]>=v[1]+v[2],'bad full denominator')
        results.append(dict(id=r['id'],serial=i+3,light=v[1],dark=v[2],undecided=v[3],unavailable=v[4],coarse=v[5],fine=v[6],bad_replay=v[7],any_diff=v[8],major_diff=v[12],compared=v[13] if b>=225 else None))
    if ar=='P': require(sum(x['light']+x['dark'] for x in results)>0,'no answers')
    return results
def validate(folder):
    m=verified()
    d=nr/folder
    rec=load(d/'acquisition.json')
    raw=tree(d);del raw['acquisition.json']
    meta=load(d/'run.json');data=d/'data'
    require(rec['hashes']==raw and rec['run']==meta['run'],'acquisition drift')
    require(meta['source']==m['source'] and meta['package']==sha(cert) and meta['installed']==sha(devroot/'receipt.json') and meta['build']==b and sha(Y/'libraries223.json')==m['pin'],'mix of builds')
    dev=load(devroot/'receipt.json')['device']
    for fn in ('before.json','after.json'):
        p=load(d/fn)
        require(p['matched'] and p['transport']=='wired' and all(dev[k]==p[k] for k in ('devicePin','app','product','osBuild')),'phone mismatch')
    log=(d/'launch.log').read_text(errors='replace')
    require(not any(s in log for s in ['Duo219 stale','Metal submission error','Duo photo error','Duo save error','S07GPU failed','variant failed','Scene initialization failed','Terrain worker disconnected','Duo219 conflict','Duo interrupted','panicked at']),'failure in log')
    ar,mode,q,period=[meta[k] for k in ('solar','mode','quality','period')]
    proof=ar in ('N','P','I','C')
    lib=1 if q==2 else 2+period
    origin='S07P' if proof else 'A' if ar in ('A','L') else 'S07'
    require(log.count('Duo start mode='+mode+' run='+meta['run']+' ')==1 and log.count('Duo done rows=')==1,'run mix')
    count=int(log_one(log,r'Duo done rows=(\d+) interrupted=false$'))
    log=log.split('Duo done rows=')[0]
    fl=rows(data/'flight.csv'); route=rows(data/'route218.csv')
    require(len(fl)==len(route)==count,'bad row count')
    app=load(data/'nora219.json') if mode!='photos' else None
    sh=route_check(log,ar,period,lib,origin,route,app)
    info=dict(build=b,run=meta['run'],folder=folder,arm=ar,mode=mode,q=q,p=period,lib=lib,origin=origin,sha=sh,rows=count,acquisition=sha(d/'acquisition.json'),heat=sorted(set(int(r['thermal']) for r in fl)),alloc=max(int(r['allocated_bytes'])for r in fl))
    flags=(0 if ar in ('N','X','L','A') else (1<<period))
    if origin=='A':
        require(not any(x in log for x in ('active snapshot=','S07Library','S07Bind','SkyArc 07 frame table','S07GPU','S07Budget debit')),'unexpected solar')
        if ar=='L':require('not admitted under the budget: original hardware RT' in log,'budget fallback')
    else:
        side=('Day','Dusk')[1-period if ar=='X' else period]
        dt=log_one(log,fr'SkyArc 07 {side} active snapshot=1 in ([0-9.]+)ms')
        debit=int(log_one(log,r'S07Budget debit=(\d+) existing=0 limit=796917760 headroom=8388608$'))
        require(0<debit<=796917760,'bad debit')
        charge=log_one(log,r'SkyArc 07 receipt Some\(BuildCharge \{ (.*) \}\)$')
        require(all(f in charge for f in ['over: false','complete: true','ticket: Some(Ticket { snapshot: 1, epoch: 1 })','direct: false','unmeasured: 0','writer_inline_bytes: Some(2048)','writer_list_bytes: Some(65536)']),'incomplete budget receipt')
        require('pages=16384' in log and 'triangles=3720158' in log,'wrong scene')
        lines=re.findall(r'^SkyArc 07 frame .* flags=(\d+) version=0x7219001 snapshot=1 epoch=1$',log,re.M)
        require(lines and set(lines)=={str(flags)} and len(lines)==len(re.findall('^SkyArc 07 frame ',log,re.M)),'route changed '+str(lines[:4]))
        info.update(debit=debit,construction_ms=float(dt),scratch=int(re.search(r'total_peak: (\d+)',charge)[1]),flags=flags)
        if proof:
            require(log_one(log,r'S07AS tris=(\d+ xyz_crc=\w+)$')=='3720158 xyz_crc=8a730206','bad geometry source')
            info['answers']=answer_rows(log,ar,fl,lib)
        else:require('S07GPU' not in log,'probed timed run')
        if mode=='photos' and b>=225:
            binds=re.findall(r'^S07Bind serial=(\d+) flags=(\d+) variant=(\w+) control=(\d+) snapshot=1 epoch=1 dir=(\d+) pool=(\d+)$',log,re.M)
            require(len(binds)==count+2 and all((int(i)==n and int(flag)==flags and v==str(proof).lower() and int(k)=={'C':1,'I':2}.get(ar,0) and int(ds)>0 and int(ps)>0) for n,(i,flag,v,k,ds,ps) in enumerate(binds,1)),f'wrong binding {binds[:1]}')
    if mode=='photos':
        FL['validate'](data,'photos',meta['ids'],None,False,0)
        require(all(int(x['period'])==period and tuple(int(x[k]) for k in ['w','h','out_w','out_h'])==tuple(na['SIZES'][1])for x in fl),'wrong settings')
    else:
        result=telemetry(d,meta,origin)
        info.update(heat=result['thermal'],battery=result['battery'],startup_ms=result['startup_ms'],process_peak=result['process_peak_bytes'],content=result['content'],seal=result['seal'],missing=result['missing_callbacks'],end_footprint=app['end_footprint_bytes'])
        if mode=='nora':
            t=sw['ticks'];trace=rows(data/'nora.csv')
            fs=[(i,t(x['t']),t(x['present_s']),int(y['uploads']),int(y['charged_bytes']),t(x['gpu_start_s']),t(x['gpu_end_s']))for i,(x,y)in enumerate(zip(fl,trace),1)]
            info.update(windows=[sw['window'](fs,cut) for cut in sw['CUTS']],lead=sum(x[1]<0 for x in fs),exclude=result['exclude'],targets=result['targets'])
        if mode=='nora-stages':info['markers']=result['markers']
    if b>=225 and mode in ('photos','nora-photos'):
        settled=mode=='photos' or '--settle-photos225' in meta['args']
        info['tiles']=[]
        for id_,cold,t,s,pending,u,by,ids in re.findall(r'^S07Tiles shot=(\d+) cold=(\w+) t=([-\d.]+) settled=(\w+) pending=(\w+) uploads=(\d+) charged=(\d+) active=(\[.*?\])$',log,re.M):
            if cold=='true':continue
            tiles=json.loads(ids)
            require(s==str(settled).lower() and (not settled or pending=='false') and tiles==sorted(set(tiles)),'active set')
            info['tiles'].append(dict(id=id_,t=t,ids=tiles,pending=pending=='true',uploads=int(u),charged=int(by)))
        quoted=[x for x in fl if mode=='photos' or round(float(x['t'])*30) in set(na['SHOTS'])|set(na['motion_indices'](meta['motion219']) if meta.get('motion219') else [])]
        require(len(quoted)==len(info['tiles']) and all(x['id']==z['id'] and abs(float(x['t'])-float(z['t']))<.00002 and int(x['streaming'])==int(z['pending']) for x,z in zip(quoted,info['tiles'])),'shot binding')
    return info
def save(folder):
    info=validate(folder)
    out=outdir/(folder+'.json')
    if out.exists():require(load(out)==info,'superseded result')
    else:put(out,info)
    print(folder,info['origin'],info['rows'],info['heat'],info.get('exclude',''),[round(w['fps'],2)for w in info.get('windows',[])],flush=True)
    return info
if __name__=='__main__':
    for name in sys.argv[1:]:save(Path(name).name)
