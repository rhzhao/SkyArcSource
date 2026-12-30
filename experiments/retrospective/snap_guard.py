"""Retrospective guard check, no device, image, or renderer calls.
Inspect only position, relative eye, time slot, mode and submission labels from 373.
Distance to nearest 120 m grid plane along each light axis is a lower bound for any
integer snap. No attempt to reconstruct the actual depth redraws or a frame rate.
"""
from pathlib import Path
import os, collections, csv, math, statistics
V=Path(os.environ["SKYARC_STUDY_ROOT"])
D=V/'Diagnostics/Dusk364'
B=V/'Workspace/SkyArc-Dev338/graphics/src'
A=V/'Deliveries/Arc07-Dusk364'
checks={'world/lighting/period.rs':['[-0.46, 0.162, -1.]','sun: LOW_SUN'],
        'apple/frame.rs':['a.dot(eye) / step','round_ties_even() * step'],
        'apple/scene.rs':['leaf_center(time.sun(), absolute, 120.)','let absolute = s.p + eye;','time == TimeOfDay::Day && specialized && clear_contract'],
        'apple/cadence.rs':['self.pos = v.pose.p.to_array()','self.eye = v.eye.to_array()'],
        'apple/j_leaf.rs':['(dot(a, absolute) - center[j]).abs() <= 6.25','const PAD: f64 = 140.']}
for f,needles in checks.items():
    src=(B/f).read_text()
    assert all(n in src for n in needles),f
def dot(a,b): return sum(x*y for x,y in zip(a,b))
def cross(a,b): return tuple(a[i-2]*b[i-1]-a[i-1]*b[i-2] for i in range(3))
def unit(a): return tuple(x/math.sqrt(dot(a,a)) for x in a)
sun=unit((-.46,.162,-1.))
r=unit(cross(sun,(0.,1.,0.)))
axes=(r,cross(r,sun),sun)
assert all(abs(dot(a,b)-float(i==j))<1e-10 for i,a in enumerate(axes) for j,b in enumerate(axes))
def rows(p):
    with p.open(encoding='utf-8-sig') as f:
        yield from csv.DictReader(f)
groups=collections.defaultdict(list)
for p in sorted((D/'flights/b373').glob('*/data/cadence.csv')):
    name=p.parts[-3].split('-')[1]
    for row in rows(p):
        if row['event']!='submitted' or row['period']!='1':continue
        assert [row[k] for k in ('build','weather','view','quality','t2','rt','clear_pair')]==['373','0','0','1','1','1','1']
        eye=tuple(float(row[k])+float(row['eye_'+k]) for k in 'xyz')
        assert all(math.isfinite(x) and abs(x)<32768 for x in eye)
        q=[dot(a,eye) for a in axes]
        snap=tuple(round(x/120.)*120 for x in q)
        miss=[abs(x-s) for x,s in zip(q,snap)]
        groups[(name,int(row['marker']))].append((int(row['submission']),max(miss),max(miss[:2]),snap))
assert {k:len(v) for k,v in groups.items()}=={('n373L',0):2030,('n373D',0):1015,('f373R',22):194,('f373R',24):169}
peaks={(y['tag'][4:],int(y['marker']),int(y['peak'])) for y in rows(A/'四拍回调-峰值.csv')
       if y['tag'][:3]=='373' and y['period']=='1' and y['all_five']=='1' and y['pref']=='60'}
assert len(peaks)==37
if __name__=='__main__':
    print('tag marker n min3 median3 max3 <=6.25 <=6.50 minXY estimated_snap_transitions peak_separation')
    total=passed=0
    for (name,marker),g in groups.items():
        total+=len(g)
        d=[a[1] for a in g]
        passed+=sum(x<=6.25 for x in d)
        changes=[b[0] for a,b in zip(g,g[1:]) if a[0]+1==b[0] and a[3]!=b[3]]
        closest=[min((abs(k-j) for k in changes),default=None) for n,m,j in peaks if (n,m)==(name,marker)]
        print(name,marker,len(g),*[round(x,4) for x in (min(d),statistics.median(d),max(d))],
              sum(x<=6.25 for x in d),sum(x<=6.50 for x in d),round(min(a[2] for a in g),4),len(changes),
              'four',len(closest),'same',closest.count(0),'within2',sum(x is not None and x<=2 for x in closest))
    print('all dusk 373 submitted',total,'pass 3-axis residual alone',passed,'other guards not evaluated')
