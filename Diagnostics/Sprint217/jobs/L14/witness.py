"""Deterministic scheduler. Distances in m, heights cm, slopes cm/m."""
from itertools import permutations
from collections import Counter
from typing import NamedTuple
import csv
class State(NamedTuple):
    epoch:int
    wall:int=900
    height:int=10000
    mat:str='opaque'
    sun:int=8
    car:int=20
    pulse:int=0
    gen:int=1
    weather:int=0
    def lights(self):
        return {k:v for k,v in [('sun',self.sun),('car',self.car),('flash',self.pulse)] if v}
R={'street':0,'roof':9200,'glass':100,'leaf':20,'mirror':40}
states=[State(1),State(2,wall=0),State(3,gen=2,height=5000),State(4,gen=3),
        State(5,car=6),State(6,car=7,pulse=23),State(7,mat='leaf'),State(8,mat='glass'),
        State(9,wall=1000),State(10,height=8150),State(11,sun=5),State(12,sun=0),State(13,sun=40),
        State(14,weather=1)]
states=[s._replace(gen=max(s.gen,3)) if s.epoch>=4 else s for s in states]
# Only street and roof opaque receiver. A far wall is outside the main frustum.
def key(s,r,l):
    return (r,R[r],l,s.lights()[l],s.wall,s.height,s.gen,s.mat,s.weather)
def build(s,r,l):
    # Bound across entire closed receiver and light intervals, independent of oracle.
    return (r in ('street','roof') and s.mat=='opaque' and 1<=s.wall<966 and
            R[r]+40+12+s.wall*(s.lights()[l]+1)<s.height)
def full(s,r,l):
    out=[]
    for dz in (0,40):
        for ds in (-1,0,1):
            ray=R[r]+12+dz+s.wall*(s.lights()[l]+ds)
            hit=0<s.wall<1150 and ray<=s.height
            if not hit: out.append(1)
            elif s.mat!='opaque': out.append(.5)
            else:
                t=max(0,(s.wall-966)/184)
                out.append(1-.94*(1-t*t*(3-2*t)))
    return tuple(out)
blocked=(1-.94,)*6
rows=[]
def run(mode):
    counts=Counter()
    active=states[0]
    cache={}
    pending=[]
    def enqueue(s):
        for r in R:
            for l in s.lights():
                if build(s,r,l): pending.append((s,r,l))
                counts['build_tests']+=1
    def deliver(s):
        for job in pending[:]:
            old,r,l=job
            if old!=s: continue
            pending.remove(job)
            if old!=active:
                if mode=='blind' or (mode=='aba' and old.epoch%2==active.epoch%2):
                    counts['stale_write']+=1
                else:
                    counts['reject']+=1
                    continue
            cache[r,l]=old
            counts['write']+=1
    def draw(phase):
        for l in active.lights():
            for r in R:
                ref=full(active,r,l)
                counts['forced']+=6
                old=cache.get((r,l))
                counts['lookup']+=1
                valid=old and l in old.lights() and key(old,r,l)==key(active,r,l)
                skip=old is not None and (mode!='safe' or valid)
                val=blocked if skip else ref
                counts['asked']+=0 if skip else 6
                counts['reuse']+=int(bool(skip and old!=active))
                counts['invalid_reuse']+=int(bool(skip and not valid))
                counts['wrong']+=int(val!=ref)
                rows.append([mode,active.epoch,phase,r,l,old.epoch if old else '-',int(skip),ref,val])
    for s in states:
        active=s
        for k,old in list(cache.items()):
            r,l=k
            if l not in s.lights() or key(old,r,l)!=key(s,r,l):
                counts['invalidate']+=1
                del cache[k]
        draw('dynamic')
        enqueue(s)
        if s.epoch not in (1,4,6): deliver(s)
        if s.epoch in (3,4,5,7,8): deliver(states[{3:0,4:1,5:3,7:5,8:6}[s.epoch]])
        draw('switch')
        draw('stable')
    assert not pending
    print(mode,dict(counts))
    return counts
safe,aba,blind=map(run,('safe','aba','blind'))
assert safe['reject'] and not safe['wrong'] and not safe['invalid_reuse'] and safe['reuse']
assert aba['wrong'] and blind['wrong']
with open('checks.csv','w') as f:
    w=csv.writer(f)
    w.writerow(['mode','epoch','phase','receiver','light','certificate_origin','skip','reference','actual'])
    w.writerows(rows)
# Fence: published tuple pinned for frame, old job after CPU check during GPU upload.
for atomic in (True,False,"precheck-only"):
    c=Counter()
    for failure in ('none','rt-error','no-drawable'):
        for order in permutations(('main','rt','mirror','late-cert','frame')):
            published=[1,1,1,1]
            ready=set()
            for event in order:
                if event=='frame':
                    if atomic and len(ready)==3 and failure=='none':
                        published=[2,2,2,2] # current dynamic without a certificate
                    expected=2 if len(ready)==3 and failure=='none' else 1
                    c['wrong_frame']+=int(published!=[expected]*4)
                    c['mixed']+=int(len(set(published))>1)
                    c['frames']+=1
                elif event=='late-cert':
                    if atomic is True: c['rejected']+=1
                    else:
                        published[3]=1

                elif event=='rt' and failure=='rt-error': continue
                else:
                    ready.add(event)
                    if not atomic:
                        published[('main','rt','mirror').index(event)]=2
                        if event=='main': published[3]=2
            c['next_frame_stale']+=int(published[0]==2 and published[3]==1)
    print('atomic',atomic,dict(c))
    if atomic=='precheck-only': assert c['next_frame_stale']==6
    if atomic is True: assert c['next_frame_stale']==0
    if atomic!='precheck-only': assert bool(c['wrong_frame'])!=atomic
