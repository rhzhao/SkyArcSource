from collections import Counter
import csv

# receiver and emitter line segments at z=0 and z=2. blocker at z=1.
# environmental lighting is excluded. units are synthetic.
frames=[
# event    generation, x, radius, range, power, blockerVersion, blocker(xmin,xmax,T)
('ignite',1,0,.25,2.5,.02,1,(-1,1,0)),
('grow',1,0,1,5,2,1,(-1,1,0)),
('expand',1,0,3,10,8,1,(-1,1,0)),
('move-wall',1,0,3,10,4,2,(-2,2,0)),
('fade',1,0,3,10,1,2,(-2,2,0)),
('demolish',1,0,3,10,.04,3,None),
('tail',1,0,3,10,.001,3,None),
('rebuild',1,0,3,10,.0005,4,(-2,2,0)),
('expire',1,0,3,10,0,4,(-2,2,0)),
('reuse-id',2,6,1,12,8,4,(-2,2,0)),
('glass',2,0,1,12,4,5,(-2,2,.75)),
('leaf',2,0,1,12,.025,6,(-2,2,.25)),
('undo',2,0,1,12,.02,7,(-2,2,0)),
('return',2,0,1,12,.01,7,(-2,2,0)),
('stable',2,0,1,12,.01,7,(-2,2,0))]
R={'street':0,'roof':4,'offscreen-mirror-source':-5}
modes=('full','safe','threshold','staleID')
stats={m:Counter() for m in modes}
cache={m:{} for m in modes}
rows=[]
for f,(event,gen,x,a,r,p,v,b) in enumerate(frames):
    lights={'X7':(gen,x,a,r,p),'car':(1,4-f*.5,.5,12,2),'lowSunProxy':(1,24,.25,100,1)}
    for lid,(g,x,a,r,p) in lights.items():
        for rid,y in R.items():
            footprint=(lid,g,x,a,r,rid,y,v,'fixed samples v1')
            for mode in modes:
                c=stats[mode]
                c['pairs']+=1
                key=(lid,rid)
                memo=cache[mode]
                state='trace'
                if mode!='full':
                    if p==0 or max(abs(x-y)-a-.25,0)**2+4>=r*r:
                        state='zero'
                    elif mode=='threshold' and p<.05:
                        state='dim'
                    else:
                        c['lookups']+=1
                        if key in memo and (mode=='staleID' or memo[key][0]==footprint):
                            blocked=memo[key][1]
                            c['hits']+=1
                        else:
                            if key in memo:c['invalidations']+=1
                            blocked=bool(b and b[2]==0 and b[0]<(x-a+y-.25)/2 and (x+a+y+.25)/2<b[1])
                            memo[key]=(footprint,blocked)
                            c['updates']+=1
                        if blocked:state='opaque'
                c[state]+=1
                out=[]
                for t in (-.25,0,.25):
                    for s in (-a,0,a):
                        if state!='trace':
                            out.append(0.)
                            continue
                        c['queries']+=1
                        mid=(x+s+y+t)/2
                        T=b[2] if b and b[0]<=mid<=b[1] else 1
                        d2=(x+s-y-t)**2+4
                        out.append(p*T*max(0.,1-d2/(r*r))/d2)
                if mode=='full':ref=out
                err=sum(u!=w for u,w in zip(ref,out))
                c['wrong_samples']+=err
                c['wrong_pairs']+=int(err>0)
                rows.append((f,event,lid,g,rid,v,mode,state,sum(out),sum(ref),err))
                if mode=='safe':assert not err
                if f==7 and mode=='safe' and key==('X7','street'):
                    late=(f,footprint)
                if f==9 and mode=='safe' and key==('X7','street'):
                    assert memo[key][0]==footprint and late!=(f,footprint)
                    if late==(f,footprint):memo[key]=(late[1],True)
                    assert not memo[key][1] and sum(out)>0
                    c['late_rejected']+=1
for mode,c in stats.items():
    print(mode,dict(c))
    for lid in lights:
        sub=[z for z in rows if z[2]==lid and z[6]==mode]
        print(lid,'queries',9*sum(z[7]=='trace' for z in sub),'errors',sum(z[-1]>0 for z in sub))
assert all(stats[m]['wrong_pairs']>0 for m in ('threshold','staleID'))
with open('events.csv','w',newline='') as fp:
    csv.writer(fp).writerows([('frame','event','light','gen','receiver','wallVersion','mode','decision','sum','ref','wrongSamples'),*rows])
# Isolate ABA: same slot, position, radius, range, wall revision, different lifetime.
next_key=(late[1][0],2,*late[1][2:])
assert next_key!=late[1] and next_key[:1]+next_key[2:]==late[1][:1]+late[1][2:]
print('same pose new generation rejects old visibility key',next_key!=late[1])
