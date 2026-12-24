"""Fail-closed self-tests, intentionally retaining counterexamples to sparse inference."""
from replay4 import *
import micro4
import zlib,io
def lookup(name):
    rows=read(name+'.csv')
    out={xy(r):r for r in rows}
    assert len(out)==len(rows)
    return out
def check():
    guard()
    # Verify inherited geometry inputs from the older manifests as well as freshly used direct files.
    before={}
    for f in ('build','terrain','other','grove'):
        src=T/'proof'/(f+'.sha256');digest(src)
        for line in src.read_text().splitlines():
            stamp,key=line.split('  ',1)
            if not key.startswith(('228/','231/Arc07/tools/')):continue
            if key not in before:before[key]=digest(R/key)
            assert before[key]==stamp
    assert 'if (((material_1 == 32.0) || (material_1 == 37.0)) || (material_1 == 63.0))'in G.read_text()
    # Pinned snapshots, original draws, actual tile selection and direct geometry byte checks.
    assert len(read('cameras.csv'))>100 and len(read('series.csv'))==26
    streams=read('stream.csv')
    assert len(streams)==265 and all(nums(r,'uploads charged')==nums(r,'prior_n prior_bytes')for r in streams)
    assert sum(int(r['length'])for r in read('series.csv'))==1678
    frames=read('actual_views.csv')
    assert len(frames)==120 and sum(int(r['drawn'])for r in frames)==2630
    for s in LOCK:
        group=[v for v in frames if int(v['serial'])==s]
        assert Counter(r['run']for r in group)=={'i01':4,'i02':4,'i03':1,'i04':1}
        assert all(len(set(r[k]for r in group))==1 for k in ('resident','drawn','cars','globals_sha','tiles_sha','fine_sha','traffic_sha'))
        assert len({r['stored_mainZ_sha']for r in group if r['stored_mainZ_sha']})==1
    assert len(read('actual_fine.csv'))==263 and len(read('tile_ids.csv'))==33
    assert len(read('attested.csv'))==56 and all(all(int(x)==1 for x in list(r.values())[1:9])for r in read('attested.csv'))
    assert {r['label']for r in read('more_bytes.csv')}=={'jet0','outfit','page0'}
    assert len(read('camera_body.csv'))==12
    # Keep the three evidence sets distinct; no double-counting repeated pairs or neighborhoods.
    main=lookup('centers')
    assert len(main)==33 and sum(int(r['snap_changes'])+int(r['solve_changes'])for r in main.values())==0
    assert all(int(r['first_exact_plane_repeats'])==0 and int(r['singular_layers'])==0 for r in main.values())
    assert all((q==PRIOR[-1] and r['material']=='ground')or (r['tag']=='32' and float(r['tilt_from_horizontal_deg'])==90)for q,r in main.items())
    assert set(lookup('points'))==set(main)-set(lookup('repeat'))
    assert len(lookup('four_before'))==4 and set(lookup('four_before'))==set(PRIOR)
    assert len(lookup('repeat'))==len(lookup('repeat_raw'))==7
    assert len(read('image_tests.csv'))==38
    info={xy(r):r for r in read('xpositions.csv')if r['layer']=='main'}
    assert len(info)==22 and sum(int(r['pair_events'])for r in info.values())==81
    assert sum(int(r['pair_events'])for r in read('repeat_raw.csv'))==21
    assert all(int(r['dA'])==0 for r in info.values())
    assert all(r['exception']=='F1'if r['family']=='same'else r['exception']=='D' for r in info.values())
    assert nums(info[534,1098,406],'dR dG dB dA')==(23,3,-1,0)
    assert len(read('layers.csv'))==624
    assert Counter(r['role']for r in read('layers.csv'))=={'eligible':362,'base_replaced':61,'pre_alpha':103,'replaced_page0':98}
    assert len(read('rays.csv'))==465 and all(r['inside']=='1'and abs(float(r['residual_m']))<1e-9 for r in read('rays.csv'))
    assert len(lookup('cross_rays'))==33 and all(nums(r,'additional_layers missing_layers')==(0,0)for r in read('cross_rays.csv'))
    assert len(read('corners.csv'))==396
    assert all(float(r['next_minus_recorded_m'])>5 for r in read('cross_rays.csv'))
    assert max(abs(int(r['stored_minus_model_ulp']))for r in main.values())==15
    assert max(abs(float(r['stored_minus_model_m']))for r in main.values())<.00337
    oc=lookup('occlusion');tiles=lookup('terrain')
    assert len(oc)==len(tiles)==33
    assert Counter(r['first_nonfacade'].split('/')[0]for r in oc.values())=={'wild':14,'fine':12,'town':7}
    assert all(not r['car'] and not r['static_aircraft']and not r['bind_only']and r['sea_may_precede']=='0'for r in oc.values())
    assert sum(bool(r['tree_pre_alpha'])for r in oc.values())==20
    assert sum(bool(r['page0'])for r in oc.values())==11
    assert all(float(r['delta_nonfacade_m'])>86 for q,r in oc.items()if q!=PRIOR[-1])
    assert tiles[PRIOR[-1]]['tile']=='988'and abs(float(tiles[PRIOR[-1]]['base_minus_fine_m'])+1.812382)<1e-5
    assert all(int(r['appearances'])==10 for r in read('actual_fine.csv'))
    ns={(*xy(r),int(r['side'])):r for r in read('neighbors.csv')}
    assert len(ns)==33*5 and all(int(v['centers'])==int(v['side'])**2 for v in ns.values())
    assert nums(ns[322,298,359,3],'tag32_first tag0_first')==(2,7)
    assert nums(ns[534,1098,406,3],'tag32_first other_facade_first')==(9,0)
    assert nums(ns[523,936,207,9],'terrain_first tree_first facade_any')==(74,7,0)
    # Review the entire neighborhood model, not just the 33 queried centers. A clipping or
    # registration flaw can coexist with many superficially agreeing center depths.
    sample=list(csv.DictReader(io.StringIO(zlib.decompress(Path('probes.csv.z').read_bytes()).decode('ascii'))))
    assert len(sample)==len(set(map(xy,sample)))==10683
    assert sum(bool(r['car'])for r in sample)==20 and not any(r['car']and r['model_first']==r['car']for r in sample)
    assert sum(r['model_class']=='aircraft'for r in sample)==1021
    assert sum(r['model_class']=='tree_before_alpha'for r in sample)==1023
    assert sum(r['model_class']=='town'for r in sample)==78
    assert sum(r['model_first']!=r['snap_first']for r in sample)==19
    assert sum(bool(r['family'])for r in sample)==33
    pointset={xy(r):r for r in sample}
    assert pointset[325,806,640]['model_class']=='aircraft'
    assert pointset[550,1442,533]['vehicle_spheres7']=='1'and not pointset[550,1442,533]['car']
    for r in sample:
        if r['family']:
            q=xy(r)
            assert r['model_first']==main[q]['model_first']+'@'+main[q]['tag']
            assert r['diagnostic_minus_model_ulp']==main[q]['stored_minus_model_ulp']
    windows=[]
    for k in sorted({r['model_class']for r in sample}):
        f=[a for a in sample if a['model_class']==k]
        e=[abs(int(a['diagnostic_minus_model_ulp']))for a in f]
        windows.append((k,len(f),sum(bool(t['family'])for t in f),sum(a['model_first']!=a['snap_first']for a in f),*(sum(i<=j for i in e)for j in (1,8,16,256)),max(e)))
    table('broader_windows.csv','model_class unique_probes measured_centers changed_snap within_1ulp within_8ulp within_16ulp within_256ulp max_absolute_ulp',windows)
    # Check the dense original draw replay; record deliberately adverse cases against the sparse pool.
    allgrids=micro4.unpack();keys={xy(r):int(r['position0'])for r in read('micro_keys.csv')}
    dense={q:allgrids[i]for q,i in keys.items()}
    micro=lookup('micro')
    assert len(micro)==33 and sum(sum(nums(r,'glass_count other_count empty_count'))for r in micro.values())==2179617
    assert all(int(r['glass_count'])==66049 for q,r in micro.items()if q[0]==558 or q==(534,1098,406))
    assert all(np.all(grid['tag']==32)for q,grid in dense.items()if q[0]==558 or q==(534,1098,406))
    assert int(micro[PRIOR[-1]]['empty_count'])==66049
    assert all(not int(r['other_facade'])for r in read('micro_shifts.csv')if r['radius_steps']=='1')
    assert nums(micro[322,298,359],'other_count glass_count')==(35936,30113)
    assert int(dense[322,298,359]['tag'][128+37,128-37])==33
    dense_witness=[]
    seen={(int(r['serial']),r['page'],r['first'])for r in b.load_z('facade-tris.csv.z')}
    for r in read('corners.csv'):
        q=xy(r);u=round(float(r['dx'])*256);v=round(float(r['dy'])*256)
        h=dense[q][128+v,128+u]
        d=micro4.ident(h)
        if q==PRIOR[-1]:assert not d;continue
        assert d
        if r['nearest']==d:continue
        missing=(q[0],str(h['page']),str(h['first']))not in seen
        flip=int(d.split('@')[-1]!=r['nearest'].split('@')[-1])
        dense_witness.append((*q,r['family'],u,v,r['nearest'],d,flip,int(missing)))
        assert missing and abs(u)==abs(v)==64
    assert len(dense_witness)==11 and sum(t[-2]for t in dense_witness)==8
    table('sparse_misses.csv','serial x y family dx_steps dy_steps sparse_front all_facades_front tag_changed absent_from_sparse_pool',dense_witness)
    # Single table for the seven late supplemental i02 points. The first four scenarios remain intact.
    repeat_inputs=lookup('repeat_raw')
    patches=[]
    for q,u in sorted(repeat_inputs.items()):
        c,o,h,m=main[q],oc[q],ns[(*q,3)],micro[q]
        patches.append((*q,*nums(u,'dR dG dB dA'),c['model_first'],c['tag'],c['area_px2'],c['stored_minus_model_ulp'],o['other_facade'],o['delta_other_facade_m'],
                        o['terrain'],o['delta_terrain_m'],*nums(h,'tag32_first tag0_first metal33_first'),*nums(m,'glass_count other_count'),m['min_other_linf_px']))
    table('i02_seven.csv','serial x y dR dG dB dA first material_tag area_px2 recorded_minus_model_ulp other_facade other_gap_m terrain terrain_gap_m near3_tag32 near3_tag0 near3_tag33 dense_glass dense_other first_other_linf_px',patches)
    groups=[]
    for f in ('same','alt','prior','repeat'):
        pts=sorted(q for q,r in main.items()if r['family']==f)
        assert len(pts)=={'same':7,'alt':15,'prior':4,'repeat':7}[f]
        def count(pred):return sum(int(bool(pred(q)))for q in pts)
        glass=[q for q in pts if main[q]['tag']=='32']
        d=[float(micro[q]['min_other_linf_px'])for q in pts if micro[q]['min_other_linf_px']]
        assert min(d)=={'same':42,'alt':13,'prior':17,'repeat':37}[f]/256
        groups.append((f,len(pts),len(glass),len(pts)-len(glass),len({main[q]['model_first']for q in pts}),
                       *(op(float(main[q]['area_px2'])for q in glass)for op in (min,max)),
                       count(lambda q:oc[q]['tree_pre_alpha']),count(lambda q:oc[q]['page0']),
                       min(float(oc[q]['delta_nonfacade_m'])for q in glass),min(float(oc[q]['delta_other_facade_m'])for q in glass),
                       max(abs(int(main[q]['stored_minus_model_ulp']))for q in pts),max(abs(float(main[q]['stored_minus_model_m']))for q in pts),
                       *(count(lambda q:int(ns[(*q,side)]['other_facade_first']))for side in (3,9)),len(d),min(d)))
    table('cohorts.csv','family centers tag32 terrain distinct_nearest min_glass_area max_glass_area tree_behind page0_behind min_nonfacade_gap_behind_glass_m min_other_facade_gap_m max_abs_depth_ulp max_abs_axial_error_m mixed3 mixed9 mixed_dense sampled_min_other_linf_px',groups)
    store('audit.sha256')
    print('PASS original 22 + prior 4 + supplemental 7, recorded centers and static geometry inputs')
    print('PASS 120 views, 2630 drawn fine-tile records, 59 byte comparisons, 465 rays')
    print('PASS 10683 unique full-view window probes, 2179617 artificial facade probes')
    print('PASS 11 narrow-face counterexamples, 8 change tag. No GPU hit inference.')
if __name__=='__main__':check()
