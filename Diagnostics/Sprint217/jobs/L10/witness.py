"""Synthetic fixture. Distances supplied by fixture, no GPU or scene access."""
from collections import Counter
from struct import pack,unpack
from itertools import product
def f(x):return unpack('f',pack('f',x))[0]
def fade(a,b,x):
    t=max(0,min(1,(x-a)/(b-a)))
    return t*t*(3-2*t)
def town(hit,dist):return f(1-f(.94)*f(1-f(fade(.84*1150,1150,hit)))*f(1-f(fade(2250,3250,dist))))
R={'street':(120,900,True),'roof':(1150,900,True),'penumbra':(1010,900,True),
   'edge':(120,2600,True),'glass':(120,900,False),'leaf':(120,900,False),
   'offscreenMirror':(120,900,False),'unknown':(120,900,False),'lowSun':(966,2250,True)}
# label, geometry generation, boost, fire source enabled, fire position, phase
frames=[('dry',0,0,False,0,0),('glowOnly',0,1,False,0,1),('lit',0,1,True,0,2),
 ('flicker',0,1,True,0,3),('move',0,1,True,1,4),('demolish',1,1,True,2,5),
 ('rebuild',2,1,True,2,6),('extinguish',2,0,False,2,7)]
for mode in ['full','proof','zero','allOff','fakeLight','frozenGlow','stale']:
    c=Counter()
    cache={}
    published={}
    pending=None
    def publish(job,epoch):
        if job[0]!=epoch:
            c['rejected']+=1
            return
        published.update(job[1])
    for version,(label,g,b,fire,x,t) in enumerate(frames):
        # Previous queued job has old frame generation even on undo.
        current={}
        reference={}
        for r,(d,dist,solid) in R.items():
            hit=1150 if g==1 else d
            cert=solid and d<=.84*1150 and dist<=2250 and g!=1
            # conservative opaque hit witness for near plateau only, not an actual builder
            if mode!='full':
                key=(r,0 if mode=='stale' else g,dist,'sun-v1','q2','receiver-v1','clear')
                c['lookups']+=1
                if key not in cache:
                    cache[key]=cert;c['writes']+=1
                else:c['reuse']+=1
                skip=cache[key]
            else:skip=False
            def eval_terms(v,apply,phase):
                pulse=b*(.5+.125*(phase%4))
                local=pulse/(1+x*x) if fire or (apply and mode=='fakeLight') else 0
                # keep source contributions separate so cancellation cannot hide a false skip
                return dict(sun=v,fill=.2+.1*v,fire=local,movingLamp=1/(2+(t-3)**2),
                   sky=.4,indirect=.2+.05*local,glow=pulse,nozzle=b*.2+pulse*.1,
                   mirrorHeat=2.15*b,reflection=.3+pulse*.5+local*.1)
            ref=eval_terms(town(hit,dist),False,t)
            v=(0 if mode=='zero' else town(0,0)) if skip else town(hit,dist)
            drop=skip and mode=='allOff'
            out=eval_terms(v,True,0 if skip and mode=='frozenGlow' else t)
            if drop:out=dict.fromkeys(out,0.)
            c['sunQueries']+=int(not skip)
            c['fireQueries']+=int(not drop and (fire or (mode=='fakeLight' and b)))
            c['movingQueries']+=int(not drop)
            c['fireKeptUnderSkip']+=int(skip and out['fire']>0 and fire)
            c['badSkip']+=int(skip and (not cert or drop or v!=ref['sun']))
            c['errorRows']+=int(out!=ref)
            if out!=ref and c['errorRows']==1:print(' first',label,r,{k:(ref[k],out[k]) for k in ref if ref[k]!=out[k]})
            if mode=='proof':
                assert out==ref and (not skip or cert)
                current[r]=out
                reference[r]=ref
        if mode=='proof':
            publish((version,current),version)
            assert published==reference
            if pending:publish(pending,version)
            assert published==reference
            pending=(version,current)
    print(mode,dict(c))
    assert (c['errorRows']==0)==(mode in ['full','proof'])
print('plateau',town(0,0))
