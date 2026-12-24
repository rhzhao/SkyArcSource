from collect import *
def temperature(tag,mode='cancel'):
    require(mode in ('quick','cancel') and not (P/'STOP').exists() and not (P/'device/CRITICAL').exists(),'stopped')
    d=P/'device'/(slug(tag)+'-'+stamp())
    d.mkdir()
    pair=verify(d/'before.json')
    label='OldTown-'+mode+'-'+stamp()
    args=['--duo','meter','--meter',mode,'--run',label,'--quality','1','--only-period','0']
    with phone.launch(pair[0],d/'launch.log',args,100)as wait:
        raw=wait('^Duo meter done run='+label+' ')
        line=next(s for s in raw.splitlines() if s.startswith('Duo meter done run='+label+' '))
        require('exported=true' in line and 'live=0' in line,'failed export')
        phone.export(pair[0],label,d/'data')
    require(verify(d/'after.json')==pair,'connection')
    proof=runpy.run_path(str(prov.source(prov.current())/'platform/Apple/duo-meter-export.py'))['validate'](d/'data',label,prov.current(),mode)
    require(proof['expected'],'invalid baseline')
    info=load(d/'data/device.json')
    heat=max(info[k] for k in ('thermal0','thermal1'))
    put(d/'checked.json',dict(mode=mode,heat=heat,proof=proof,tag=tag,files=tree(d)))
    print(now(),tag,'heat',heat,flush=True)
    if heat>=3:(P/'device/CRITICAL').touch()
    require(heat<2,'stop for cooling')
    return heat
if __name__=='__main__':
    with (SCOPE/'exclusive.lock').open('r') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        temperature(*sys.argv[1:])
