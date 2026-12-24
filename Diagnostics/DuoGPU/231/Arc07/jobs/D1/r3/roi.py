"""Arc07 325 crop and matched negative/positive controls; retain full VP and split prefix layers."""
from registration import *
def pair(h):return (h.t.page,h.t.first)if h else None
def window(coverage,active,views):
    digest(X/'sample.npz');digest(X/'extract.py')
    with np.load(X/'sample.npz',allow_pickle=False)as a:
        sample={k:a[k]for k in a.files}
    assert tuple(sample['crop'])==(704,640)
    who={(int(pg),int(j)):i for i,(pg,j) in enumerate(zip(sample['page'],sample['first']))if i}
    assert len(who)==43871
    ideal=defaultdict(list)
    for i,j,n,u in zip(sample['x'],sample['y'],sample['tid'],sample['z']):
        key=int(sample['page'][n]),int(sample['first'][n])
        assert key in who
        ideal[325,int(i)+704,int(j)+640].append((asu(u),key,int(n)))
    # sample tiebreak uses greatest diagnostic tid and is independent from actual draw order.
    for v in ideal.values():v.sort(reverse=True)
    p,inv,near=views[325]
    v=next(r for r in read('view_check.csv')if r['serial']=='325')
    eye=np.array([np.float32(v[k])for k in 'eye_x eye_y eye_z'.split()])
    table('sample_camera.csv','value x1 f_cpu difference',[(f'{n}_{k}',float(b),float(a),float(a)-float(b))for n,q,r in [('origin',p,sample['origin']),('eye',eye,sample['eye'])]for k,a,b in zip('xyz',q,r)])
    raw,snap=coverage;rows=[];airlines=[];tally=Counter();counterexamples=[];material=defaultdict(Counter)
    triplets=[set()for _ in range(3)]
    approx=defaultdict(list)
    checked=set();ever=set();roster=Counter()
    for y in range(640,736):
        for x in range(704,832):
            q=325,x,y
            candidates=chosen(raw.get(q,[]),325,active)
            a=[h for h in candidates if veneer(h)]
            b=[h for h in snap.get(q,[])if veneer(h)]
            f=first(a);fs=first(b);assert f
            a_sub=[h for h in a if pair(h)in who];b_sub=[h for h in b if pair(h)in who]
            fa=first(a_sub);fb=first(b_sub)
            ref=first(ideal.get(q,[]));ref_pair=ref[1]if ref else None
            def no_plane(h):return h.t.kind not in ('air','outfit','canopy')
            model=first(candidates)
            noair=first([h for h in candidates if no_plane(h)])
            air=[h for h in candidates if not no_plane(h)]
            control=[h for h in raw.get(q,[])if h.t.kind=='air_bind']
            terrain=first([h for h in candidates if ground(h)])
            fused=first([h for h in candidates if h.t.kind.startswith('fused')])
            foliage=first([h for h in candidates if h.t.kind in ('wild','avenue')])
            water=first([h for h in candidates if h.t.kind in ('Kovik','eastern','lake')])
            slab=ocean(views,q,noair)
            for h in a:
                t=h.t;key=pair(h);ever.add(key)
                inside=key in who
                k=material[t.tag];k['cover']+=1;k['centers']+=int(h==f);k['sub']+=inside;k['sub_front']+=int(inside and h==f)
                if inside and key not in checked:
                    n=who[key]
                    assert tuple(sample['vertex'][n])==t.ijk and int(sample['tag'][n])==t.tag
                    checked.add(key)
                assert inside==(t.tag in (0,33,40,43,44)),(q,t)
            sets=({pair(h)for h in a_sub},{pair(h)for h in b_sub},{k for _,k,_ in ideal.get(q,[])})
            for j,group in enumerate(sets):
                for pg,i in group:triplets[j].add((x,y,pg,i))
            if len(sets[0]^sets[2])or len(sets[1]^sets[2]):
                for pg,j in sorted(set.union(*sets)):
                    membership=[int((pg,j)in st)for st in sets]
                    if len(set(membership))>1:counterexamples.append((x,y,pg,j,*membership))
            n_eq=plane_repeats(a);front_eq=front_repeats(a)
            ro={
                'centers':1,'f_cover':len(a),'f_sub_cover':len(a_sub),'f_missing_layer_centers':int(len(a_sub)<len(a)),
                'f_missing_front':int(pair(f)not in who),'f_missing_front_with_substitute':int(pair(f)not in who and fa is not None),
                'f_sub_centers':int(bool(fa)),'snapped_sub_centers':int(bool(fb)),'ref_centers':int(ref is not None),
                'ref_events':len(ideal.get(q,[])),'f_vs_s_front':int(pair(f)!=pair(fs)),
                'f_sub_vs_ref_any_front':int(pair(fa)!=ref_pair),'s_sub_vs_ref_any_front':int(pair(fb)!=ref_pair),
                'f_vs_ref_any_front':int(pair(f)!=ref_pair),'f_vs_ref_covered_front':int(ref is not None and pair(f)!=ref_pair),
                'f_glass_front':glass(f),'f_glass_any':int(any(map(glass,a))),
                'f_any_lt025':int(any(h.t.area<.25 for h in a)),'f_any_lt1':int(any(h.t.area<1 for h in a)),
                'f_any_lt4':int(any(h.t.area<4 for h in a)),
                'f_front_lt025':int(f.t.area<.25),'f_front_lt1':int(f.t.area<1),'f_front_lt4':int(f.t.area<4),
                'f_any_exact_planes':int(n_eq>0),'f_front_exact_plane':int(front_eq>0),
                'f_any_tie':int(ties(a)>0),'f_front_tie':int(gap(a)==0),
                'f_same_quad':int(mask(raw,q,f)==15),'f_cw':int(f.t.winding=='cw'),
                'land_any':int(bool(terrain)),'fused_any':int(bool(fused)),'tree_any':int(bool(foliage)),'water_any':int(bool(water)),
                'sea_can_precede':slab[2],'air_static':int(bool(air)),'air_bind_only_pose':int(bool(control)),
                'air_before_f':int(not no_plane(model)and model.z>f.z),'land_before_f':int(terrain is not None and terrain.z>f.z),
                'air_and_ref':int(bool(air)and ref is not None),'air_without_ref':int(bool(air)and ref is None),
                'air_and_f_glass':int(bool(air)and glass(f)),'nonair_nonfacade_before_f':int(noair.t.kind!='facade'),
            }
            tally.update(ro)
            rows.append((x,y,len(a),address(f),tag(f),z(f),f.t.area,glass(f),gap(a),n_eq,front_eq,ties(a),mask(raw,q,f),address(fs),len(a_sub),address(fa),address(fb),len(ideal.get(q,[])),ref[2]if ref else '',*(ref_pair or ('','')),address(model),address(terrain),z(terrain),address(fused),address(foliage),address(water),slab[2],len(air),len(control)))
            if air:
                af=first(air)
                airlines.append((x,y,address(af),tri_id(af),af.t.tag,z(af),af.t.area,af.edge,len(air),len(control),address(f),z(f),tag(f),address(noair),ref[2]if ref else '',*af.t.ijk))
    for l,r,label in [(0,2,'cpu_vs_x1'),(1,2,'snap_vs_x1'),(0,1,'cpu_vs_snap')]:
        left,right=triplets[l],triplets[r]
        tally[label+'_common']=len(left&right);tally[label+'_left_only']=len(left-right);tally[label+'_right_only']=len(right-left)
    tally.update({'covered_f_primitive_count':len(ever),'covered_f_primitive_in_x1':len(checked)})
    table('roi325.csv','x y f_n f_front tag z px2 f_glass gap_ulp exact_pairs front_exact_pairs equal_adjacent_depth quad_front_mask snap_head f_sub_n f_sub_front snap_sub_front x1_count x1_top_tid x1_top_page x1_top_first first_in_model terrain terrain_z fused tree inland_water sea_can_precede aircraft_layers aircraft_bind_layers',rows)
    table('air325.csv','x y airborne id part z area edge_px static_layers linked_at_bind f_front f_z f_tag first_without_air x1_tid i0 i1 i2',airlines)
    table('sample_events.csv','x y page first f_sub snapped_sub x1',counterexamples)
    table('roi_summary.csv','measurement count',sorted(tally.items()))
    table('roi_tags.csv','tag all_layers front_centers partial_layers partial_fronts',[(m,k['cover'],k['centers'],k['sub'],k['sub_front']) for m,k in sorted(material.items())])
    print('ROI',dict(tally))
def refs(cover,active,views):
    # No FC main attachment is available. These are baseline main taps only.
    rows=[];sums=defaultdict(Counter)
    for r in read('fc_taps.csv'):
        q=xy(r);v=q[0],*nums(r,'source_x source_y');faces=chosen(cover[0].get(v,[]),q[0],active)
        fa=[h for h in faces if veneer(h)]
        f=first(fa);h=first(faces)
        rows.append((*q,*v[1:],*tuple(r[k]for k in ('center','diagonal','narrow','broad')),address(h),address(f),tag(f),f.t.area if f else '',len(fa),sum(map(glass,fa)),int(bool(f and f.t.area<1)),front_repeats(fa),int(gap(fa)==0)))
    table('fc_support_geometry.csv','serial x y sx sy center diagonal narrow broad model_first facade tag area f_layers f_glass f_lt1 f_front_plane f_front_tie',rows)
    points=read('points.csv');classes={xy(r):r['class']for r in points}
    rows=[]
    for q,kind in classes.items():
        seq=chosen(cover[0][q],q[0],active);f=first(seq);a,b,c=f.t.xyz
        v=cross(sub(b,a),sub(c,a))
        tilt=math.degrees(math.acos(min(1.,abs(v[1])/math.hypot(*v))))
        eye,d,near=ray(views,q)
        xyz=eye+d*(near/z(f));land=first([t for t in seq if ground(t)])
        delta=near/z(land)-near/z(f)if land else None
        ff=[h for h in seq if veneer(h)]
        facing=round(tilt,5)
        rows.append((*q,kind,address(f),f.t.tag,f.t.area,tilt,min(t[1]for t in f.t.xyz),max(t[1]for t in f.t.xyz),*xyz,near/z(f),delta if land else '',delta*math.hypot(*d)if land else '',gap(ff),gap([u for u in seq if veneer(u)or ground(u)or u.t.kind.startswith('fused')])))
    table('world.csv','serial x y class front tag area tilt_from_horizontal_deg ymin ymax approx_x approx_y approx_z axial_depth_m delta_ground_axial_m delta_ground_ray_m f_gap_ulp opaque_gap_ulp',rows)
def run():
    guard();cover=take();active=active_tiles();views=rays()
    window(cover,active,views);refs(cover,active,views)
    store('roi.sha256')
if __name__=='__main__':run()
