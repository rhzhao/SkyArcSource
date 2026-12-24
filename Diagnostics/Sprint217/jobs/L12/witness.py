"""Synthetic finite paths, dyadic values only. No engine, GPU or file input."""
from collections import Counter
R=('street','roof','penumbra','leaf','glass','offscreen')
L=('sun','bolt','lamp')
# period, scene generation, direct event ID, sky energy, weather T, moving lamp x
frames=[
 ('day',0,0,0,1,0),('dusk',0,0,0,1,1),('dusk',0,1,4,.5,1),
 ('dusk',0,0,0,.5,1),('twilight',0,0,2,1,1),
 ('night',0,0,0,.5,1),('night',0,2,0,.5,1),
 ('night',0,0,0,.5,1),('night',0,0,0,.5,1),
 ('night',0,0,8,.5,1),('night',0,0,0,.5,1),
 ('dusk',1,0,0,.5,2),('dusk',2,0,0,.5,2),('dusk',2,0,0,.5,2)]
def path(l,r,k,g,x):
    if r=='street' and l=='sun' and g!=1:return 0
    if r=='glass':return .5
    if r=='leaf':return (.25,1)[k]
    if r=='penumbra':return (0,1)[k]
    if l=='lamp' and r=='offscreen':return int(x==1)
    if l=='bolt' and r=='street':return (0,1)[k]
    return 1

def run(mode):
    stats=Counter(); out={}; proof=set()
    for i,(period,g,event,sky,t,x) in enumerate(frames):
        active=period in ('day','dusk')
        for r in R:
            for l,p in zip(L,(int(active),event*4,x+1)):
                key=(l,r,period,g,2,'v1')
                blocked=False
                if mode!='full' and p:
                    stats['lookup']+=1
                    blocked=key in proof
                    if blocked:stats['hit']+=1
                    # Exact opaque blocker covers both paths ONLY for sun/street.
                    if not blocked and l=='sun' and r=='street' and g in (0,2):
                        proof.add(key); stats['insert']+=1; blocked=True
                if mode=='shared' and (not active or r=='street' and g!=1):blocked=True
                if mode=='weather' and t<1:blocked=True
                if mode=='stale' and g==1 and r=='street' and l=='sun':blocked=True
                if p and not blocked:
                    stats['queries']+=2;stats[l]+=2
                    v=sum(path(l,r,k,g,x) for k in (0,1))/2
                else:v=0
                out[i,r,l]=p*v*t
            out[i,r,'sky']=(1+sky)*t if mode!='coupled' or event else t
            out[i,r,'emissive']=.25*t
            out[i,r,'indirect']=.125*t*(1+int(g==1))
        for r in ('glass','water'):
            out[i,r,'reflection']=sum(out[i,'offscreen',l] for l in (*L,'sky','emissive','indirect'))*.5
    return out,stats
ref,_=run('full')
for mode in ('full','candidate','shared','weather','stale','coupled'):
    out,c=run(mode)
    wrong=[k for k in out if out[k]!=ref[k]]
    missed=[k for k in wrong if k[-1] in L and ref[k]>0 and out[k]==0]
    assert bool(wrong)==(mode not in ('full','candidate'))
    print(mode,dict(c),'false_skip',len(missed),'all_diffs',len(wrong),'first',wrong[:1])
# Static map, no preview. Only these two visible edges need waking.
for mode in ('both','on_only','no_event'):
    last=5; wakes=[]; bad=[]
    for i in (6,7,8):
        if mode=='both' and i in (6,7) or mode=='on_only' and i==6:
            last=i;wakes.append(i)
        if any(ref[last,r,l]!=v for (f,r,l),v in ref.items() if f==i):bad.append(i)
    print(mode,'wake',wakes,'wrong_frames',bad)
    assert bad=={'both':[],'on_only':[7,8],'no_event':[6]}[mode]
for old,current in [(6,7),(11,12),(12,12)]:
    token=lambda i:(i,*frames[i])
    accepted=token(old)==token(current)
    assert accepted==(old==current)
    print('publish',old,current,accepted)
