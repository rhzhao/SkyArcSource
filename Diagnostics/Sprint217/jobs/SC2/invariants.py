"""Lightweight state and vertex-origin models. Pure Python, no renderer invocation."""
import itertools
ids=frozenset(range(4))
sets=[frozenset(i for i in ids if mask&(1<<i)) for mask in range(16)]
n=0
for old,wanted,returned,job,stopped in itertools.product(sets,sets,sets,[True,False],[True,False]):
    # returned denotes successful inserts. Rejections/stale results contribute nothing.
    active=(old & wanted) | (returned & wanted)
    assert active<=wanted
    assert (len(active)==len(wanted))==(not(wanted-active))
    original=(not stopped and (job or bool(wanted-active)))
    test=(not stopped and (job or len(active)!=len(wanted)))
    assert original==test
    n+=1
print('active retained + new valid arrivals, 4 IDs, flags jobs/stopped',n)
assert len({1})==len({2}) and not {1}<={2}
assert len([1,1])!=len({1}) and set([1,1])<={1}
print('length shortcuts unsafe before retain or with duplicate candidates')
# A valid-cost case: a new near tile costs 8, the outer resident costs 7, limit=10.
# Unknown cost is allowed by first plan. A rejected near tile teaches its cost.
def plan(order,cost,limit):
    w=[]
    for k in order:
        if cost[k] is None: w.append(k)
        elif 0<cost[k]<=limit:
            limit-=cost[k]
            w.append(k)
    return w
first=plan([1,2],{1:None,2:7},10)
second=plan([1,2],{1:8,2:7},10)
assert first==[1,2] and second==[1] and 7+8>10
print('rejected near first plan',first,'then',second,'needs regeneration if no mesh carried')
# Synthesize coastal patch layouts (2 m units). Verify source positions only.
for name,patches in [('single',[(1,1)]),('block2x2',[(0,0),(0,1),(1,0),(1,1)]),
                     ('gap',[(1,1),(1,3),(2,2)]),('last',[(62,63),(63,62),(63,63)])]:
    built=set()
    hits=0
    for j,i in sorted(patches):
        for v in range(9):
            for u in range(9):
                x,z=8*i+u,8*j+v
                if u in (0,8) and v in (0,8):
                    source=(8*(i+u//8),8*(j+v//8))
                elif u==0 and (j,i-1) in built:
                    source=(8*(i-1)+8,8*j+v)
                elif v==0 and (j-1,i) in built:
                    source=(8*i+u,8*(j-1)+8)
                else: continue
                assert source==(x,z)
                hits+=1
        built.add((j,i))
    shared=sum((j,i+1) in built for j,i in built)+sum((j+1,i) in built for j,i in built)
    assert hits==4*len(built)+7*shared
    print('patch model',name,'repeatable',hits,'of',81*len(built))
