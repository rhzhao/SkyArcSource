"""Isolate SEA on an actual skip, preserving all other computations. Local Mac only."""
from checks import *
import subprocess,time
p=Path(os.environ['D'])/'duo-now'
exe=p/'build/MacOSX/SkyArc Apple.app/Contents/MacOS/SkyArcApple'
id=sys.argv[1]
assert id.isalnum()
results={}
for slot,name in enumerate(['A','SEA','A']):
    dest=p/('mac-'+id+'lake'+str(slot))
    dest.mkdir(); label='Mac218-'+id+'lake'+str(slot)
    log=dest/'run.log'
    cmd=[exe,'--quality','1','--duo','photos','--only-period','1','--only-shot','24','--run',label,'--experiment218',name]
    with log.open('x') as out:
        proc=subprocess.Popen(cmd,env=dict(os.environ,HOME=str(dest),SKYARC_MOBILE_BUDGET='1',SKYARC_CHECK218_EXACT='1'),stdout=out,stderr=subprocess.STDOUT)
        try:
            deadline=time.monotonic()+100
            while time.monotonic()<deadline:
                s=log.read_text(errors='replace')
                if proc.poll()!=None or any(x in s for x in ('Duo done','Duo save error','Duo photo error')):break
                time.sleep(.15)
        finally:
            if proc.poll()==None:proc.terminate()
            proc.wait(timeout=10)
    s=log.read_text(errors='replace')
    assert 'Duo done rows=1 interrupted=false' in s and 'Duo aircraft=Arc07' in s and 'Duo218 arm='+name+' ' in s,s[-500:]
    b=dest/'Documents/SkyTrials'/label
    (dest/'data').symlink_to(b)
    results[slot]=m=view(b,name,1,1,1,'photos')
    assert m['size']==(1536,1081,2853,2007)
    assert m['planar']==(slot!=1) and m['hidden_sea']==(slot==1)
    run=table(b/'flight.csv')[0]
    assert (run['id'],run['weather'])==('24','0')
    if slot==0:ref=b
    else: m['diff']=images(ref,b,'24')
    m['sha']=sha(b/'24.png')
    print('lake',slot,m,flush=True)
dump(p/(id+'-sea.json'),results)
assert all(results[i]['diff']['max']==0 for i in (1,2))
