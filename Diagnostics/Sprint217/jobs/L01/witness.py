from ctypes import c_float
from collections import Counter
from pathlib import Path
F=lambda x:c_float(x).value
S=Path(__file__).resolve().parents[2]/'proof/M03stable/src/graphics/shaders'
for f,needle in [('scene','let stone=land_radiance(finish,p,n,dist,light*vis'),('radiance','ambient*=1.-.26*(1.-sat(skyVis))'),('sun','let limit=1150.;')]:
    assert needle in (S/(f+'.wgsl')).read_text()
def smooth(a,b,x):
    y=F(min(1,max(0,(x-a)/(b-a))))
    return F(y*y*(3-2*y))
def red(v,d,w):
    # n.y=0, negative or tangent incidence, dry, no AO, jet=contact=1
    sky=F(.149+.008*w)
    a=F(.53*sky+.038)
    if d<1550:
        fill=F(.66*sky+(.26*v)*(1+.05*w-.66*sky))
        a=F(a+.234*fill*.29*(1-smooth(740,1550,d))/(1+10*.026))
    a=F(a*.84)
    if w<.5:a=F(a*(1-.51))
    a=F(a*(1-.26*(1-v)*.46))
    return F(.75*max(.036,a))
events=[('offscreen',500),('move',1058),('demolish',1150),('restore',500)]
modes=('full','safe','skip0','skip1','killAll')
calls={k:Counter() for k in modes}
wrong=Counter()
rows=0
for w in (1.,.25):
 for ndl in (-.5,0.):
  for d in (600,1550,2750,3250):
   for t,(name,h) in enumerate(events):
    rows+=1
    for mode in modes:
        ask=mode=='full' or (mode=='safe' and d<3250)
        if ask:
            calls[mode]['sun']+=1
            city=F(1-.94*(1-smooth(966,1150,h))*(1-smooth(2250,3250,d)))
        else: city=float(mode in ('safe','skip1'))
        v=F(.95*city)
        out=[red(v,d,w)]
        for key,power in [('headlight',[0,.4,.6,0][t]),('flash',float(t==1)),('blast',[0,1,.5,.25][t])]:
            if power and mode!='killAll':calls[mode][key]+=1
            out.append(0 if mode=='killAll' else F(power*.8))
        if mode=='full':ref=out
        else: wrong[mode]+=int(out!=ref)
        if ndl==-.5 and w==.25 and d in (600,1550) and mode in modes[:4]:
            print(name,d,mode,'red',out[0])
print('rows',rows)
for k in modes:print(k,dict(calls[k]),'wrong rows',wrong[k])
assert wrong['safe']==0 and wrong['skip0'] and wrong['skip1']
# delayed moving blocker result after deletion and after restoring old geometry
for epoch in (2,3):
    pending=(1,events[1][1])
    current=events[epoch][1]
    accepted=pending[0]==epoch
    assert not accepted and pending[1]!=current
    print('epoch',epoch,'reject',pending,'retain',current)
