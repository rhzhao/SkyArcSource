"""Distinguish source, submitted and stamped counts. Local paired-lane controls."""
from census import *
def do_it():
    cap=Capture('repeat')
    g='obs4-W'
    geo=Geom()
    material={(int(r['serial']),int(r['tag'])):r for r in csvrows(R/'repeat-material.csv')}
    rows=[];distribution=[]
    n={int(t):0 for t in np.flatnonzero(geo.distribution)}
    for s in cap.serials:
        counters=np.zeros(256,np.int64)
        low,high=geo.spans(cap.cmd[s])
        for a,b in zip(low,high):
            counters+=np.bincount(geo.tag[a:b],minlength=256)
        assert not counters[127:].any()
        for k in n:
            r=material[s,k]
            assert int(r['triangles'])<=int(counters[k])
            rows.append(dict(serial=s,tag=k,submitted=int(counters[k]),distinct_triangles_stamped=int(r['triangles']),
                              surviving_samples=int(r['stamps']),glass_flag=int(r['observed_glass'])))
            n[k]+=int(counters[k])
    for k in n:
        where=np.flatnonzero(geo.tag==k)
        pages=' '.join(str(x) for x in np.unique(where>>19))
        vals=[v for v in rows if v['tag']==k]
        distribution.append(dict(tag=k,pages=pages,source_triangles=len(where),submitted=n[k],
              distinct_triangle_frame_pairs=sum(r['distinct_triangles_stamped'] for r in vals),
              surviving_samples=sum(r['surviving_samples'] for r in vals),glass_flag=sum(r['glass_flag'] for r in vals)))
    assert sum(n.values())==67400831
    assert geo.distribution[64]==26 and n[64]==0
    publish('source_tag_by_frame.csv',rows)
    publish('source_tag_totals.csv',distribution)
    # Compare actual horizontal and vertical neighbours. They are not proof
    # of the helper lanes used by the hardware derivative operation.
    classified={(int(r['x']),int(r['y'])):int(r['main_changed']) for r in csvrows(R/'repeat-events.csv') if r['serial']=='558'}
    faces={int(r['key_low24'],16):int(r['face1']) for r in csvrows(R/'receiver_sources.csv') if r['page']=='7'}
    assert set(faces.values())=={43238,43256}
    keys=cap.raw(g,558,0,'a')[:,0].reshape(H,W)
    qualifies=np.isin(keys&GEO,list(faces))
    y,x=np.nonzero(qualifies)
    compare=[]
    for a,b in zip(y.tolist(),x.tolist()):
        k=int(keys[a,b])
        pair=[int(keys[a,b^1]),int(keys[a^1,b])]
        reason={1:'both',0:'aux_only',-1:'neither'}[classified.get((b,a),-1)]
        compare.append(dict(x=b,y=a,case=reason,key=hx(k),same_face=faces[k&GEO],horizontal=hx(pair[0]),vertical=hx(pair[1]),
                       horizontal_cross=int(k!=pair[0]),vertical_cross=int(k!=pair[1]),
                       cross_either=int(any(k!=u for u in pair)),
                       foreign_face=int(any(faces.get(u&GEO)!=faces[k&GEO] for u in pair)),
                       foreign_mat_or_empty=int(any(u==0 or ((u>>24)&MAT)!=32 for u in pair))))
    totals={}
    for name in ('both','aux_only','neither'):
        sel=[r for r in compare if r['case']==name]
        totals[name]=dict(pixels=len(sel),quads=len(set((r['x']//2,r['y']//2) for r in sel)),
                **{k:sum(r[k] for r in sel) for k in ('horizontal_cross','vertical_cross','cross_either','foreign_face','foreign_mat_or_empty')})
    assert totals['both']['pixels']==8 and totals['aux_only']['pixels']==29
    print(totals)
    if '--trial' in sys.argv:return
    publish('neighbours558.csv',compare)
    finish('material_support.json',totals)
if __name__=='__main__':do_it()
