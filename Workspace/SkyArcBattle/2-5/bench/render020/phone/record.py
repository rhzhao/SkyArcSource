"""Capture a preinstalled lab build after explicit consent, or validate offline. No installation."""
from pathlib import Path
import argparse, csv, datetime, json, secrets, os, subprocess, time, re, runpy, sys

def capture(args):
    lab=Path(__file__).resolve().parents[3]/'platform/Apple'
    tool=runpy.run_path(str(lab/'install-duo.py'))
    shots=args.shots.split(',')
    assert all(1<=int(s)<=56 and len(s)==2 for s in shots)
    assert args.arms and all(c in 'ADZBNTVRWUIOPFXSK78CGHJLMEQY' for c in args.arms)
    assert args.mode=='photos' or len(set(args.arms))==len(args.arms) and args.series==1
    if args.mode=='city' and len(shots)==1:assert shots[0] in '06 07 20 21 34 35 48 49'.split()
    device, _ = tool['duo']()
    if tool['device_build'](device) != str(args.build):
        raise RuntimeError(f'Diagnosis requires {args.build}')
    path=args.dest.resolve()
    path.mkdir(parents=True,exist_ok=False)
    run=f'lab-{args.build}-'+datetime.datetime.now().strftime('%m%d-%H%M%S-')+secrets.token_hex(4)
    fields=dict(build=args.build,burst=args.burst,reverse=args.reverse,run=run,ids=shots,arms=args.arms,mode=args.mode,samples=args.samples,seconds=args.seconds,series=args.series,entry=args.entry,far_leg=args.far_leg)
    (path/'run.json').write_text(json.dumps(fields,indent=2))
    bundle='org.skyarc.flightlab'
    cmd=['xcrun','devicectl','device','process','launch','--device',device,'--terminate-existing','--console','--timeout','1600',bundle,'--','--quality','1','--duo',('stages' if args.mode=='sweep' else args.mode),'--run',run,'--shots',args.shots,'--isolate',args.arms,'--seconds',str(args.seconds),'--samples',str(args.samples),'--series',str(args.series)]
    if args.mode=='entry':
        assert args.arms in ('A','D')
        cmd[cmd.index('--duo')+1]='timing'
        cmd[cmd.index('--isolate'):]=['--entrance',args.entry,'--flight-arm',args.arms,'--far-leg',str(args.far_leg)]
    elif args.mode in ('city','sweep'):
        assert len(args.arms)==1
        cmd[cmd.index('--shots'):]=['--flight-arm',args.arms]
        if args.mode=='sweep':cmd+=['--moving-counters','1']
        if args.burst:cmd+=['--burst']
        if len(shots)==1: cmd+=['--only-shot',str(int(shots[0]))]
    elif args.reverse:cmd += ['--reverse','1']
    if args.mode=='flight':
        assert 2.3<=args.seconds<=3.8
        assert set(shots)<={f'{n:02}' for n in range(1,57) if (n-1)%14 in (0,2,5,6,7,8,9,10,11,12,13)}
        cmd[cmd.index('--duo')+1]='timing'
        cmd+=['--traverse','1']
    print('Start',fields,flush=True)
    log=path/'launch.log'
    with log.open('xb') as f:
        proc=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT)
        try:
            finish=time.monotonic()+min(1300,min(1797610380,int(os.environ["STOP_AT"]))-time.time()-60)
            offset=0
            while time.monotonic()<finish:
                lines=log.read_text(errors='replace').splitlines()
                for line in lines[offset:]:
                    if line.startswith(('ISO ','Duo ','Metal ','SkyArc ')):print(line,flush=True)
                offset=len(lines)
                if any(re.fullmatch('Duo done rows=[0-9]+ interrupted=false',s) for s in lines): break
                if any(s.startswith(('A1 scene error','Duo done','Duo save error','Duo photo error','Duo counters:', 'Metal submission error','SkyArc A1 RT OFF')) or ' thermal=3' in s for s in lines):
                    raise RuntimeError(f'interruption, thermal limit or renderer error in {path.name}')
                if proc.poll() is not None:raise RuntimeError('Launch or console failed: '+str(path.name))
                time.sleep(.65)
            else: raise TimeoutError(path)
            subprocess.run(['xcrun','devicectl','device','copy','from','--device',device,'--domain-type','appDataContainer','--domain-identifier',bundle,'--source','Documents/SkyTrials/'+run,'--destination',str(path/'data'),'--timeout','400'],check=True)
        finally:
            if proc.poll() is None:proc.terminate();proc.wait(timeout=15)
    validate(path)

def validate(path):
    run=json.loads((path/'run.json').read_text())
    if run['build'] not in (191,):
        raise ValueError("Unsupported lab build")
    if not run['arms'] or any(x not in 'ADZBNTVRWUIOPFXSK78CGHJLMEQY' for x in run['arms']):
        raise ValueError("Unknown test arm")
    if not __debug__:
        raise RuntimeError("Do not disable validation assertions")
    ids=run['ids']
    mode=run['mode']
    steps=[(i,x,v,str(slot),'0') for i in ids for x in run['arms'] for slot,v in enumerate(x+'AA'+x if run['reverse'] else 'A'+x+x+'A')]
    if mode=='photos':steps=[(i,x,x,str(slot),str(k)) for i in ids for slot,x in enumerate(run['arms']) for k in range(run['series'])]
    data=path/'data'
    rows=list(csv.DictReader((data/'flight.csv').open()))
    if mode=='entry':
        assert 'Apple A20 Pro GPU' in (path/'launch.log').read_text(errors='replace')
        assert len(list(csv.DictReader((data/'entrance.csv').open())))==len(ids)
        assert rows and all(r['entry']==run['entry'] and r['variant']==run['arms'] and r['status']=='4' and r['interrupted']=='0' and r['rt']==r['quality']==r['fx']=='1' for r in rows)
        assert all(r['id']==ids[int(r['entry_seq'])] for r in rows)
        print('Validated entry',len(rows),ids)
        return
    if mode=='sweep':
        assert len(ids)==1 and all(r['variant']==run['arms'] and r['id']==ids[0] and r['status']=='4' and r['interrupted']=='0' and r['rt']=='1' and r['fx']=='1' and r['quality']=='1' and (r['w'],r['h'],r['out_w'],r['out_h'])==('1536','1081','2853','2007') for r in rows)
        counters=list(csv.DictReader((data/'stages.csv').open()))
        assert {int(q['repeat']) for q in counters if q['stage']=='Survey and flight'}==set(range(1,len(rows)))
        print('Validated sweep',len(rows),len(counters))
        return
    if mode=='city':
        assert all(r['variant']==run['arms'] for r in rows)
        lab=Path(__file__).resolve().parents[3]/'platform/Apple'
        with (data/'flight.csv').open() as f:
            src=csv.DictReader(f)
            with (data/'numeric.csv').open('w',newline='') as out:
                w=csv.DictWriter(out,fieldnames=[k for k in src.fieldnames if k not in ('variant','block')],extrasaction='ignore')
                w.writeheader()
                w.writerows(src)
        assert list(dict.fromkeys(r['id'] for r in rows)) == run['ids']
        assert all([int(r[k]) for k in ['quality','rt','fx','w','h','out_w','out_h','low_power','interrupted','mist_test','full_mirror','status']]==[1,1,1,1536,1081,2853,2007,0,0,0,0,4] for r in rows)
        stamps=[float(r['present_s']) for r in rows if float(r['t'])>=0]
        assert stamps[0]>0 and all(a<b for a,b in zip(stamps,stamps[1:]))
        results=runpy.run_path(str(lab/'duo-results.py'))['reduce_run'](data/'numeric.csv')
        assert all(r['missing']==r['bad_gpu']==0 for r in results)
        return
    seen=[]
    for r in rows:
        idx=int(r['step'])
        if not seen or seen[-1]!=idx:seen.append(idx)
        assert tuple(r[k] for k in ('id','block','variant','slot','pose'))==steps[idx]
        assert int(r['period'])==(int(r['id'])-1)//14
        if mode=='flight':
            assert abs(float(r['t']) - float(r['segment_s']) + run['seconds']*.5 - {'01':5.,'08':2.2,'09':2.5,'10':2.,'03':3.5,'14':7.85,'06':2.,'07':3.6,'11':2.4,'12':2.3,'13':2.5}[f"{(int(r['id'])-1)%14+1:02}"])<.0001
            assert r['streaming'] in ('0','1')
        expected_stream=int(r['streaming']) if mode=='flight' else 0
        assert [int(r[k]) for k in ['quality','rt','fx','w','h','out_w','out_h','low_power','streaming','interrupted','mist_test','full_mirror','status']]==[1,1,1,1536,1081,2853,2007,0,expected_stream,0,0,0,4],r
        assert float(r['gpu_end_s'])>float(r['gpu_start_s'])>0
    assert 'Apple A20 Pro GPU' in (path/'launch.log').read_text(errors='replace')
    assert seen==list(range(len(steps)))
    if mode in ('timing','flight'):
        times=[]
        for r in rows:
            stamp=float(r['present_s'])
            if not times and stamp==0 and r['step']=='0' and float(r['segment_s'])<(.45 if mode=='timing' else 1.0):
                continue
            times.append(stamp)
        assert times[0]>0 and all(x<y for x,y in zip(times,times[1:]))
    if mode=='stages':
        assert len(rows)==len(steps)*run['samples']
        keys={(int(r['id']),int(r['repeat']),r['stage']) for r in csv.DictReader((data/'stages.csv').open())}
        missing=[(i,k,s) for i in seen for k in range(1,run['samples']) for s in ['Survey and flight','Composite'] if (i,k,s) not in keys]
        if missing:print('Missing stage counters',len(missing),missing[:4])
    if mode=='photos':
        assert len(rows)==len(steps)==len(list(data.glob('*.png')))
        for i,_,v,slot,k in steps:
            with (data/f'{i}-{int(slot):02d}-{v}-{int(k):02d}.png').open('rb') as f:head=f.read(24)
            assert head[:8]==b'\x89PNG\r\n\x1a\n' and int.from_bytes(head[16:20],'big')==2853 and int.from_bytes(head[20:24],'big')==2007
    print('Validated',path.name,len(rows),'rows,',len(seen),'steps')
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('mode',choices=['entry','timing','stages','photos','city','sweep','flight','validate'])
    ap.add_argument('dest',type=Path)
    ap.add_argument('--build', type=int, choices=(191,))
    ap.add_argument('--authorized', action='store_true', help='Current device test has explicit authorization')
    ap.add_argument('--shots',default='06,07,21,35,41,49')
    ap.add_argument('--arms',required=False,default='A')
    ap.add_argument('--series',default=1,type=int)
    ap.add_argument('--samples',default=11,type=int)
    ap.add_argument('--seconds',default=2.15,type=float)
    ap.add_argument('--reverse',action='store_true')
    ap.add_argument('--burst',action='store_true')
    ap.add_argument('--entry',choices=('A','B','C'),default='A')
    ap.add_argument('--far-leg',type=int,default=9)
    args=ap.parse_args()
    if args.mode!='validate':
        if not time.time() < min(int(os.environ['STOP_AT']),1797610380) - 100:
            ap.error('Outside this run')
        ids=[int(i) for i in args.shots.split(',')]
        assert all(29<=i<=42 for i in ids) or not set(args.arms)&set('BF')
        assert all(43<=i<=56 for i in ids) or not set(args.arms)&set('NXO')
        assert 0<=args.far_leg<=13 and 1<=args.series<=61
    if set('D78TPSK') & set(args.arms) and args.mode!='validate':
        assert all(int(i)<=28 for i in args.shots.split(',')) and args.mode not in ('city','sweep')
    if args.mode == 'validate':
        validate(args.dest)
    else:
        if not __debug__ or not args.authorized or args.build is None:
            ap.error('Capture requires a matching --build, --authorized and active validation')
        if args.mode == 'sweep' and ',' in args.shots:
            ap.error('Moving counters require one --shots ID')
        if args.burst and args.mode not in ('city', 'sweep'):
            ap.error('Burst only applies to moving flights')
        if args.burst:
            ap.error('No stream burst experiment in 186/187')
        if args.mode == 'city' and (',' in args.shots):
            args.shots = '06,07,20,21,34,35,48,49'
        if args.mode in ('sweep', 'city') and len(args.arms) != 1:
            ap.error('Select one moving-flight arm')
        if Path('/Volumes/SkyArcStorage/Diagnostics') not in args.dest.resolve().parents:
            ap.error('Capture destination must be in Diagnostics')
        capture(args)
