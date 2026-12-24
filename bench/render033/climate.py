"""Read NSProcessInfo via this build's existing meter only. No device-wide data or app state changes."""
from duo223 import *
import runpy
def measure(mode='cancel',tag='pre'):
    m=verified();assert b==225 and mode in ('cancel','quick')
    d=H/'climate'/f'{c.slug(tag)}-{stamp()}'
    d.mkdir(parents=True)
    dev=confirm(b,d/'before.json')
    label=f'B225-{mode}-{stamp()}'
    args=['--duo','meter','--meter',mode,'--run',label,'--quality','1','--only-period','0']
    put(d/'run.json',dict(run=label,mode=mode,start=now(),args=args,package=sha(cert)))
    with ph.launch(dev[0],d/'launch.log',args,100)as wait:
        log=wait('^Duo meter done run='+label+' ')
        line=next(t for t in log.splitlines()if t.startswith('Duo meter done run='+label+' '))
        require('exported=true'in line and 'live=0' in line,'meter export')
        ph.export(dev[0],label,d/'data')
    require(confirm(b,d/'after.json')==dev,'different phone')
    devinfo=load(d/'data/device.json')
    check=runpy.run_path(str(W/'platform/Apple/duo-meter-export.py'))['validate'](d/'data',label,b,mode)
    require(check['expected'],'unexpected meter status')
    heat=sorted(set(devinfo[x]for x in ['thermal0','thermal1']))
    put(d/'result.json',dict(at=now(),heat=heat,check=check,hashes=tree(d)))
    print(now(),d.name,heat,line[:175],flush=True)
    if max(heat)>=3:put(H/'device/CRITICAL',dict(heat=heat,folder=d.name))
    require(max(heat)<2,'thermal pause')
    return heat
if __name__=='__main__':
    with lock():measure(*sys.argv[1:])
