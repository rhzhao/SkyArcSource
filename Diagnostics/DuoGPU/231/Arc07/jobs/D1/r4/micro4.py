"""Artificial pixel square rescan. No depth attribution, native hit or inference about the sampling pattern."""
from replay4 import *
from terrain import src,piece,exact
import zlib
def generate():
    a=src(T/'scan.rs');pr=src(T/'probe.rs')
    src0='include!("'+str(J/'project.rs')+'");\n'
    src0+=piece(a,'struct Frame {', 'impl Frame {').replace('"pixels.csv"', '"targets.csv"')
    src0+='include!("'+str(Q/'micro4.rs')+'");\n'
    pr=exact(pr,'include!("scan.rs");',src0)
    return pr.replace('"view_check.csv"','"micro_views.csv"').replace('"geo.csv"','"micro_geo.csv"').replace('"count.csv"','"micro_counts.csv"')
def dtype():
    d=np.dtype([('z','<u4'),('first','<u4'),('page','u1'),('draw','u1'),('tag','<i2'),('tied','<u2'),('layers','<u2')])
    assert d.itemsize==16
    return d
def ident(v):
    return '' if not v['page']else f"facade/{v['page']}/{v['draw']}/{v['first']}@{v['tag']}"
def unpack():
    raw=np.frombuffer(zlib.decompress(Path('micro.bin.z').read_bytes()),dtype=dtype()).reshape(-1,257,257)
    assert len(raw)==33
    return raw
def analyze():
    target={xy(r):r for r in read('all_points.csv')}
    centers={xy(r):r for r in read('centers.csv')}
    sides={xy(r):r for r in read('occlusion.csv')}
    center_events=defaultdict(set);ahead=defaultdict(set)
    for r in read('layers.csv'):
        if r['geometry'].startswith('facade/'):
            center_events[xy(r)].add(r['geometry']+'@'+r['tag'])
    raw=unpack()
    axis=np.arange(-128,129,dtype=np.int32)
    dx,dy=np.meshgrid(axis,axis)
    steps=np.maximum(abs(dx),abs(dy))
    distance=dx*dx+dy*dy
    summary=[];shifts=[];flips=[]
    for row in read('micro_keys.csv'):
        s,x,y=q=xy(row);r=centers[q]
        tile=raw[int(row['position0'])];center=tile[128,128]
        isglass=(tile['page']!=0)&np.isin(tile['tag'],[32,37,63])
        material=tile['page']!=0
        active=material&~isglass
        same=(tile['page']==center['page'])&(tile['first']==center['first'])
        if s==523 and (x,y)==(936,207):
            assert not material.any()
        else:
            assert ident(center)==r['model_first']+'@'+r['tag']
            assert int(center['z'])==int(r['z_bits'])
        assert int(center['layers'])==int(sides[q]['facade_n'])
        assert not int(center['tied'])
        fields=[]
        for name,condition in [('other_facade',active),('different_primitive',~same),('vacant',~material),('tied',tile['tied']!=0)]:
            if condition.any():
                v,u=np.unravel_index(np.argmin(np.where(condition,distance,2**29)),tile.shape)
                best=tile[v,u];hit=ident(best)
                flips.append((*q,r['family'],name,int(condition.sum()),steps[condition].min()/256,
                              np.sqrt(distance[v,u])/256,dx[v,u]/256,dy[v,u]/256,hit,
                              int(bool(hit)and hit not in center_events[q]),int(best['z'])))
                fields.extend([steps[condition].min()/256,hit])
            else:fields.extend(['',''])
        for r0 in (1,4,16,32,64,128):
            test=steps<=r0
            shifts.append((*q,r['family'],r0,r0/256,int(test.sum()),*(int((mask&test).sum()) for mask in
                           (same,isglass,active,~material,tile['tied']!=0))))
        summary.append((*q,r['family'],ident(center),int(isglass.sum()),int(active.sum()),int((~material).sum()),int((tile['tied']!=0).sum()),*fields))
    table('micro.csv','serial x y family center glass_count other_count empty_count tie_count min_other_linf_px nearest_other_l2 min_change_linf_px nearest_change_l2 min_empty_linf_px empty_label min_tie_linf_px nearest_tie_l2',summary)
    table('micro_shifts.csv','serial x y family radius_steps radius_px probes same_primitive glass other_facade empty tied_front',shifts)
    table('micro_counterexamples.csv','serial x y family condition probes first_linf_px nearest_l2_px dx_l2_px dy_l2_px nearest_label_l2 absent_at_center z_bits',flips)
    print('micro 257 squared times',len(raw),'all-center identity and layer matches')
    print('closest sampled non-glass by family',[(k,min((r[6]for r in flips if r[3]==k and r[4]=='other_facade'),default=None))for k in ('same','alt','prior','repeat')])
def run_micro(name):
    guard()
    table('targets.csv','serial x y',sorted(map(xy,read('all_points.csv'))))
    digest(Q/'micro4.rs')
    path=Q/'tmp'/('micro_'+name+'.rs')
    with path.open('x')as f:f.write(generate())
    cpu('pixel',path,name)
    assert read('micro_geo.csv')==read('geo.csv')
    assert read('micro_views.csv')==[r for r in read('view_check.csv')if int(r['serial'])in {xy(k)[0]for k in read('all_points.csv')}]
    analyze()
    store('micro.sha256')
if __name__=='__main__':run_micro(sys.argv[1])
