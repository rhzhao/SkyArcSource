if __name__=='__main__':
    from DUO218.priority import preflight
    preflight()
"""Continuous Nora instrumented lab, separate process and cache lifetime per pass."""
from pathlib import Path
import csv,os,sys,subprocess,time,fcntl,json,re
from run import ROOT,D,T,digest
def trial(spec):
    key,period,q,mode,tag=spec.split(':')
    assert period in ('1','0','2','3') and q in ('1','2')
    assert mode in ('photo','stages','time','dark','strip','stream')
    assert re.fullmatch(r'\w+',key) and re.fullmatch(r'\w+',tag)
    path=D/'nora'/'-'.join([key,period,q,mode,tag])
    path.mkdir()
    src=D/'proof'/dict(A='AA',B='M03stable',SEA='AA').get(key,key)
    exe=ROOT/os.environ.get('EXE','replay' if ROOT != D else 'replay2')
    env={k:v for k,v in os.environ.items() if not k.startswith(('SKYARC_','NORA_'))}
    env.update(SKYARC_MOBILE_BUDGET='1',TMPDIR=str(T),NORA_SRC=str(src),NORA_OUT=str(path),NORA_PERIOD=period,NORA_MODE=mode,NORA_QUALITY=q,NORA_SEA=str(int(key in ('B','SEA') or os.environ.get('USE_SEA')=='1')))
    if key.startswith('MixCBD') and mode in ('strip','photo'):
        assert exe.name=='replay6';env['NORA_MASK']='1'
    if mode in ('stream','stages'):env['SKYARC_STREAM211']=str(path/'stream.csv')
    if mode=='stages':env['SKYARC_STAGE_TIMES']='1'
    track=D/'lab/graphics/src/apple/route/nora.rs'
    import options
    options.options(env,path)
    meta=dict(aircraft='Arc07' if ROOT!=D else 'Arc49',spec=spec,sea=env['NORA_SEA'],exe_name=exe.name,options={k:v for k,v in env.items() if k.startswith(('SKYARC_', 'MAC_FULL','DEPTH05','HILL08','Q03_', 'OCC', 'G02_','SUN_','OCC_', 'DYN_', 'TILE_','TILE04_', 'O04_', 'SS07', 'HILL_', 'DIAG_'))},started=time.time(),route=digest(track),exe=digest(exe),libs={p.name:digest(p) for p in src.glob('*.metal')})
    (path/'run.json').write_text(json.dumps(meta,indent=2))
    print('start',spec,flush=True)
    with (path/'log').open('w') as f:
        subprocess.run([exe,'apple::review::nora217','--ignored','--nocapture','--exact','--test-threads=1'],cwd=D/'lab/graphics',env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
    rows=list(csv.DictReader((path/'raw.csv').open()))
    assert [int(r['frame']) for r in rows]==list(range(-60,630))
    assert all(r['period']==period and r['quality']==q and r['gear']=='0' for r in rows)
    if mode in ('photo','dark','strip'):assert all((path/f'{n:02}.png').is_file() for n in range(1,5))
    options.require(env,path)
    (path/'ok').write_text(str(time.time()))
    print('ok',spec,flush=True)

if __name__=='__main__':
    for spec in sys.argv[1:]:trial(spec)
