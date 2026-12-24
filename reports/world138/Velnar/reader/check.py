"""Cross-check chronology, coastlines, street labels, city bridges and the reclaimed island."""
from pathlib import Path
import sys,json
import numpy as np
root=Path(__file__).resolve().parents[1]
terrain=root/'terrain' if (root/'terrain').exists() else root.parents[2]/'.local/north138'
q=json.loads((Path(sys.argv[1]) if len(sys.argv)>1 else root/'plan.json').read_text())
a,b,w=[np.fromfile(terrain/k,'<f4').reshape(3073,-1) for k in ('base','modern','water')]
r=np.loadtxt(terrain/'river.csv',delimiter=',',skiprows=1)/16+1536
assert len(r)==452 and np.all(np.diff(r[:,0])>0)
assert (a[450:2740,0]>w[450:2740,0]).all()
assert (a[1811:2037,1563:1636]<0).all()
assert 3.85<np.count_nonzero((b>w)&(a<=w))*.016**2<3.9
stops=[0,300,600,900,1200,1250,1300,1350,1400,1450,1460,1470,1480,1490,1500]
assert len(q['periods'])==14
count=connections=0
for i,p in enumerate(q['periods']):
    assert int(p['regional_plate'])==2*i+1 and int(p['local_plate'])==2*i+2
    assert bool(p['use_modern'])==(i==13)
    assert str(stops[i]+1) in p['years'] and str(stops[i+1]) in p['years']
    reg=p['regional']
    assert any(v['id']=='Aernova' for v in reg['settlements'])==(i==13)
    land=b if i==13 else a
    for v in reg['settlements']:
        pt=q['places'][v['id']];x,y=pt['x'],pt['y']
        assert land[y,x]>w[y,x],(p['id'],v)
    for v in p['local']['markers']:
        x,y=v['x'],v['y']
        assert land[y,x]>w[y,x],(p['id'],v)
        count+=1
    for v in p['local']['bridges']:
        p1,p2=v['pts']
        for x,y in (p1,p2):assert land[y,x]>w[y,x],(p1,p2)
        if p1[0]>=r[0,0]:
            assert (p1[1]-np.interp(p1[0],*r.T))*(p2[1]-np.interp(p2[0],*r.T))<0,v
        connections+=1
    for route in p['local']['paths']:
        if route['type'] in ('airport','pipe'):continue
        for start,end in zip(route['pts'],route['pts'][1:]):
            x,y=np.rint(np.linspace(start,end,1024)).astype(int).T
            assert np.min(land[y,x]-w[y,x])>0,(i,start,end)
    for f in p['local']['ferries']:
        for start,end in zip(f['pts'],f['pts'][1:]):
            x,y=np.rint(np.linspace(start,end,1024)).astype(int).T
            assert np.max(land[y,x])<=0,(i,start,end,np.max(land[y,x]))
print('All 14 periods passed,',count,'local land markers,',connections,'bridge placements. All ferry lines stay in water.')
