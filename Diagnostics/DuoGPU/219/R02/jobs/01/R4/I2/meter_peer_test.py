"""Read only already emitted I1 synthetic exports. No I1 execution or app launch."""
from selftest import M, N, HERE
import json

def main():
    roots=sorted((HERE.parent/'I1/tmp').glob('CPU-FIXTURE-*/Documents/SkyTrials'))
    required=['quick','full','fail','cancel','guard','RT']
    groups=[r for r in roots if all((r/('CPU-FIXTURE-'+k)/'checks.json').is_file() for k in required)]
    if not groups:
        raise RuntimeError('R4 I1 CPU fixtures unavailable')
    root=max(groups,key=lambda p:((p/'CPU-FIXTURE-returned/checks.json').exists(),p.stat().st_mtime_ns))
    print('Read-only synthetic inputs',root)
    for k in required+(['returned'] if (root/'CPU-FIXTURE-returned/checks.json').is_file() else []):
        directory=root/('CPU-FIXTURE-'+k)
        result=M['validate'](directory)
        assert result['expected']==(k!='RT')
        print(k,result['status'],'expected',result['expected'],'drift',result['drift'],'settle',result['settle_count'])
        if k=='returned':
            assert result['drift']
        if k=='guard':
            assert result['settle_count']==2
        if k not in ('quick','full','cancel','fail'):
            continue
        c,d=(json.loads((directory/f).read_text()) for f in ('checks.json','device.json'))
        h=dict(c,live=c['resources']['live'],app_libraries=d['app_libraries'])
        n=dict(arm='A',mode='nora')
        app=dict(meter_handoff=h,run=c['run']+'-nora',build=d['build'],lab=d['app_libraries'])
        N['check_handoff'](n,app)
        h['seal_after']='stale'
        try:
            N['check_handoff'](n,app)
        except ValueError:
            continue
        raise AssertionError('stale recovery accepted')
    print('R4 I1 synthetic handoff and stale rejection OK')

if __name__=='__main__':
    main()
