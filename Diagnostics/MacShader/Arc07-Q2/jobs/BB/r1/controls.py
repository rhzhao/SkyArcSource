"""Symbolic only. Test F-vs-FB branch ordering and proposal contracts.
No shading, render or devices. python3 -B controls.py [--check]"""
import itertools,struct,sys,json
from pathlib import Path
import numpy as np
assert __debug__
def points(v):
    x=np.float32(v)
    return {float(x),float(np.nextafter(x,np.float32(-np.inf))),float(np.nextafter(x,np.float32(np.inf)))}
def classify(raw,ny,fb=False,mut=''):
    k=round(raw)
    r=k if mut=='round_everything' else raw
    direct=k in (32,37,63)
    if 47<=r<=53 and r in (51,52,47,53,49):return ('emission',int(r))
    if fb and (direct or k==59):return ('glass',k,(k==37 or (k==59 and mut!='drop_curtain_gain')))
    if r in (33,34,35):return ('trim',int(r))
    if 38<=r<=45 or k==64:return ('wall',39 if k==64 and mut!='lose_64_alias' else r)
    if 54<=k<=60:
        if k==59:return ('glass',k,True)
        return ('tile' if k==60 else 'pane',k)
    if direct:return ('glass',k,k==37)
    contact=(24<=r<=28)or r in (46,48)
    vertical=1<=k<=5 and (abs(ny)<float(np.float32(.58)) if mut!='widen_normal' else abs(ny)<=float(np.float32(.58)))
    early=vertical or ((r if mut!='round_31_exit' else k)==31)
    return ('paving',k,contact,early)
def trace(route,a,mut=''):
    # Tokens represent order, arguments and counters. They never evaluate a colour.
    def light(source):
        return ('ground_radiance',source,'p72','normal','dist','light*vis',3.5,'paint.xyz',1.,1.)
    def occ(source):
        return ('occlusion.y',source)
    def air(source):
        return ('tonemap',('fog','s22.p',source))
    ready=True
    if a[0]=='wall':
        c=('wall_finish',a[1])
        if route=='W':ready=False
        else:c=occ(light(c))
    elif a[0]=='paving':
        c=('district_paving',a[1])
        if a[2]:c=('street_contact',c)
        ready=a[3]
    else:c=('original_radiance',a)
    if route=='Mist':
        if not ready:c=occ(light(c))
        elif mut=='relight':c=occ(light(c))
        return air(c)
    if ready:return air(c)
    if mut=='double_occlusion' and a[0]=='wall':c=occ(c)
    return air(occ(light(c)))
x=sorted(set.union(*(points(k*.5) for k in range(0,137))))
y=sorted(set.union(*(points(k) for k in [-.58,0,.58])))
mutants={k:0 for k in ('round_everything','drop_curtain_gain','lose_64_alias','widen_normal','round_31_exit','double_occlusion','relight')}
probes={key:0 for key in ('emission','glass','wall','trim','tile','pane','paving')}
for raw,ny in itertools.product(x,y):
    f=classify(raw,ny)
    assert f==classify(raw,ny,True)
    probes[f[0]]+=1
    ref=trace('F',f)
    assert ref==trace('W',f)==trace('Mist',f)
    for mut in mutants:
        alt=classify(raw,ny,True,mut)
        variant='Mist' if mut=='relight' else 'W'
        mutants[mut]+=trace(variant,alt,mut)!=ref
assert min(probes.values())>0 and min(mutants.values())>0
record=dict(raw_values=len(x),ny_values=len(y),cases=len(x)*len(y),class_counts=probes,mutations_detected=mutants)
p=Path(__file__).with_name('controls.json')
text=json.dumps(record,indent=2)+'\n'
if '--check' in sys.argv:assert p.read_text()==text
else:p.write_text(text)
print(text,end='')
