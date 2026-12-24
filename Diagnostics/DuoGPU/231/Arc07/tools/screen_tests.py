import sys,copy
from pathlib import Path
p=Path(__file__).resolve().parents[1];sys.path.insert(0,str(p))
import adjudicate2 as u
def refs(*l):return [dict(meta=dict(name=n))for n in l]
def grid(names,values,m=2):
 x=[dict(left=n,right=y,paired_delta=s,role='primary',rank_eligible=s is not None) for y,q in values.items() for n,s in zip(names,q)]
 x+=[dict(left=n,right=l,paired_delta=m,role='drift',match=True) for n in names for l in names if n<l]
 return u.drift(x,refs(*names))
f=['02','09']
assert not grid([],{} )['ranked']
assert grid(f,{'03':[None,18.5]})['eligible_status']['03']=='low-confidence'
assert grid(f,{'03':[None,1.8]})['eligible_status']['03']=='unconfirmed-repeat-needed'
assert grid(f,{'03':[None,.4]})['eligible_status']['03']=='single-under-threshold'
assert grid(['01','02','09'],{'03':[None,18.5,17.]})['ranked']==['03']
assert not grid(f,{'03':[15.,13.],'06':[14.5,12.5]})['ranked']
assert not grid(f,{'03':[15.,13.],'06':[14.5,13.5]})['ranked']
assert not grid(f,{'03':[1.1,.96]},.1)['ranked']
assert grid(f,{'03':[15.,13.],'06':[5.,4.]})['ranked']==['03','06']
a=u.detail(u.a.take('02-f'));z=copy.deepcopy(a)
z['meta']['selected_sha']='false'
try:u.detail(z)
except RuntimeError:pass
else:raise AssertionError('sha spoof')
z=copy.deepcopy(a);z['meta']['mode']='no-planar'
r=z['windows']['town'];r['planar']=0;r['planar_skipped']=r['frames']-1
assert 'planar-mixed' in u.comp(a,z,'town')['reason']
r['planar_skipped']+=1
assert u.comp(a,z,'town')['match']
r['entry_overlap']=not r['entry_overlap']
assert u.comp(a,z,'town')['match'] and 'gpu-entry-overlap' in u.comp(a,z,'town')['warning']
print('13 independent adversarial/control fixtures on frozen 231 + logical cases: OK')
