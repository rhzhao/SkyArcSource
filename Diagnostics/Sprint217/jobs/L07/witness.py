"""Synthetic dependency witness, no engine rendering or timers."""
from collections import Counter

def smooth(a,b,x):
    t=max(0,min(1,(x-a)/(b-a)))
    return t*t*(3-2*t)

def run(mode):
    stats=Counter()
    cache={}
    outputs={}
    for epoch,(label,sun,block,dist,vehicle,flash,tower,view,period) in enumerate([
      ('day',1,400,900,0,0,1,.92,'day'),
      ('low',.025,400,900,1,0,1,.02,'dusk'),
      ('leaf',.025,400,900,.5,1,1,.02,'dusk'),
      ('fade',.025,1050,2700,.5,0,1,.02,'dusk'),
      ('demolish',.025,1150,2700,0,0,0,.02,'dusk'),
      ('restore',.025,1050,2700,.5,0,1,.02,'dusk'),
      ('sunset',0,1050,2700,.5,0,1,.02,'sunset'),
      ('night',0,1050,2700,.5,1,1,.02,'night')]):
        for phase in ('dynamic','switch','stable'):
            for material,ndot in [('glassBack',-.2),('glassFront',sun),('mixedBack',-.2),('thin',-.2)]:
                mixed=material=='mixedBack'
                thin=material=='thin'
                direct=period in ('day','dusk')
                facing=max(0,ndot)
                vis=1-.94*(1-smooth(966,1150,block))*(1-smooth(2250,3250,dist))
                pen=.5 if label=='leaf' else 1
                bad=mode=='bad' and (not facing or block<=966)
                values=[]
                for light,v in [('sun',vis*pen),('car',vehicle),('flash',flash)]:
                    if light=='sun' and not direct:
                        values.append(0)
                        continue
                    if bad or (mode=='guard' and light=='sun' and not facing and not mixed and not thin):
                        stats['skip_'+light]+=1
                        values.append(0)
                        continue
                    stats['query_'+light]+=1
                    if light=='sun':
                        values.append((facing+.26*mixed+.19*thin+.4*smooth(0,.07,ndot))*v)
                    else:
                        values.append(v)
                # Synthetic hit cache, separate from receiver shadow. Fresh versions even on undo.
                f=.055+.945*(1-view)**5
                key=(epoch,material,tower,view,period,dist)
                reflection=0
                if not thin and period!='night' and not bad:
                    if mode=='guard' and phase!='dynamic':
                        stats['lookup']+=1
                        reflection=cache[key]
                    else:
                        stats['mirror']+=1
                        reflection=(.25+(.965-.25)*f)*(.12+tower*.52*(1-smooth(2350,3200,dist)))
                        if mode=='guard':
                            if epoch>0:
                                stats['invalidated']+=int(cache.pop((material,'active'),None)!=key)
                            cache[(material,'active')]=key
                            cache[key]=reflection
                            stats['writes']+=1
                values.extend([reflection,0 if bad or thin or period=='day' else (.45 if period=='night' else .33*(1-f))])
                outputs[label,phase,material]=tuple(values)
    return outputs,stats

ref,counts=run('forced')
print('forced',dict(counts))
for mode in ('guard','bad'):
    out,counts=run(mode)
    errors=Counter(name for key in ref for name,x,y in zip(('sun','car','flash','reflection','lamp'),ref[key],out[key]) if x!=y)
    fails=[key for key in ref if ref[key]!=out[key]]
    print(mode,dict(counts),len(fails),'of',len(ref),'wrong receivers',dict(errors),'wrong channels',sum(errors.values()))
    assert (out==ref)==(mode=='guard')
    for label,mat in [('low','glassFront'),('leaf','mixedBack'),('night','glassBack')]:
        k=(label,'dynamic',mat)
        print(k,ref[k],out[k])
# Out of order tower completion, ABA and current result
for guard in (True,False):
    published=None
    wrong=reject=0
    for target,job in [(4,3),(4,4),(5,5),(5,3),(5,4)]:
        if guard and job!=target:
            reject+=1
            continue
        published=job
        wrong+=published!=target
    print('epoch check',guard,'reject',reject,'wrong writes',wrong,'final',published)
    assert (wrong,published)==((0,5) if guard else (3,4))
