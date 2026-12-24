"""Consistency gates, minimum shared-edge denominator, receipt and replay check."""
from coverage import *
from register import nums
def common():
    s=fx.load()
    _,g,a,mids=geometry(s)
    group={'ExactBoth':subdivide(g,a,mids['Exact'],True)}
    for label in ['Clip','World']:
        for both in [False,True]:
            group[label+('Both'if both else 'One')]=subdivide(g,a,mids[label],both)
    ok=coherent(g,a)
    for alt in group.values():ok&=coherent(alt,a)
    # Use one and the same nonfolded denominator on each row. All events remain
    # quad-local to separate shared edge changes from visibility interference.
    rows=[];ex=[]
    for i,at in enumerate(AT):
        base=raster_result(g,at)
        for name,cand in group.items():
            b=raster_result(cand,at)
            rows.append(edge_stats(base,b,s,a,ok,name,i,ex))
    assert len(set(r[4]for r in rows))==1
    assert all(r[7]==r[8]==r[9]==0 for r in rows if r[0].endswith('Both'))
    return rows
def validate():
    assert Path.cwd().parent==K and verify()==Path('inputs.sha256').read_text()
    pins={J/'data/draws.csv':'6230b04f0fd2a7d2b41804004fbe1389ef784de4f077640e8442e46a44be47be',
        D3/'boundaries.csv':'713527928275356cea4054353774c2ec99d305a9a34a36a103801507e9e8ec48',
        D2/'frames.csv':'3bf423dfb4764b6e2a305345f00f3a3521eac859b1da737ea863c3d1588eaed4'}
    for path,h in pins.items():assert sha(path)==h
    for file in ['host.sha256','ff.sha256']:
        for line in Path(file).read_text().splitlines():
            h,p=line.split('  ',1)
            assert sha(Path(p))==h
    d2={int(r['serial']):r for r in read(D2/'frames.csv')}
    d3={int(r['serial']):r for r in read(D3/'boundaries.csv')}
    center=read(Path('center.csv'))
    assert len(center)==503
    order=FIX+[s for s in sorted(d2) if s not in FIX]
    assert [int(r['serial'])for r in center if r['arm']=='F']==order
    costs={(int(r['serial']),r['arm']):r for r in read(Path('cost.csv'))}
    x=defaultdict(dict)
    for r in center:
        sn=int(r['serial']);arm=r['arm']
        x[sn][arm]=r
        assert nums(r,'coverage_diff owner_diff tag_diff depth_bit_diff')==(0,0,0,0)
        a=costs[sn,arm if arm!='F2'else 'F']
        assert nums(r,'draws triangles')==nums(a,'draws triangles')
        assert nums(r,'centers equal_depth_writes occupied')==nums(x[sn]['F'],'centers equal_depth_writes occupied')
    for sn,arms in x.items():
        assert list(arms)==['F','F2']+(['S1','S10']if sn in FIX else[])+['ST']+(['SQ']if sn==325 else[])+['W0']
        assert nums(arms['W0'],'draws triangles excluded_clipped_away')==nums(d2[sn],'kept_draws kept_tris skip_tris')
        assert nums(arms['F'],'draws triangles')==nums(d2[sn],'draws tris')
        assert nums(costs[sn,'ST'],'delta triangles local_primitive_id_changed')==nums(d3[sn],'new_boundaries triangles local_ordinal_changed_triangles')
        for split in ['S1','S10','ST']:
            assert nums(costs[sn,split],'triangles index_payload_bytes')==nums(costs[sn,'F'],'triangles index_payload_bytes')
    full=[tuple(map(int,r.values()))for r in read(D3/'expected_f.csv')]
    kept=[tuple(map(int,r.values()))for r in read(Path('expected_w0.csv'))]
    masks={nums(r,'serial page first end')for r in read(D2/'skip_mask.csv')}
    approved=[r for r in full if r[:4]not in masks]
    assert len(approved)==len(kept)==3181
    for a,b in zip(approved,kept):
        assert a[:8]+a[9:]==b[:8]+b[9:]
    # An intentional shifted inner boundary passes flattened-stream equality,
    # yet fails the intended dose. Both checks are necessary.
    src=[tuple(map(int,r.values()))for r in read(Path('325-F.csv'))]
    ref=[tuple(map(int,r.values()))for r in read(Path('325-ST.csv'))]
    mutated=list(map(list,ref))
    a,b=mutated[1:3]
    a[3]+=3;a[6]+=3;a[7]+=1
    b[2]+=3;b[5]+=3*b[4];b[6]-=3;b[7]-=1
    assert check(mutated,src)=='ok'
    assert [tuple(r)for r in mutated]!=ref
    draws=[r for r in read(J/'data/draws.csv')if r['serial']=='325']
    dropped=[r for r in draws if nums(r,'serial page first_index end_index')in masks]
    vv=sum(int(r['additional_distinct_vertices'])for r in draws)
    gone=sum(int(r['additional_distinct_vertices'])for r in dropped)
    assert len(dropped)==5 and vv==12805035 and gone==59997
    host=read(Path('host-context.csv'))
    total=lambda data,k:sum(int(r[k])for r in data)
    assert [int(r['host_changed'])for r in host]==[183,474,1123,332,0]
    assert total(host,'covered')==2105 and total(host,'grid_owner_changed')==3
    ff=read(Path('ff-points.csv'))
    assert len(ff)==11 and all(int(r['tag'])==32 and int(r['draw0'])==7 for r in ff)
    keys=['draws','triangles','index_payload_bytes','local_primitive_id_changed','draw_ordinal_changed']
    sums={label:{arm:{k:sum(int(costs[s,arm][k])for s in serials)for k in keys}for arm in ('F','S1','S10','ST','W0')}
          for label,serials in [('all123',order),('fixed5',FIX),('town60',range(289,349)),('east60',range(520,580))]}
    hvals={k:total(host,k)for k in host[0] if k not in ('serial','max_channel')}
    n=json.loads(Path('projection.json').read_text())['quad_pairs']
    receipt=dict(cpu_center_rows=len(center),cpu_frames=len(x),D2_W0_skips=len(masks),D2_W0_unchanged_kept=len(approved),
        D2_W0_rejected_triangles=total(center,'excluded_clipped_away'),D3_ST_input_draws=len(full),
        D3_shifted_control=dict(original_boundary=ref[1][3],changed_boundary=a[3],flattened_equal=True,exact_tile_manifest_equal=False),
        logical_cost=sums,vertices325=dict(F=vv,W0=vv-gone,ST=vv,SQ=vv,SQ_across_draw_extra_refs=2),
        layout_if_packed=dict(extra_vertices=n,extra_vertex_payload=n*24,extra_index_bytes_single=n*12,extra_index_bytes_both=n*24),
        host_registration=hvals,F_unstable=dict(positions=[524,558],changes=len(ff),min_depth_ulp=min(int(r['ulp_gap'])for r in ff)),
        verdict='CPU-only facade identity passed. Existing r2b TILE readbacks failed. 524/558 r2c same-F results incomparable. No hardware promotion.')
    return receipt
def main():
    assert Path.cwd().parent==K
    r=validate()
    rows=common()
    table('shared.csv','case,sample,u,v,coherent_pairs,base_quad_samples,new_quad_samples,gap,extra,overlap,scene_coverage_diff,scene_source_winner_diff',rows)
    dump('receipt.json',r)
    print('PASS exact D2 and D3 cross-validation, 503 center rows, 25 shared-edge rows, registered host checks, logical costs.')
if __name__=='__main__':main()
