"""Finite handheld set. Explicit invocation per block, no autonomous launch service."""
import argparse
from verify import *
from climate import measure
assert b==225
def one(*args,**kw):
    name=args[0]
    if not (nr/name/'acquisition.json').is_file():
        with lock():
            capture(*args,**kw)
    else:
        raise ValueError('Already recorded '+name)
    return save(name)
def seq(group):
    for name,k,p,a,q,s,m,st in group:one(name,k,p,a,q,shot=s,motion=m,settle=st)
def controls():
    return [(f'{i:02}-{name}', 'photos', p, a, 1, s,None,False) for i,(name,p,a,s) in enumerate([
        ('low-day',0,'L',6),('opposite-day',0,'X',6),('canary-day',0,'C',6),('inert-day',0,'I',6),
        ('canary-dusk',1,'C',20),('inert-dusk',1,'I',20),('low-dusk',1,'L',20),('opposite-dusk',1,'X',20)],9)]
def photos(q,p,settled=True):
    # Canonical export order fixed before acquisition regardless of AB or BA order.
    motion=('252-267' if not p else '487-502') if q==1 else ('545-552' if not p else '252-259')
    if not settled:motion='545-552'
    return [(f'photo{q}{p}'+('settled-' if settled else 'live-')+a,'nora-photos',p,a,q,None,motion,settled) for a in ('AS' if (p+q)%2 else 'SA')]
def timegroup(tag,q,p,seqcode,control,stages=False):
    pause=int(os.environ.get('COOL_SECONDS','90'))
    require(90<=pause<=600,'bad interval')
    assert seqcode in ('ABBA','BAAB') and q in(1,2) and p in(0,1)
    assert re.fullmatch('[a-z][a-z0-9]*',tag)
    assert not(stages and control)
    kind='nora-stages' if stages else 'nora'
    pref='pass' if stages else 'time'
    block=f'{pref}{q}{p}-{tag}-'+('null' if control else 'test')+'-'+seqcode
    result=[]
    from evidence import extra
    require(sha(Z/'test-plan.md')==(H/'tests/flight-plan-1.sha256').read_text().split()[0],'plan changed')
    require(not any(nr.glob(block+'-*')),'block not empty')
    path=H/'tests'/'series'
    path.mkdir(exist_ok=True)
    put(path/(block+'.json'),dict(block=block,pause=pause,plan=sha(Z/'test-plan.md'),before=now(),script=sha(Path(__file__))))
    if not stages:
        with lock():measure('quick',block+'-pre')
    for i,letter in enumerate(seqcode,1):
        if i>1:
            time.sleep(pause)  # One predetermined fixed interval per complete group.
        with lock():measure('cancel',block+'-'+str(i))
        a='A' if letter=='A' or control else 'S'
        item=one(f'{block}-{i}{a}',kind,p,a,q)
        extra(item)
        result.append(item)
        if not stages:
            times=next(z for z in item['windows'] if z['cut_ms']==1000)
            print('flight',item['heat'],item['battery'],round(times['fps'],2),round(times['p99_ms'],2),times['worst'],flush=True)
    if not stages:
        with lock():measure('quick',block+'-post')
    print('complete',block,'valid state',len({(tuple(x['heat']),tuple(x['battery']),x['content'])for x in result})==1 and not any(x.get('exclude') for x in result),flush=True)
if __name__=='__main__':
    args=sys.argv[1:]
    if args[0]=='controls':seq(controls()[int(args[1])-9:int(args[2])-8])
    elif args[0]=='photos':seq(photos(int(args[1]),int(args[2]),args[3]=='settled'))
    elif args[0]=='blocks':
        for j,part in enumerate(args[1:]):
            if j: time.sleep(max(90,int(os.environ.get("COOL_SECONDS","90"))))
            tag,qp,spec,typ=part.split('.')
            assert typ in ('null','test','pass')
            timegroup(tag,int(qp[0]),int(qp[1]),spec,typ=='null',typ=='pass')
    else:raise ValueError('bad block request')
