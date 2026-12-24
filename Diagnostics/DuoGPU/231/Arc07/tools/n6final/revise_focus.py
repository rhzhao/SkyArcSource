from pathlib import Path
import hashlib
here=Path(__file__).resolve().parent
s=(here.parent/'norm6/focus2.py').read_bytes()
assert hashlib.sha256(s).hexdigest()=='bf556a7f11266121f19417fbc04561a979d58bad76a8a99d97024c1be275cc55'
t=s.decode()
def fix(a,b,n=1):
 global t
 assert t.count(a)==n,(a,n,t.count(a))
 t=t.replace(a,b)
fix("'norm6-", "'n6final-",2)
fix("def check():","""def changed_bucket(va,vb,g,t):
 if va!=vb:return 'changed_one_side'
 if not va:return 'changed_neither'
 if g!=t:return 'changed_class_shifted'
 return 'changed_'+g
def combined(prior,subsets):
 result=set(prior)
 for u in subsets:result.update(u)
 return result
def check():
 assert combined({1},[{2,3},{2,4}])=={1,2,3,4}
 assert changed_bucket(True,False,'inside','not_in_rect')==changed_bucket(False,True,'not_in_rect','inside')=='changed_one_side'
 assert changed_bucket(True,True,'diagonal','inside')==changed_bucket(True,True,'inside','diagonal')=='changed_class_shifted'
 assert changed_bucket(False,False,'','')=='changed_neither'
 assert changed_bucket(True,True,'inside','inside')=='changed_inside'""")
fix("\nfor r in runs:\n for i in range(1 if pilot else 4):", """
# Always extract the same footprint from all repetitions.
active=combined(wk.keys(),(find(get(f,r,i,'a')[:,:,0])for r in runs for i in range(1 if pilot else 4)))
assert len(active)<2048,'unexpected membership change; abort without dropping any point'
for r in runs:
 for i in range(1 if pilot else 4):""")
fix("  active=set(target)|wk.keys();assert len(active)<2048,'unexpected membership change; keep raw data and investigate without censoring'","  assert set(target)<=active")
fix("for label,pairs in groups.items():","""fourth=[]
for label,pairs in groups.items():""")
fix("  for p in detail[l].keys()|detail[r].keys():","""  counts=Counter()
  assert detail[l].keys()==detail[r].keys()==active
  for p in sorted(active):""")
fix("    assert e['mask']==('+'.join(diff)or 'all-recorded-equal')","    assert e['mask']==('+'.join(diff)or ('all-recorded-equal' if (u[0] or v[0]) else 'no-stamp-both'))")
fix("   if ed and va and vb and g==t:sets['changed_'+g].add(p)","""   if ed:sets[changed_bucket(va,vb,g,t)].add(p)
   counts.update(points=1,main=int(ct),fields=int(ed),coincident=int(ct and ed),membership_shift=int(va!=vb),class_shift=int(va and vb and g!=t))""")
fix(" for t in ('examined both","""  fourth.append(dict(group=label,left=l,right=r,includes_fourth=int(l.endswith('_3')or r.endswith('_3')),**counts))
 assert combined(set(),(u for name,u in sets.items()if name.startswith('changed_')))==sets['fields']
 for t in ('examined both""")
fix("changed_incomplete').split()","changed_incomplete changed_one_side changed_neither changed_class_shifted').split()")
fix("if compare:write('changed',compare)","if compare:write('changed',compare)\nif fourth:write('repetitions',fourth)")
(here/'focus.py').write_text(t)

