"""Run only the explicitly requested Solar01 flight cases. Scoped to a pinned signed device and build."""
from duo223 import *
import argparse,runpy
FL=runpy.run_path(str(W/'platform/Apple/duo-flight.py'))
nr=H/'runs'/str(b)
def capture(folder,kind,period,arm,q=1,shot=None,motion=None,settle=False):
    m=verified()
    assert kind in ('photos','nora-photos','nora','nora-stages') and period in (0,1) and q in (1,2)
    assert arm in ('A','L','S','P','N','X','I','C') and (arm in ('A','S') or kind=='photos') and (shot is None or kind=='photos')
    assert not motion or (kind=='nora-photos' and arm in ('A','S') and re.fullmatch('[0-9]{1,3}-[0-9]{1,3}',motion))
    assert not (kind=='photos' and q==2)
    assert re.fullmatch(r'[a-zA-Z0-9_-]+',folder)
    dest=nr/folder
    label=f'B{b}-s07{arm}{period}{q}-'+stamp()
    args=['--quality',str(q),'--duo',kind,'--run',label,'--only-period',str(period),'--experiment219','A']
    direction=('day','dusk')[period if arm!='X' else 1-period]
    if arm!='A':
        args+=['--solar07',direction,'--solar07-budget-mib','10' if arm=='L' else '768']
    if arm in ('P','N','I','C'):args+=['--solar07-proof']
    if arm=='N':args+=['--solar07-negative']
    if arm in ('I','C'):
        assert b==225 and shot
        args+=['--solar07-canary' if arm=='C' else '--solar07-inert']
    if settle:
        assert b==225 and kind=="nora-photos"
        args+=['--settle-photos225']
    if shot:args+=['--only-shot',str(shot)]
    if motion:args+=['--motion219',motion]
    ids=FL['expected'](kind,period,shot) if kind=='photos' else [f'{i:02}' for i in range(1,6)]
    require(ids,'empty case')
    dest.mkdir(parents=True)
    pair=confirm(b,dest/'before.json')
    put(dest/'run.json',dict(run=label,start=time.time(),mode=kind,build=b,period=period,quality=q,arm='A',solar=arm,ids=ids,model='Arc07',weather=0,args=args,source=m['source'],package=sha(cert),installed=sha(devroot/'receipt.json'),**({"motion219":motion} if motion else {})))
    print(now(),folder,label,kind,direction,flush=True)
    with ph.launch(pair[0],dest/'launch.log',args,220)as wait:
        log=wait(r'^Duo done rows=\d+ interrupted=(true|false)')
        require(re.search(r'^Duo done rows=[1-9]\d* interrupted=false',log,re.M),'interrupted')
        ph.export(pair[0],label,dest/'data')
    require(pair==confirm(b,dest/'after.json'),'Duo changed')
    put(dest/'acquisition.json',dict(at=now(),run=label,hashes=tree(dest)))
    heat=sorted({int(r['thermal']) for r in rows(dest/'data/flight.csv')})
    if (dest/'data/nora219.json').exists(): heat=sorted(set(heat+[load(dest/'data/nora219.json')['end_thermal']]))
    print('Exported',folder,'thermal',heat,flush=True)
    if max(heat)>=3:
        put(H/'device/CRITICAL',dict(heat=heat,folder=folder))
    require(max(heat)<2,'allow phone to cool, preserving this record')
    return dest
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('name');ap.add_argument('mode');ap.add_argument('period',type=int);ap.add_argument('arm');ap.add_argument('--shot',type=int);ap.add_argument('--q',type=int,default=1);ap.add_argument('--motion')
    ap.add_argument('--settle',action='store_true')
    a=ap.parse_args()
    with lock():
        capture(a.name,a.mode,a.period,a.arm,a.q,a.shot,a.motion,a.settle)
