"""Arc07 trials, A, F and the pinned candidates only."""
from common import *
import phone, zlib
P=Path(__file__).resolve().parent
H=Path(os.environ['H'])
import provenance as prov
def verify(out):
    return prov.verify_build(prov.current(),out)
def certified(build):
    snap=prov.snap(build)
    a=load(snap/'audit.json')
    expected=load(P/'device'/f'installed-{build}.json')
    require(expected['verified'] and expected['audit']==sha(snap/'audit.json') and a['spec']==sha(snap/'spec.json') and a['ios']['exe']==expected['input_exe'],'installation chain')
    return prov.spec(build)
def check(folder):
    spec=load(folder/'spec.json')
    arm,kind,period=map(spec.get,['arm','kind','period'])
    path=folder/'data'
    m=load(path/'nora219.json');lab=m['lab']
    require(m['run']==spec['label'] and m['mode']==kind and str(m['build'])==str(spec['build'])==str(load(folder/'before.json')['build'])==str(load(folder/'after.json')['build']) and m['quality']==1 and m['period']==period and m['model']=='iPhone19,4' and m['gpu']=='Apple A20 Pro GPU' and m['selectors']==1 and m['interrupted'] is False and not m['recovery'],'invalid trial')
    for file,crc in m['files_crc32'].items():
        require(Path(file).name==file and f"{zlib.crc32((path/file).read_bytes()):08x}"==crc,'crc '+file)
    lib=['daylight','clear_dusk'][period]
    bundle=certified(spec['build'])
    sig=bundle['libs'][lib][arm]
    require(lab['table']=='on' and lab['post']==sha(H/'baseline/A1/post.metal'),'post')
    for key,item in lab['libs'].items():
        if key=='apple':continue
        if item['loaded']:
            require(item['origin']==arm and not item['note'] and not item['error'] and item['sha256']==bundle['libs'][key][arm],'wrong companion library '+key)
    require(lab['requested']==lab['actual']==arm and not lab['partial'] and 'active=true' in lab['rt'] and lab['content']=='9000037dfb342b05' and lab['seal_version']==2 and lab['resources']=='b7223c8befd5f07a','source')
    selected=lab['libs'][lib]
    require(selected['loaded'] and selected['origin']==arm and selected['sha256']==sig and not selected['error'] and not selected['note'],'library')
    f,n,r=[rows(path/file) for file in ['flight.csv','nora.csv','route218.csv']]
    require(len(f)==len(n)==len(r)==m['rows'] and (len(f)==690 if kind!='nora' else len(f)>100),'count')
    for i,(x,y,z) in enumerate(zip(f,n,r),1):
        require(x['id']==y['id'] and x['t']==y['t'] and y['serial']==z['serial']==str(i) and y['aircraft']=='Arc07','aircraft or serial')
        require(z['arm']==z['requested']==z['actual']==z['library_origin']==arm and z['library_sha256']==sig and z['resources']==lab['resources'] and z['library']==str(period+2),'route')
        require([int(x[k]) for k in ('period','weather','quality','rt','fx','w','h','out_w','out_h','status','interrupted','low_power')]==[period,0,1,1,1,1536,1081,2853,2007,4,0,0],'frame settings')
        require(float(x['gpu_end_s'])>float(x['gpu_start_s'])>0 and y['present_seen']=='1','callback')
    heat=sorted({int(i['thermal']) for i in f}|{m['end_thermal']})
    battery=sorted({int(i['battery_state']) for i in n}|{m['end_battery_state']})
    return dict(build=spec['build'],arm=arm,sha=sig,period=period,rows=len(f),heat=heat,battery=battery,mode=kind,connection=load(folder/'before.json')['connection'])
def capture(name,kind,arm,period):
    b=prov.current()
    require(arm in ('A','F',*certified(b)['arms']) and kind in ('nora-photos','nora-stages','nora') and period in (0,1),'scope')
    require(not (P/'STOP').exists() and not (P/'device/CRITICAL').exists(),'stopped')
    folder=P/'runs'/slug(name)
    folder.mkdir()
    pair=verify(folder/'before.json')
    phone.display_id(pair[0])
    label='ArcF'+str(b)+'-'+arm+'-'+stamp()
    args=['--quality','1','--duo',kind,'--run',label,'--only-period',str(period),'--experiment219',arm]
    if kind=='nora-photos':args+=['--settle-photos225']
    put(folder/'spec.json',dict(label=label,arm=arm,build=b,period=period,kind=kind,args=args,at=now()))
    print(now(),name,kind,arm,period,pair[1],flush=True)
    with phone.launch(pair[0],folder/'launch.log',args,160) as wait:
        log=wait(r'^Duo done rows=\d+ interrupted=(true|false)')
        require(re.search(r'^Duo done rows=[1-9]\d* interrupted=false',log,re.M) and 'Duo aircraft=Arc07' in log and 'SkyArc selected aircraft=Arc07' in log and 'S07Library' not in log and 'S07GPU' not in log,'launch rejected')
        phone.export(pair[0],label,folder/'data')
    require(verify(folder/'after.json')==pair,'connection changed')
    valid=check(folder)
    print(now(),valid,flush=True)
    put(folder/'record.json',dict(**valid,hashes=tree(folder)))
    if max(valid['heat'])>=3:(P/'device/CRITICAL').touch()
    require(max(valid['heat'])<2,'heat stop')
def restore():
    x=P/'device'/('A-'+stamp())
    x.mkdir()
    d,_=verify(x/'before.json')
    info=tool('device','process','launch','--device',d,'--terminate-existing',BUNDLE)
    put(x/'ordinary.json',info)
    verify(x/'after.json')
    print('ordinary A launch',x.name)
if __name__=='__main__':
    with (SCOPE/'exclusive.lock').open('r') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if sys.argv[1:] == ['ordinary']:restore()
        else:capture(*sys.argv[1:4],int(sys.argv[4]))
