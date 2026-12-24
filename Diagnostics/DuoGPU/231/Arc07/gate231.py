"""Extra conservative guard. Keep the first-flight collection and reduction scripts immutable."""
from collect import *
from urllib.parse import urlsplit, unquote
def cutoff():
    return datetime.datetime.fromisoformat('2026-12-21T03:04:15-08:00').timestamp()
def thermal(folder):
    vals=[]
    try:
        f=folder/'data/flight.csv'
        if f.is_file():
            for r in rows(f):
                if (r.get('thermal')or'').isdigit(): vals.append(int(r['thermal']))
        if (folder/'data/nora219.json').is_file():vals.append(int(load(folder/'data/nora219.json')['end_thermal']))
    except (KeyError,ValueError,TypeError,UnicodeError):
        if not (folder/'exception.json').is_file():raise
        return max(vals) if vals and max(vals)>=3 else None
    finally:
        if vals and max(vals)>=3:(P/'device/CRITICAL').touch()
    return max(vals) if vals else None
def checks(ordinary=False,cool=True):
    require((P/'device/authorization.md').is_file() and prov.current()==231 and not (P/'device/CRITICAL').exists(),'device hold')
    if not ordinary:
        require(not (P/'STOP').exists() and not (P/'device/closure.md').exists() and time.time()+8<cutoff(),'window closed')
    h=prov.snap(231)
    for index in ('reduction','adjacent'):
        for line in (h/(index+'.sha256')).read_text().splitlines():
            value,path=line.split('  ',1)
            require(sha(P/path)==value,'research input changed '+path)
    certified(231)
    gate=h/'allow.json'
    require(sha(gate)==load(P/'device/installed-231.json')['review'] and all(sha(P/p)==hash_ for p,hash_ in load(gate)['tools'].items()),'allow mismatch')
    a=sorted((P/'device').glob('start-*.json'))
    require(0<len(a)<(20 if ordinary else 19),'reserve normal launch')
    last=0
    for i,t in enumerate(a,1):
        rec=load(t); k=slug(rec['name']); d=P/'runs'/k
        require(t.name==f'start-{i:02d}.json' and k.startswith(f'{i:02d}-') and rec['spec']==sha(d/'spec.json'),'ledger gap')
        begin=datetime.datetime.fromisoformat(rec['at']).timestamp()
        end=load(d/'ended.json'); epoch=float(end['epoch'])
        require(epoch>=begin>=last+179.999 and abs(epoch-datetime.datetime.fromisoformat(end['at']).timestamp())<0.100,'bad interval')
        last=epoch
        if k.endswith('-ordinary'):
            require(ordinary and not (d/'running.json').exists() and (d/'exception.json').exists(),'already restored')
        else:
            peak=thermal(d)
            recovery=peak in (None,2) and (d/'exception.json').is_file()
            require(peak in (0,1) or (recovery and (ordinary or (P/'device'/(k+'-cool-verified.md')).is_file())),'prior thermal hold')
    require(not (P/'device/CRITICAL').exists(),'critical stop')
    if cool:require(time.time()>=last+180,'cooldown')
    return a
def norm(v):
    x=urlsplit(v); require(x.scheme in ('file','') and x.netloc in ('','localhost'),'remote')
    p=unquote(x.path)
    require(p.startswith('/') and '..' not in Path(p).parts,'path')
    return p.removeprefix('/private').rstrip('/')
def app_pid(d,expect=None):
    apps=tool('device','info','apps','--device',d,'--bundle-id',BUNDLE,'--include-default-apps')['apps']
    require(len(apps)==1 and apps[0]['bundleIdentifier']==BUNDLE and int(apps[0]['bundleVersion'])==231,'bundle')
    exact=norm(apps[0]['url'])+'/SkyArcApple'
    require(exact.endswith('/SkyArc.app/SkyArcApple'),'unexpected binary')
    candidates=[int(x['processIdentifier']) for x in tool('device','info','processes','--device',d)['runningProcesses'] if str(x.get('executable','')).endswith('/SkyArcApple') and norm(x['executable'])==exact]
    require(len(candidates)==1 and candidates[0]>1 and expect in (None,candidates[0]),'wrong process')
    return candidates[0],digest(exact.encode())
def preflight(key,ordinary=False):
    a=checks(ordinary)
    dest=P/'runs'/f'{len(a)+1:02d}-{key}'
    require(not dest.exists() and not any((P/'runs').glob(f'{len(a)+1:02d}-*')),'check previous preflight')
    p=P/'device'/('preflight-'+stamp()+'.json')
    pair=verify(p)
    require(pair[1]=='wired' and phone.display_id(pair[0]),'Duo')
    print(now(),len(a)+1,key,'Duo 231 wired',flush=True)
    return pair,dest,p
if __name__=='__main__':
    key=sys.argv[1]
    require(key in ABLATE[1:],'key')
    _,dest,_=preflight(key)
    try:once(key)
    finally:thermal(dest)
