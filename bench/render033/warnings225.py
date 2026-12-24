"""Reconcile compiler warnings with the actual delivered iOS and Mac build logs."""
from duo223 import *
def notices():
    result=[]
    for platform,count in [('ios',26),('mac',24)]:
        p=H/f'logs/{platform}-b225.log'
        raw=p.read_text()
        require('Finished ' in raw and 'release' in raw,'build did not finish')
        expected=re.findall(r'(?m)^warning: .sky-arc. \(lib\) generated (\d+) warnings',raw)
        require(expected==[str(count)],'warning count')
        fingerprint=sha(p)
        diag=re.findall(r'(?m)^warning: ([^\n]+)\n\s+--> (\S+\.rs):(\d+):(\d+)',raw)
        require(len(diag)==count,'unlocated compiler warning')
        for msg,source,ln,col in diag:
            fp=(W/source).resolve()
            require(W in fp.parents and fp.is_file() and source.endswith('.rs'),'invalid source location')
            kind='atomic_deprecation' if 'deprecated' in msg and 'fetch_update' in msg else 'unused_mut' if 'does not need to be mutable' in msg else 'dead_code' if 'never used' in msg or 'never constructed' in msg else None
            require(kind is not None,'other diagnostic')
            result.append(dict(platform=platform,build=225,kind=kind,message=msg,source=source,line=int(ln),column=int(col),source_sha=sha(fp),log=str(p),log_sha=fingerprint))
        require('will be rejected by a future version of Rust: block v0.1.6' in raw,'future warning')
    name='native-'+hashlib.sha256((str(W)+'\n').encode()).hexdigest()[:20]
    p=H/'target'/name/'.future-incompat-report.json'
    record=load(p)['reports'][0]['per_package']['block@0.1.6']
    require('static of uninhabited type' in record and '_NSConcreteStackBlock' in record and 'block-0.1.6/src/lib.rs:64:5' in record,'future drift')
    result.append(dict(platform='ios|mac',build=225,kind='dependency_future',message='block 0.1.6, _NSConcreteStackBlock: static of uninhabited type',source='block-0.1.6/src/lib.rs',line=64,column=5,source_sha='',log=str(p),log_sha=sha(p)))
    return {'compiler-notices':result}
if __name__=='__main__':
    from collections import Counter
    for name,rs in notices().items():
        print(dict(Counter((r['platform'],r['kind'])for r in rs)))
        if 'export' in sys.argv:c.output(Path(os.environ['L'])/(name+'.csv'),rs)
