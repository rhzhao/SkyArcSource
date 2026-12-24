from pathlib import Path
import os,sys,runpy,subprocess,csv,datetime,json,time,fcntl,hashlib,shutil,secrets,re
d=Path(os.environ['D']);root=Path(os.environ['W'])/'platform/Apple'
helper=runpy.run_path(str(root/'install-duo.py'))
def read():
    dev,_=helper['duo']()
    return dev,int(helper['device_build'](dev))
def now():return datetime.datetime.now().isoformat(timespec='seconds')
def run(version,installed,q,mode,label='run1',period=None):
    if period is not None:period=int(period)
    kind={1:'balanced',2:'native'}[q]
    print(now(),version,kind,mode,label,flush=True)
    dev,ver=read()
    assert ver==installed,(ver,installed)
    src=(root/'duo-flight.py').read_text()
    changes=[("'--quality', '1',",f"'--quality', '{q}',"),("if any(r[k] != '1' for k in ('quality', 'rt', 'fx'))",f"if (r['quality'],r['rt'],r['fx']) != ('{q}','1','{2-q}')"),('time.monotonic() + 700','time.monotonic() + 1100')]
    if label in ('full','full2'):
        assert version==159 and q==2
        changes.append(("'--duo', opts.mode, '--run', run]","'--duo', opts.mode, '--run', run, '--match-full']"))
    if version==159:
        changes.append(("for stage in ['Survey and flight', 'Composite']:", "for stage in ['coast', 'final AA']:"))
    for a,b in changes:assert src.count(a)==1,a;src=src.replace(a,b)
    t={'__file__':str(root/'duo-flight.py'),'__name__':'capturetools'};exec(compile(src,'catch','exec'),t)
    if version!=192:
        # derive the legacy label in the desktop summary. Device rows retain the original slot code.
        base=t['runpy'].run_path
        def run_legacy(name):
            m=base(name)
            if Path(name).name=='duo-results.py':m['PERIODS'][2]='落日'
            return m
        from types import SimpleNamespace
        t['runpy']=SimpleNamespace(run_path=run_legacy)
    ids=t['expected'](mode,period)
    p=d/'raw'/str(version)/kind/label/mode
    p.mkdir(parents=True,exist_ok=False)
    slug=f'cmp-{version}-q{q}-{mode}-{secrets.token_hex(5)}'
    meta=dict(source_build=version,build=ver,mode=mode,quality=q,ids=ids,run=slug,mist_test=None,full_mirror=False,started=now(),period=period)
    (p/'run.json').write_text(json.dumps(meta))
    args=t['argparse'].Namespace(mode=mode,full_mirror=False,mist_test=None,period=period,shot=None)
    t['record'](dev,p,slug,args)
    data=p/'data'
    n=t['validate'](data,mode,ids)
    rows=list(csv.DictReader((data/'flight.csv').open()))
    if mode in ('photos','stages'):
        assert not any(int(r['streaming']) for r in rows), 'unsettled terrain'
        assert 'Duo static tiles still pending' not in (p/'launch.log').read_text(errors='replace')
    sizes=set(tuple(int(r[k]) for k in ('w','h','out_w','out_h')) for r in rows)
    print('actual',sizes,'thermal',sorted(set(r['thermal'] for r in rows)),'streaming',sum(int(r['streaming']) for r in rows))
    assert len(sizes)==1 and all(((w,h)==(a,b))==(q==2) for w,h,a,b in sizes)
    if label in ('full','full2'):
        assert sizes=={(2853,2007,2853,2007)}
    if version==159 and mode=='photos':
        cold=sorted(x.stem for x in (data/'warmup').glob('*.png'))
        assert cold==[i for i in ids if (int(i)-1)%14==0],cold
    if mode=='photos':
        out=d/'shots'/str(version)/kind/label
        out.mkdir(parents=True,exist_ok=False)
        for i in ids:(out/(i+'.png')).symlink_to(data/(i+'.png'))
    info=dict(**meta,done=now(),samples=n,resolution=list(sizes)[0],sha256=hashlib.sha256((data/'flight.csv').read_bytes()).hexdigest())
    (p/'valid.json').write_text(json.dumps(info,indent=2))
    print(now(),'PASSED',version,kind,mode,n,flush=True)
if __name__=='__main__':
    with (d/'ops/device.lock').open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        version,installed=map(int,sys.argv[1:3])
        for arg in sys.argv[3:]:
            q,m,*params=arg.split('-')
            run(version,installed,int(q),m,*params)
