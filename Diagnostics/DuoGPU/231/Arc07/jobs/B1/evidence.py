"""B1. CPU-only replay of frozen archive files. All outputs go to a new job-local directory."""
import argparse, bisect, csv, hashlib, itertools, json, math, mmap, os, re, statistics, struct, subprocess, sys, zlib
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GPU = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU')
P221 = GPU/'219/R02'
P225 = GPU/'223/Solar01'
T = GPU/'227/OldTown'
D227 = Path('/Volumes/SkyArcStorage/Deliveries/DuoGPU227')
W230 = GPU/'228/F406/work/f230'
P221SRC = P221/'packages/dev221c/proof/src'
P225SRC = P225/'work/solar225'
CLOCK = 10**8
MS = 10**5
SEASONS = ['daylight','clear_dusk']
ARMS = ['A','FS','F']
SHA = {}
TABLE = defaultdict(list)
MED = statistics.median
WINS = {'old':(737,960),'pre_dome':(737,860),'dome':(860,960),'east':(1630,1730),'away':(1960,2060),
        'lake':(1430,1530),'roof':(1780,1880),'port':(618,718),'formal':(0,2100)}
CONTRAST = {'fStageNoise':('A','A'),'splitStage':('A','FS'),'fSpecific':('FS','F'),
            'fStageLook':('A','F'),'fStageMirror':('A','F')}
METRICS = ('gpu','main_f','main_v','mirror_f','mirror_v','main_v_mirror_f_overlap')
def need(ok,why):
    if not ok: raise ValueError(why)
def tick(s):
    x = Decimal(s)*CLOCK
    need(x.is_finite() and x==int(x), ('clock',s))
    return int(x)
def ms(x):
    return round(x/MS,9) if x is not None else None
def sha(x): return hashlib.sha256(x).hexdigest()
def digest(path,expected=None):
    path=Path(path)
    if path not in SHA:
        h=hashlib.sha256()
        with path.open('rb') as f:
            for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
        SHA[path]=h.hexdigest()
    if expected is not None:need(SHA[path]==expected,('sha256',str(path),expected,SHA[path]))
    return SHA[path]
def read(path):
    digest(path)
    return path.read_text()
def js(path):return json.loads(read(path))
def rows(path):
    digest(path)
    with path.open(newline='') as f:return list(csv.DictReader(f))
def manifest(path):return {p:h for h,p in (s.split('  ',1) for s in read(path).splitlines())}
def textblock(src,func):
    # Generated MSL formatting only. Functions start at column 0. Match the closed body verbatim.
    found=list(re.finditer(r'^(?:inline )?(?:fragment |vertex )?(?:[\w:<>]+) '+func+r'\(\n.*?^\}',src,re.M|re.S))
    need(len(found)==1,('function',func,len(found)))
    m=found[0]
    return 1+src.count('\n',0,m.start()),m[0]
def line(src,needle):
    need(src.count(needle)==1,('line',needle,src.count(needle)))
    return 1+src.count('\n',0,src.index(needle))
def check_sources():
    sealed=manifest(D227/'SHA256SUMS')
    for path in (T/'R1/pins.json',T/'R2/pins.json',D227/'fixed.csv',D227/'windows.csv'):
        digest(path,sealed[str(path)])
    pins=[js(T/f'R{i}/pins.json') for i in (1,2)]
    msl={}
    for arm,root in [('A',P225/'baseline/A1'),('FS',T/'R1'),('F',T/'R2')]:
        for lib in SEASONS:
            path=root/(lib+'.metal')
            want=[pin['libs'][lib][arm] for pin in pins if arm in pin['libs'][lib]]
            need(want and set(want)=={digest(path)},('MSL pins',arm,lib))
            if arm!='A':
                digest(path,sealed[str(path)])
                for src in (P221SRC,P225SRC,W230):
                    digest(src/'graphics/src/apple/bench219'/arm/(lib+'.metal'),want[0])
            msl[arm,lib]=path
    for arm in ARMS:
        day=read(msl[arm,'daylight'])
        for old,new in [('g.sun.w','0.24f'),('g.climate.x','0.0f'),('g.atmosphere.x','0.0f')]:
            TABLE['replacements'].append(dict(arm=arm,old=old,new=new,count=day.count(old)))
            day=day.replace(old,new)
        need(day==read(msl[arm,'clear_dusk']),('clear dusk derivation',arm))
    fns=['facade_fs','facade_clip_fs','landscape','facade_glass','wall_finish','kovik_surface','district_paving',
         'city_reflection','scene_ray','city_query','nativeAny','nativeHit','reliefHit','reliefAny']
    for lib in SEASONS:
        base=read(msl['A',lib])
        split=read(msl['FS',lib])
        final=read(msl['F',lib])
        # Outside the helper and first marker the two sources must be the same.
        def modulo(s):
            return s.replace(textblock(s,'f1_forward')[1],'').replace('// duo219 F1 split','// duo219 F1 on')
        need(modulo(split)==modulo(final),'unexpected FS/F changes beyond f1_forward')
        def fsbody(s):return textblock(s,'facade_fs')[1]
        need(fsbody(base).replace(' = landscape(',' = f1_landscape(')==fsbody(split)==fsbody(final),'facade_fs delta')
        for arm,s in zip(ARMS,(base,split,final)):
            need('f_2.part = 3.5;' in fsbody(s) and 'function_constant' not in s,'entry point assumptions')
            if arm!='A':
                need(s.count('f1_landscape(')==2 and s.count('f1_forward(')==2,'helper use')
                need(textblock(split,'f1_landscape')[1]==textblock(final,'f1_landscape')[1],'wrapper modified')
            for fn in fns+([] if arm=='A' else ['f1_landscape','f1_forward']):
                start,body=textblock(s,fn)
                if fn in fns[1:]: need(body==textblock(base,fn)[1],('helper modified',arm,lib,fn))
                TABLE['functions'].append(dict(arm=arm,library=lib,function=fn,start_line=start,
                    end_line=start+body.count('\n'),sha256=sha(body.encode())))
            for n,row in enumerate(s.splitlines(),1):
                if re.search(r'\b(?:f1_forward|(?:f1_)?landscape|wall_finish|facade_glass|city_reflection|scene_ray|city_query|nativeHit|nativeAny|reliefHit|reliefAny|reflectedHit)\(',row) and row.startswith(' '):
                    TABLE['calls'].append(dict(arm=arm,library=lib,line=n,source=row.strip()))
    builds=[(221,P221SRC,P221/'packages/dev221c',P221/'device/build-221/receipt.json',P221/'work/mix-dev221c/src.sha256','proof/valid.json','attest'),
            (225,P225SRC,P225/'packages/b225',P225/'device/b225/receipt.json',P225/'packages/b225/source.sha256','audit.json','package')]
    for build,src,pkg,rpath,hashes,audit,receiptkey in builds:
        receipt=js(rpath)
        need(receipt['verified'] and receipt['build']==build,'receipt')
        digest(pkg/audit,receipt[receiptkey])
        att=js(pkg/audit)
        digest(hashes,att['source'])
        files=manifest(hashes)
        apple=src/'graphics/src/apple'
        for rel in ['platform/Apple/build-native.sh','graphics/src/world/survey.rs']+[
            'graphics/src/apple/'+fn+'.rs' for fn in ['scene','render','trial','pipeline','stages','lab218']]:
            digest(src/rel,files[rel])
        scene=read(apple/'scene.rs')
        pipe=read(apple/'pipeline.rs')
        need('lib.get_function(fs, None)' in pipe and 'lib.get_function(vs, None)' in pipe and
              'let opt = CompileOptions::new();' in pipe and 'new_library_with_source(src, &opt)' in pipe,'library creation')
        need('(&pipes.facade, &pipes.facade_mirror)' in scene and 'if dry { opaque } else { clipped }' in scene,'mirror routing')
        need('Arm::V => Some(CityMode::Cull)' in scene and '_ => None,' in scene,'city routing')
        exe=pkg/'iPhoneOS/SkyArc Apple.app/SkyArcApple'
        digest(exe,receipt['input_exe'])
        need(att['ios']['exe']==digest(exe),'archived executable')
        if build==225:
            need({pin['exe'] for pin in pins}=={digest(exe)},'225 input exe')
        info=subprocess.check_output(['xcrun','--sdk','iphoneos','otool','-l',str(exe)],text=True)
        lc=re.search(r'cmd LC_BUILD_VERSION\s+cmdsize \d+\s+platform (\S+)\s+minos (\S+)\s+sdk (\S+)',info)
        need(lc and lc.groups()==('2','17.0','27.3'),'LC_BUILD_VERSION mismatch')
        with exe.open('rb') as fd,mmap.mmap(fd.fileno(),0,access=mmap.ACCESS_READ) as blob:
            for (arm,lib),path in msl.items():
                raw=path.read_bytes()
                pos=blob.find(raw)
                need(pos!=-1,('embedded source',build,arm,lib))
                e=dict(build=build,arm=arm,period=SEASONS.index(lib),library=lib,id=SEASONS.index(lib)+2,
                    source=str(path),sha256=digest(path),exe_input=digest(exe),source_file_offset=pos,
                    host_sha=digest(hashes),scene_rs=digest(apple/'scene.rs'),pipeline_rs=digest(apple/'pipeline.rs'),
                    sdk=lc[3],minos=lc[2],platform='iphoneos',compile='new_library_with_source + CompileOptions::new()',
                    language_and_math='device defaults unrecorded',constants='None',blend='off',
                    attachments='BGRA8Unorm_sRGB / Depth32Float',vertex='facade_vs',
                    main_fs='facade_fs',main_scene_line=scene.count('\n',0,scene.rindex('e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });'))+1,
                    mirror_dry_fs='facade_fs',mirror_clip_fs='facade_clip_fs',mirror_scene_line=line(scene,'(&pipes.facade, &pipes.facade_mirror)'),
                    pso_provenance='source only',draw_id=None,pso_binary=None,air=None,machine_code=None)
                TABLE['sources'].append(e)
    for name in ['scene.rs','pipeline.rs','stages.rs']:
        TABLE['host_230_comparison'].append(dict(file=name,b225=digest(P225SRC/'graphics/src/apple'/name),b230=digest(W230/'graphics/src/apple'/name)))
    return sealed,{key:digest(path) for key,path in msl.items()}

def load_run(path,build,mode,arm,period,sources,sealed=None):
    data=path/'data'
    record=path/('record.json' if build==225 else 'complete.json')
    if sealed: digest(record,sealed[str(record)])
    marks=js(record)
    for rel,h in marks['hashes'].items():
        digest(path/rel,h)
    m=js(data/'nora219.json')
    lab=m['lab']
    lib=SEASONS[period]
    src=sources[arm,lib]
    log=read(path/'launch.log')
    spec=js(path/('spec.json' if build==225 else 'run.json'))
    args=['--quality','1','--duo',mode,'--run',m['run'],'--only-period',str(period),'--experiment219',arm]
    if mode=='nora-photos':args+=['--settle-photos225']
    need(spec['args']==args and spec['arm']==arm and spec['period']==period,('arguments',path))
    if build==221:
        need(spec['model']=='Arc07' and spec['lock']==digest(P221/'packages/dev221c/proof/valid.json') and
             marks['run']==spec['run']==m['run'] and spec['library_sha256']==src,('run lock',path))
    else:
        need(marks['sha']==src and marks['connection']=='localNetwork' and marks['arm']==arm and marks['mode']==mode,'run lock')
    need(m['build']==str(build) and m['mode']==mode and m['period']==period and m['quality']==1 and
        not m['interrupted'] and not m['recovery'] and m['model']=='iPhone19,4' and
        m['os']=='27.3' and m['gpu']=='Apple A20 Pro GPU',('meta',path))
    need('SkyArc selected aircraft=Arc07' in log and 'Duo aircraft=Arc07' in log and
        'SkyArc A1 Metal hardware RT • 5038538 triangles' in log and
        f"Duo done rows={m['rows']} interrupted=false" in log and
        f'{lib}={arm}:{src}' in log and 'rt=true rt_render=true requested=true active=true' in lab['rt'],('log',path))
    l=lab['libs'][lib]
    need(lab['actual']==lab['requested']==arm and not lab['partial'] and lab['content']=='9000037dfb342b05' and
        lab['resources']=='b7223c8befd5f07a' and l['id']==period+2 and l['loaded'] and
        l['origin']==arm and l['sha256']==src and not l['error'] and not l['note'],('library',path))
    for filename,crc in m['files_crc32'].items():
        file=data/filename
        need(f'{zlib.crc32(file.read_bytes()):08x}'==crc and 'data/'+filename in marks['hashes'],('crc',file))
    obs=[rows(data/f) for f in ('flight.csv','nora.csv','route218.csv')]
    need({len(x) for x in obs}=={m['rows']},('telemetry rows',path))
    if mode!='nora':need(m['rows']==690,('fixed count',path))
    stamps=defaultdict(dict)
    if mode=='nora-stages':
        for s in rows(data/'stages.csv'):
            i=int(s['repeat'])
            need(1<=i<=690 and s['stage'] not in stamps[i],('serial sample',path,i))
            stamps[i][s['stage']]=s
        need(len(stamps)==690,'missing stage frame')
    else:need(not (data/'stages.csv').exists(),'mixed capture')
    heat,power=(2,3) if build==221 else ((period if mode=='nora-photos' else 1),2)
    need((m['end_thermal'],m['end_battery_state'],m['end_low_power'])==(heat,power,0),'end heat')
    out=[]
    for i,(f,n,r) in enumerate(zip(*obs),1):
        tag=(path.name,i)
        need(n['id']==f['id'] and n['t']==f['t'] and r['serial']==n['serial']==str(i)
            and n['aircraft']=='Arc07' and f['period']==str(period),('identity',tag))
        need((f['quality'],f['rt'],f['fx'],f['w'],f['h'],f['out_w'],f['out_h'],f['status'],
            f['weather'],f['interrupted'],f['low_power'],f['mist_test'],f['full_mirror'])==
             ('1','1','1','1536','1081','2853','2007','4','0','0','0','0','0'),('settings',tag))
        need(f['thermal']==str(heat) and n['battery_state']==str(power),('heat/power',tag))
        need(r['requested']==r['actual']==r['library_origin']==r['arm']==arm and
            r['library_sha256']==src and r['library']==str(2+period) and r['resources']==lab['resources'],('route',tag))
        need(r['planar']==n['planar'] and r['uploads']==n['uploads'] and r['charged']==n['charged_bytes'] and
            r['hidden_sea']=='0',('planar/uploads',tag))
        t=tick(f['t'])
        gs,ge,pres,sub=map(tick,(f['gpu_start_s'],f['gpu_end_s'],f['present_s'],n['submit_s']))
        need(0<sub<=gs<ge and (not out or t>out[-1]['t']) and n['present_seen']=='1',('clock',tag))
        if mode=='nora' and t>=0:
            need(n['displayed']=='1' and pres>=ge and pres>out[-1]['present'],('display',tag))
        if mode!='nora':
            need(abs(t/CLOCK-(i-61)/30)<0.00001,('fixed tick',tag))
        pose=tuple(f[k] for k in 'id period t x y z speed mach bank yaw pitch rt fx w h out_w out_h quality weather'.split())+tuple(n[k] for k in 'cx cy cz agl gear aircraft throttle planar'.split())
        q=dict(arm=arm,serial=i,t=t,pose=pose,gpu=ge-gs,start=gs,end=ge,present=pres,shot=int(n['shot']),
            uploads=int(n['uploads']),charged=int(n['charged_bytes']),pending=int(f['streaming']),planar=int(n['planar']))
        if stamps:
            stages=stamps[i]
            need('Survey and flight' in stages and ('Planar reflection' in stages)==bool(q['planar']) and
                 all(v['id']==f['id'] for v in stages.values()),('stage identity',tag))
            for key,label in [('main','Survey and flight'),('mirror','Planar reflection')]:
                if label not in stages:continue
                for c in 'vf':
                    for field in ('','_start'):
                        y=Decimal(stages[label][c+field+'_ms'])*MS
                        need(y.is_finite() and y>=0 and int(y)==y,('stage timestamp',tag))
                        q[key+'_'+c+field]=int(y)
            if 'mirror_f' in q:
                a,b=q['main_v_start'],q['mirror_f_start']
                q['main_v_mirror_f_overlap']=max(0,min(a+q['main_v'],b+q['mirror_f'])-max(a,b))
        out.append(q)
    shots=[r['serial'] for r in out if r['shot']]
    need(shots==([211,325,490,565,610] if mode=='nora-photos' else []),'mixed shots')
    TABLE['runs'].append(dict(build=build,group=path.parent.name,folder=path.name,run=m['run'],arm=arm,
        period=period,mode=mode,model='Arc07',product=m['model'],os=m['os'],gpu=m['gpu'],heat=heat,power=power,
        quality=1,internal='1536x1081',output='2853x2007',fx=1,rt=1,rt_triangles=5038538,library=lib,id=period+2,
        source_sha=src,resource=lab['resources'],content=lab['content'],receipt=digest(record),flight_sha=digest(data/'flight.csv'),
        route_sha=digest(data/'route218.csv'),nora_sha=digest(data/'nora.csv'),stages_sha=digest(data/'stages.csv') if stamps else None,
        rows=len(out),shots=len(shots),upload_count=sum(z['uploads'] for z in out),charged=sum(z['charged'] for z in out),
        planar_frames=sum(z['planar'] for z in out),path=str(path)))
    return out

def win(x,k):
    lo,hi=WINS[k]
    return lo*10**6<=x['t']<hi*10**6
def match(sets,require_uploads=False):
    need(len(set(map(len,sets)))==1,'count mismatch')
    for x in zip(*sets):
        need(len({r['pose'] for r in x})==1,'different pose')
        if require_uploads:
            need(len({(r['uploads'],r['charged'],r['pending'],r['shot']) for r in x})==1,'different stream')
def metrics_valid(samples,key):
    return [x for x in samples if all(key in v for v in x)]
def zero(r):return (r['uploads'],r['charged'],r['pending'])==(0,0,0)
def signed(v,order):
    return (v[0]+v[3]-v[1]-v[2])*(1 if order=='ABBA' else -1)/2
def paired(v,order):
    s=1 if order=='ABBA' else -1
    return [s*(v[0]-v[1]),s*(v[3]-v[2])]
def noise(v):
    return max(abs(v[0]-v[3]),abs(v[1]-v[2]),abs(signed(v,'ABBA')))

def stage_replay(sources):
    image=P221/'images/b221'
    master=js(image/'stage1/audit.json')
    for group,(base,exp) in CONTRAST.items():
        folder=P221/'frames/b221/images'/group
        auditdir=image/(group+('-diagnostic' if group=='fStageNoise' else '-diag2'))
        digest(auditdir/'audit.json',master['inputs'][group])
        audit=js(auditdir/'audit.json')
        for f,h in audit['evidence'].items():digest(P221/f,h)
        for f,h in audit['results'].items():digest(auditdir/f,h)
        ref=rows(auditdir/'windows.csv')
        by_pose={(int(r['period']),int(r['i'])):r for r in rows(auditdir/'pairs.csv')}
        need(len(by_pose)==1260,'missing archived pairing')
        for period in range(2):
            paths=sorted(folder.glob(f'*-d{period}q1'))
            order='ABBA' if bool(period)^(group=='fStageMirror') else 'BAAB'
            arms=[base if a=='A' else exp for a in order]
            need(len(paths)==4 and [p.name.split('-')[1] for p in paths]==arms,('order',group,period))
            series=[load_run(p,221,'nora-stages',a,period,sources) for p,a in zip(paths,arms)]
            match(series)
            poses=list(zip(*series))[60:]
            for i,x in enumerate(poses):
                u=by_pose[period,i]
                need(int(x[0]['serial'])==i+61 and tick(u['time'])==x[0]['t'] and u['order']==order,'position drift')
                for key in METRICS[:-1]:
                    if not all(key in v for v in x):
                        need(not u[key],'archived sample missing'); continue
                    val=signed([v[key] for v in x],order)
                    need(abs(ms(val)-float(u[key]))<1e-7,('raw vs stored',group,i,key,val,u[key]))
                need(str(all(zero(r) for r in x))==u['quiet'],'upload status')
                if any(win(x[0],k) for k in ('old','east','away')):
                    TABLE['stage_samples'].append(dict(group=group,period=period,order='|'.join(arms),serial=x[0]['serial'],t=x[0]['t']/CLOCK,
                        all_quiet=all(zero(r) for r in x),
                        **{key+'_delta_ms':ms(signed([v[key] for v in x],order)) if all(key in v for v in x) else None for key in METRICS}))
            for k in WINS:
                group_win=[x for x in poses if win(x[0],k)]
                if k=='pre_dome':need(all(v['uploads']==0 and v['charged']==0 for x in group_win for v in x),'pre-dome uploads')
                for stratum,sample in (('all',group_win),('quiet',[x for x in group_win if all(zero(v) for v in x)]),
                        ('upload_match',[x for x in group_win if len({(v['uploads'],v['charged'],v['pending']) for v in x})==1])):
                    check=[r for r in ref if int(r['period'])==period and r['window']==('all' if k=='formal' else k) and r['stratum']==stratum]
                    if k!='pre_dome':
                        need(len(check)==1 and int(check[0]['n'])==len(sample),('n mismatch',group,k,period,stratum,len(sample)))
                    for key in METRICS:
                        matched=metrics_valid(sample,key)
                        if not matched: continue
                        all4=[[v[key] for v in x] for x in matched]
                        diffs=[signed(v,order) for v in all4]
                        pairs=[paired(v,order) for v in all4]
                        vals=[MED(a) for a in zip(*all4)]
                        if check and key!=METRICS[-1]:
                            need(abs(ms(MED(diffs))-float(check[0][key+'_delta_ms']))<=0.00000051,('window mismatch',group,k,period,stratum,key))
                        TABLE['stage_windows'].append(dict(group=group,period=period,arms='|'.join(arms),order=order,
                            contrast=base+'-'+exp,window=k,stratum=stratum,metric=key,n=len(matched),poses=len(group_win),
                            delta_pose_median_ms=ms(MED(diffs)),positive_poses=sum(z>0 for z in diffs),negative_poses=sum(z<0 for z in diffs),
                            pair1_pose_median_ms=ms(MED([p[0] for p in pairs])),pair2_pose_median_ms=ms(MED([p[1] for p in pairs])),
                            **{f'run{i+1}_median_ms':ms(v) for i,v in enumerate(vals)},
                            delta_run_medians_ms=ms(signed(vals,order)),a4_spread_ms=ms(noise(vals)) if group=='fStageNoise' else None,
                            positive_run_values=sum(y>0 for a in all4 for y in a)))
    unique={r['run'] for r in TABLE['runs'] if r['build']==221}
    need(len(unique)==40,'stage run identity')
    print('221: 40 runs, 27,600 frames, 6,300 paired formal poses. Checked supplied windows and per-pose telemetry.',flush=True)

def fixed_replay(sources,sealed):
    names=(('r1-A','r1-FS','r2-F'),('r2-dusk-A','r2-dusk-FS','r2-dusk-F'))
    ref={u['name']:u for u in rows(D227/'fixed.csv')}
    for period,group in enumerate(names):
        paths=[T/'runs'/name for name in group]
        runs=[load_run(p,225,'nora-photos',arm,period,sources,sealed) for p,arm in zip(paths,ARMS)]
        match(runs,True)
        tiles=[[s for s in read(p/'launch.log').splitlines() if s.startswith('S07Tiles shot=')] for p in paths]
        need(len(tiles[0])==5 and tiles[0]==tiles[1]==tiles[2] and all('settled=true pending=false' in s for s in tiles[0]),'tiles')
        for j,serial in enumerate((211,325,490,565,610),1):
            file=f'Nora-{j:02}.png'
            same={digest(p/'data'/file) for p in paths}
            need(len(same)==1,'snapshot mismatch')
            TABLE['fixed_checks'].append(dict(period=period,file=file,serial=serial,t=runs[0][serial-1]['t']/CLOCK,
                shared_sha256=same.pop(),shared_active_set_sha=sha(tiles[0][j-1].encode()),arms='A|FS|F'))
        pairs=[x for x in zip(*runs) if x[0]['t']>=0 and not x[0]['shot']]
        need(len(pairs)==625,'formal positions')
        for x in pairs:
            TABLE['fixed_samples'].append(dict(period=period,serial=x[0]['serial'],t=x[0]['t']/CLOCK,
                uploads=x[0]['uploads'],charged=x[0]['charged'],pending=x[0]['pending'],planar=x[0]['planar'],
                **{v['arm']+'_ms':ms(v['gpu']) for v in x}))
        for k in WINS:
            sample=[x for x in pairs if win(x[0],k)]
            if k=='pre_dome':need(all(x[0]['uploads']==0 and x[0]['charged']==0 for x in sample),'pre-dome uploads')
            v=[MED([z['gpu'] for z in r]) for r in zip(*sample)]
            if k in ('old','dome','east','formal'):
                key={'old':'town','formal':'gpu'}.get(k,k)
                for i,name in enumerate(group):
                    need(abs(ms(v[i])-float(ref[name][key]))<1e-7 and ref[name]['flight_sha']==digest(paths[i]/'data/flight.csv'),'fixed mismatch')
            for a,b in ((0,1),(1,2),(0,2)):
                d=[x[a]['gpu']-x[b]['gpu'] for x in sample]
                TABLE['fixed_windows'].append(dict(period=period,window=k,n=len(sample),contrast=ARMS[a]+'-'+ARMS[b],
                    **{arm+'_median_ms':ms(v[j]) for j,arm in enumerate(ARMS)},delta_medians_ms=ms(v[a]-v[b]),
                    delta_pose_median_ms=ms(MED(d)),positive_poses=sum(q>0 for q in d),negative_poses=sum(q<0 for q in d),
                    uploads=sum(x[0]['uploads'] for x in sample),charged=sum(x[0]['charged'] for x in sample),
                    pending_frames=sum(x[0]['pending'] for x in sample),planar_frames=sum(x[0]['planar'] for x in sample)))
    print('225 (227 folder): fixed photo mode, 4,140 frames, ten equal A/FS/F PNG triplets, five excluded readback frames per run.',flush=True)

def qt(values,fraction):
    v=sorted(values)
    s=(len(v)-1)*fraction
    k=int(s)
    return v[k]+(v[min(k+1,len(v)-1)]-v[k])*(s-k)
def run_stats(x):
    display=[r['present'] for r in x]
    dt=[b-a for a,b in zip(display,display[1:])]
    need(dt and min(dt)>0,'display clock')
    eligible=[bisect.bisect_right(display,t+CLOCK)-i-1 for i,t in enumerate(display) if t+CLOCK<=display[-1]]
    return dict(frames=len(x),intervals=len(dt),fps=len(dt)*CLOCK/(display[-1]-display[0]),
        p95_ms=ms(qt(dt,.95)),p99_ms=ms(qt(dt,.99)),worst=min(eligible) if eligible else None,
        longest_ms=ms(max(dt)),gpu_median_ms=ms(MED([v['gpu'] for v in x])),
        overlap_adjacent=sum(a['end']>b['start'] for a,b in zip(x,x[1:])),
        uploads=sum(r['uploads'] for r in x),charged_bytes=sum(r['charged'] for r in x),
        pending_frames=sum(r['pending'] for r in x),planar_frames=sum(r['planar'] for r in x))
def timing_replay(sources,sealed):
    names=['r3-1A','r3-2F','r3-3F','r3-4A']
    refs={(r['name'],int(r['cut_ms'])):r for r in rows(D227/'windows.csv')}
    paths=[T/'runs'/name for name in names]
    runs=[load_run(p,225,'nora',a,0,sources,sealed) for p,a in zip(paths,'AFFA')]
    for name,s in zip(names,runs):
        need(s[0]['t']==-2*CLOCK and 20.8*CLOCK<=s[-1]['t']<21*CLOCK,'short timed run')
        for k in ['old','pre_dome','dome','east','away','formal','cut500','cut1000','cut2000']:
            cut=int(k[3:]) if k.startswith('cut') else None
            sample=[v for v in s if (win(v,k) if cut is None else cut*MS<=v['t']<21*CLOCK)]
            out=run_stats(sample)
            if k=='pre_dome':need(out['uploads']==out['charged_bytes']==0,'early uploads')
            if k=='old':
                need(abs(out['gpu_median_ms']-float(refs[name,0]['town_gpu']))<1e-7 and
                     abs(out['fps']-float(refs[name,0]['town_fps']))<1e-7,'old-town benchmark')
            if k=='formal' or cut:
                ref=refs[name,cut or 0]
                for key in ('frames','intervals','fps','p95_ms','p99_ms','longest_ms','worst','uploads','charged_bytes','gpu_median_ms'):
                    need(abs(out[key]-float(ref['gpu_p50_ms' if key=='gpu_median_ms' else key]))<1e-7,('benchmark',name,k,key))
            TABLE['timing_windows'].append(dict(name=name,arm=name[-1],window=k,**out))
    # Fixed, 100 ms route grid. The 30 ms first bin in old is retained and flagged explicitly.
    for k in ['old','pre_dome','dome','east','away']:
        start,end=WINS[k]
        for j in range(start//10*10,end,10):
            lo=max(j,start)*10**6; hi=min(j+10,end)*10**6
            groups=[[r for r in s if lo<=r['t']<hi] for s in runs]
            vals=[MED([r['gpu'] for r in g]) if g else None for g in groups]
            good=all(v is not None for v in vals)
            TABLE['timing_bins'].append(dict(window=k,start=lo/CLOCK,end=hi/CLOCK,bin_ms=(hi-lo)//MS,
                **{f'n{i+1}':len(g) for i,g in enumerate(groups)},**{f'ms{i+1}':ms(v) for i,v in enumerate(vals)},
                a_minus_f_ms=ms(signed(vals,'ABBA')) if good else None,
                pair1_ms=ms(vals[0]-vals[1]) if good else None,pair2_ms=ms(vals[3]-vals[2]) if good else None,
                upload_equivalent=len({(sum(z['uploads'] for z in g),sum(z['charged'] for z in g)) for g in groups})==1 if good else None,
                all_quiet=all(zero(z) for g in groups for z in g) if good else None))
    print('225 (227 folder): 4 no-readback flights. All 16 published cuts agree on display windows, tails, uploads and GPU medians.',flush=True)
def flush(out):
    for file,records in TABLE.items():
        with (out/(file+'.csv')).open('x',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(records[0]),lineterminator='\n')
            writer.writeheader(); writer.writerows(records)
    (out/'archive.sha256').write_text(''.join(f'{SHA[p]}  {p}\n' for p in sorted(SHA)))
    (out/'checks.json').write_text(json.dumps(dict(archive_records=len(SHA),source=sha(Path(__file__).read_bytes()),
        csv_rows={n:len(v) for n,v in TABLE.items()},
        hashes={p.name:sha(p.read_bytes()) for p in sorted(out.iterdir())}),indent=2)+'\n')
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('output',nargs='?',default='result')
    args=ap.parse_args()
    out=ROOT/args.output
    need(out.resolve().parent==ROOT and not out.exists(),'use a fresh subdirectory of this job')
    (ROOT/'tmp').mkdir(exist_ok=True)
    os.environ.update(TMPDIR=str(ROOT/'tmp'),XCRUN_NO_CACHE='1',CLANG_MODULE_CACHE_PATH=str(ROOT/'tmp/clang'))
    sealed,sources=check_sources()
    stage_replay(sources)
    fixed_replay(sources,sealed)
    timing_replay(sources,sealed)
    need(len(TABLE['runs'])==len(set(r['run'] for r in TABLE['runs']))==50,'duplicate runs')
    out.mkdir()
    flush(out)
    print('Finished',out,'/',len(SHA),'inputs')
if __name__=='__main__':main()
