"""Read sealed flight data only. Preserve negative and missing results. No device commands."""
from common import *
from statistics import mean,median
from collections import defaultdict
import score
P=Path(__file__).resolve().parent
OUT=Path(os.environ['OUT'])
def sections(label):
    r=load(P/'results'/(label+'.json'))
    d=P/'runs'/label
    meta=load(d/'record.json')
    require(r['record']==sha(d/'record.json') and r['mode']=='nora' and meta['mode']=='nora','timing identity')
    require(all(sha(d/key)==sig for key,sig in meta['hashes'].items()),'sealed data')
    m=load(d/'data/nora219.json')
    f,n=[rows(d/'data'/file)for file in ('flight.csv','nora.csv')]
    require(len(f)==len(n)==r['rows'] and r['sha']==m['lab']['libs'][['daylight','clear_dusk'][r['period']]]['sha256'],'count/library')
    items=[]
    for x,y in zip(f,n):
        t,gs,ge,p=[score.tick(x[k]) for k in ['t','gpu_start_s','gpu_end_s','present_s']]
        require(int(y['serial'])==len(items)+1 and y['shot']=='0' and y['aircraft']=='Arc07','serial')
        items.append(dict(t=t,gs=gs,ge=ge,show=p,serial=int(y['serial']),gpu=(ge-gs)/1e5,uploads=int(y['uploads']),charged=int(y['charged_bytes']),planar=int(y['planar']),stream=int(x['streaming']),wait=float(x['drawable_ms']),encode=float(x['encode_ms'])))
    windows={'pre':(-200,0),'first':(0,100),'full':(0,2100),'steady':(100,2100),'town':(737,960),**{k:(v,v+100) for k,v in score.SLOTS.items()}}
    detail=[]
    for key,span in list(windows.items())+[('first60',None)]:
        q=[x for x in items if span[0]*10**6<=x['t']<span[1]*10**6] if span else [x for x in items if x['t']>=0][:60]
        require(q,'empty window')
        v=score.display([i for i in q if i['show']>0])
        med=median(i['gpu']for i in q)
        eq=score.bins(q,span[0])['equal_ms'] if key in score.SLOTS else None
        if key=='town':require(abs(r['town_gpu']-med)<.00001 and abs(r['town_fps']-v['fps'])<.00001,'town mismatch')
        if key in ('full','steady'):
            w=r['cuts'][0 if key=='full' else 2]
            require(w['frames']==v['frames']==len(q) and w['worst']==v['worst'] and w['fps']==v['fps'] and abs(w['p99_ms']-v['p99_ms'])<.00001,'display mismatch')
        if key in ('east','dome'):require(eq==r[key+'_equal'],'bin error')
        detail.append(dict(name=label,build=r['build'],arm=r['arm'],period=r['period'],zone=key,rows=len(q),shown=v['frames'],fps=v.get('fps'),p95_ms=v.get('p95_ms'),p99_ms=v.get('p99_ms'),worst=v.get('worst'),first_worst_s=v.get('start'),gpu_ms=med,equal_ms=eq,overlap=sum(a['ge']>b['gs'] for a,b in zip(q,q[1:])),pairs=len(q)-1,uploads=sum(x['uploads']for x in q),bytes=sum(x['charged']for x in q),planar=sum(x['planar']for x in q),stream=sum(x['stream']for x in q),drawable_ms=median(x['wait']for x in q),encode_ms=median(x['encode']for x in q),startup_ms=m['startup_ms'],peak=m['process_peak_bytes'],heat=r['heat'][0],power=r['battery'][0],lib=r['sha']))
    return detail
if __name__=='__main__':
    for name in sys.argv[1:]:
        for v in sections(name):
            print(name,v['zone'],v['rows'],v['shown'],round(v['fps'],2),v['overlap'],v['pairs'],v['uploads'],v['bytes'])
