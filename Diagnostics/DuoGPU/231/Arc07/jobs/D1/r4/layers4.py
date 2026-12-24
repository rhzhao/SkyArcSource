"""Combine sparse evidence in full-frame coordinates; no attribution of real coverage."""
from replay4 import *
import math,zlib,io,struct
from registration import asf,asu,z,address,tag,veneer,ground,glass,first,plane,distances,tri_id
from matrix4 import blob
LEAVES={'wild','avenue'}
AIR={'air','outfit','canopy'}
TOWN={'town','town_bind','town_water'}
RELATIVE=LEAVES|AIR|{'air_bind','car'}
SKIP={'fused_35','fused_3','fused_water','fused_far','eastern','Kovik','lake'}
LOWER={'base','far','fine','backdrop'}
def coverage():
    sample=g.take()
    tris={}
    for r in b.load_z('surface-tris.csv.z'):
        tid,s=nums(r,'id serial')
        tris[tid]=g.Triangle('surface',tid,s,r['kind'],*nums(r,'page draw0 first tag'),nums(r,'i0 i1 i2'),g.unpack(r),r['winding'],float(r['area']),int(r['clip_mask']))
    for row in b.load_z('surface-cover.csv.z'):
        i,x,y,m,d,sub=nums(row,'id x y mode depth_bits subtri')
        assert d==asu(float(row['depth']))
        t=tris[i]
        sample[m][t.s,x,y].append(g.Hit(t,d,float(row['edge']),sub))
    for v in sample:
        for q,hs in v.items():
            # Equal-depth ties between different types are ambiguous and retained.
            hs.sort(key=lambda h:(h.z,h.t.source,h.t.tid,h.sub),reverse=True)
    return sample
def active():
    ids=defaultdict(set)
    for r in read('actual_fine.csv'):
        s,uid=nums(r,'serial tile')
        assert int(r['appearances'])==10 and uid not in ids[s]
        ids[s].add(uid)
    assert set(ids)==set(LOCK)
    return ids
def reason(h,s,selected):
    k=h.t.kind
    if k in SKIP:return 'replaced_page0'
    if k=='air_bind':return 'articulation_unresolved'
    if k=='base'and h.t.page in selected[s]:return 'base_replaced'
    if k in ('fine','wild')and h.t.page not in selected[s]:return 'not_drawn'
    if k in LEAVES:return 'pre_alpha'
    if k=='town_bind':return 'moving_pose_unknown'
    return 'eligible'
def considered(hs,s,selected):
    return [h for h in hs if reason(h,s,selected) in ('eligible','pre_alpha','moving_pose_unknown')]
def lookup(hs,classes):
    return next((h for h in hs if h.t.kind in classes),None)
def typ(h):
    if h is None:return 'empty'
    k=h.t.kind
    if k=='facade':
        if glass(h):return 'glass_'+str(tag(h))
        if tag(h)==33:return 'metal_33'
        if tag(h)in (34,35):return 'reflective_'+str(tag(h))
        if 38<=tag(h)<=45 or tag(h)==64:return 'wall_finish'
        if 54<=tag(h)<=60:return 'kovik_surface'
        if tag(h)==0:return 'generic_0'
        return 'other_facade'
    if k in LEAVES:return 'tree_before_alpha'
    if k in LOWER:return 'ground'
    if k in AIR:return 'aircraft'
    return k
def same_primitive(a,b):return (a.t if a else None)==(b.t if b else None)
def label(h):return f'{address(h)}@{tag(h)}'if h is not None else ''
def dz(a,b,near):
    if not a or not b:return ''
    return near/z(b)-near/z(a)
def slope(t):
    a,b,c=t.xyz; n=g.cross(g.sub(a,b),g.sub(a,c))
    return math.degrees(math.atan2(math.hypot(n[0],n[2]),abs(n[1])))
def plane_margin(v,q,h):
    verts=np.asarray(h.t.xyz);origin,iv,n=v[q[0]]
    vp=np.linalg.inv(iv)
    if h.t.kind not in RELATIVE:verts=verts-origin
    clip=np.column_stack((verts,np.ones(3)))@vp.T
    if np.min(clip[:,3])<=0:return (None,None,None)
    xy=clip[:,:2]/clip[:,3,None]*np.array([W/2,-H/2])+np.array([W/2,H/2])
    dx=np.roll(xy,-1,axis=0)-xy;diff=np.array(q[1:])+.5-xy
    radius=np.abs(dx[:,0]*diff[:,1]-dx[:,1]*diff[:,0])
    d=radius/np.linalg.norm(dx,axis=1)
    return float(d.min()),int(np.argmin(d)),xy
def world_ray(v,q,h):
    if h.t.kind not in RELATIVE:return indep.solve(v,q,h)
    o,d,n=g.ray(v,q)
    xyz=np.asarray(h.t.xyz)
    a,b,c=xyz+v[q[0]][0]
    t,u,w=np.linalg.solve(np.column_stack((d,a-b,a-c)),a-o)
    beta=np.array([1-u-w,u,w]);res=float(np.max(np.abs(o+t*d-(a+u*(b-a)+w*(c-a)))))
    return t,beta,n/t,bool(t>=n and beta.min()>=0),res
def ids_string(a):return ' '.join(str(i) for i in sorted(a))
def depth_images():
    # All five captures have identical depth bytes for each pose (checked by matrix4.py).
    result={}
    for s in LOCK:
        p=blob('i02',s,3,'mainZ')
        digest(p)
        result[s]=np.memmap(p,'<u4','r',shape=(H,W))
    return result
def sample_grid(records,allhits,selected,view,depth):
    named={xy(r):r['family']for r in records}
    clouds={xy(r):r for r in read('traffic_clearance.csv')}
    base,snap=allhits;central={};rows=[];store={}
    centers=sorted(map(xy,read('pixels.csv')))
    for q in centers:
        s,x,y=q; n=view[s][2]
        ray=considered(base[q],s,selected)
        quant=considered(snap[q],s,selected)
        h=first(ray);sn=first(quant)
        f=lookup(ray,{'facade'});ground=lookup(ray,LOWER);tree=lookup(ray,LEAVES)
        town=lookup(ray,TOWN);car=lookup(ray,{'car'});jet=lookup(ray,AIR)
        bind=lookup(base[q],{'air_bind'})
        non=next((u for u in ray if veneer(u)and not glass(u)),None)
        sea=g.ocean(view,q,h)
        zobs=int(depth[s][y,x]);delta=zobs-h.z if h else ''
        fields=[q,named.get(q,''),h,sn,f,non,ground,tree,town,car,jet,bind,sea,zobs,delta]
        store[q]=fields
        rows.append((*q,fields[1],label(h),typ(h),h.z if h else '',zobs,delta,label(sn),typ(sn),*(label(v) for v in fields[4:12]),sea[-1],
                     int(clouds[q]['spheres7m']),len(ray),sum(int(veneer(v)) for v in ray)))
    names='serial x y family model_first model_class model_zbits diagnostic_zbits diagnostic_minus_model_ulp snap_first snap_class facade non_glass_label ground tree_pre_alpha page0 car jet_static jet_bind sea_before vehicle_spheres7 layers facade_layers'
    f=io.StringIO();wr=csv.writer(f,lineterminator='\n');wr.writerow(names.split());wr.writerows(rows)
    return_data=zlib.compress(f.getvalue().encode('ascii'),level=6)
    with open('probes.csv.z','xb') as dst:dst.write(return_data)
    return store
def register(rows,allhits,selected,views,depth,grid):
    front=[];strata=[];occ=[];solves=[];neigh=[];allr=[];repeat=[];tiles=[];comp=[];margins=[]
    raw,quant=allhits
    prior={xy(r):r for r in read(T/'proof/candidates.csv')}
    old_layers=defaultdict(list)
    for r in read(T/'proof/layers.csv'):
        if xy(r)in PRIOR:old_layers[xy(r)].append((r['geometry'],int(r['tag']),int(r['z_bits'])))
    layer={};aliases=defaultdict(set)
    ref=read('actual_fine.csv')
    mdata={nums(r,'serial tile'):r for r in ref}
    for q in sorted(grid):
        for h in raw[q]:
            if veneer(h):
                layer[h.t.s,h.t.page,h.t.first]=h.t
                for k in range(3):
                    i,j=h.t.ijk[k],h.t.ijk[(k+1)%3]
                    aliases[h.t.s,h.t.page,min(i,j),max(i,j)].add(h.t.first)
    for r in rows:
        q=xy(r);s,x,y=q
        q_,family,h,sn,f,non,land,tree,town,car,jet,bind,sea,zobs,delta=grid[q]
        hs=considered(raw[q],s,selected)
        eye,direction,n=g.ray(views,q)
        assert h and land and (h.t.kind=='facade' or h.t.kind in LOWER)
        assert (q==PRIOR[-1] and h.t.kind=='fine' and h.t.page==988 and h.t.first==18987) or glass(h)and tag(h)==32
        body=[t for t in hs if t.t.kind not in LEAVES]
        second=body[1] if len(body)>1 else None
        assert body[0]==h
        pos=eye+direction*n/z(h)
        f64=[];reject=[]
        for rank,c in enumerate(raw[q]):
            item=c.t;why=reason(c,s,selected)
            dist=n/z(c)
            strata.append((*q,rank,why,tri_id(c),address(c),item.tag,item.winding,item.area,c.edge,item.clip,c.z,z(c),dist,
                           *(eye+direction*dist),*item.ijk))
            if c not in hs:continue
            try:ax,weight,dd,inside,res=world_ray(views,q,c)
            except np.linalg.LinAlgError:
                reject.append(c);continue
            if inside:f64.append((ax,rank,c))
            solves.append((*q,rank,address(c),tag(c),int(inside),ax,*weight,asu(dd)-c.z,res))
        assert f64
        f64.sort()
        hf=f64[0][-1]
        t0,beta,z64,ok,res=world_ray(views,q,h)
        assert ok
        front.append((*q,family,address(h),tag(h),typ(h),h.t.area,h.edge,slope(h.t),h.t.winding,h.z,
                      zobs,delta,n/z(h),n/asf(zobs),n/asf(zobs)-n/z(h),*pos,
                      address(second),tag(second),dz(h,second,n),address(sn),int(not same_primitive(sn,h)),address(hf),int(not same_primitive(hf,h)),len(reject),
                      g.ties(body),g.front_repeats(body),g.plane_repeats(body)))
        fseq=[u for u in hs if veneer(u)]
        a=first([v for v in hs if not veneer(v)])
        occ.append((*q,family,label(h),len(fseq),sum(glass(t)for t in fseq),label(non),dz(h,non,n),label(a),dz(h,a,n),
                    label(land),dz(h,land,n),label(tree),dz(h,tree,n),label(town),dz(h,town,n),label(car),dz(h,car,n),
                    label(jet),label(bind),*sea))
        b=lookup(raw[q],{'base','far'})
        m=mdata.get((s,land.t.page))
        assert land.t.kind=='fine' and m and land.t.first+3<=int(m['indices'])
        tiles.append((*q,family,land.t.page,m['order0'],land.t.first,n/z(land),land.t.area,label(b),dz(land,b,n),n/asf(zobs)-n/z(land),
                      m['vertex_sha'],m['index_sha']))
        if family=='prior':
            old=prior[q]
            assert (old['front'],int(old['front_tag']),g.asu(float(old['front_z'])))==(address(h),tag(h),h.z)
            key=[(address(c),tag(c),c.z)for c in raw[q] if c.t.source!='surface']
            assert sorted(key)==sorted(old_layers[q]),q
            comp.append((*q,old['front'],address(h),tag(h),len(key),delta,land.t.page,int(m['appearances']),label(b),dz(land,b,n)))
        if family=='repeat':
            repeat.append((*q,label(h),h.t.area,h.edge,n/asf(zobs),delta,label(non),dz(h,non,n),label(a),dz(h,a,n),
                           label(land),label(sn),label(hf)))
        # A shared edge must use the same two indices in the same page and pose.
        margin,k,coords=plane_margin(views,q,h)
        other=[]
        if veneer(h)and k is not None:
            i,j=h.t.ijk[k],h.t.ijk[(k+1)%3]
            for first_index in sorted(aliases[s,h.t.page,min(i,j),max(i,j)]-{h.t.first}):
                other.append(layer[s,h.t.page,first_index])
        shifts=[]
        for delta0 in (1/256.,1/16.,.25):
            kept=shared=counter=0
            for a0,b0 in itertools.product((-delta0,delta0),repeat=2):
                qt=(s,x+a0,y+b0)
                if world_ray(views,qt,h)[3]:kept+=1
                else:
                    tags={v.tag for v in other if world_ray(views,qt,g.Hit(v,0,0.,0))[3]}
                    shared+=int(tag(h)in tags);counter+=int(bool(tags-{tag(h)}))
            shifts.extend([kept,shared,counter])
        margins.append((*q,family,label(h),h.edge,margin,k,ids_string(v.first for v in other),ids_string(v.tag for v in other),*shifts))
        for rad in (0,1,2,4,12):
            xylist=[(s,i,j)for i in range(x-rad,x+rad+1)for j in range(y-rad,y+rad+1)]
            sub=[grid[t]for t in xylist]
            metrics=Counter()
            for a0 in sub:
                _,_,hh,ss,ff,nn,ll,tt,pp,cc,jj,bb,ww,zo,dd=a0
                items={'same_triangle':hh is not None and hh.t==h.t,'tag32_first':glass(hh)and tag(hh)==32,
                       'direct_glass_first':glass(hh),'other_facade_first':hh and veneer(hh)and not glass(hh),
                       'metal33_first':hh and veneer(hh)and tag(hh)==33,'tag0_first':hh and veneer(hh)and tag(hh)==0,
                       'wall_finish_first':typ(hh)=='wall_finish','terrain_first':typ(hh)=='ground',
                       'vertical_non_glass':hh and veneer(hh)and not glass(hh)and slope(hh.t)>=89.,
                       'tree_first':typ(hh)=='tree_before_alpha','page0_first':hh and hh.t.kind in TOWN,
                       'air_first':hh and hh.t.kind in AIR,'car_first':hh and hh.t.kind=='car','empty_first':not hh,
                       'facade_any':ff,'other_facade_any':nn,'terrain_any':ll,'tree_any':tt,'page0_any':pp,
                       'car_any':cc,'air_any':jj,'moving_bind_any':bb,'sea_may_precede':ww[2],
                       'same_snap_class':typ(ss)==typ(hh),'same_snap_first':same_primitive(ss,hh),
                       'diagnostic_delta_at_most_8ulp':hh and abs(dd)<=8}
                for code,val in items.items():metrics[code]+=int(bool(val))
            assert sum(metrics[k]for k in ('direct_glass_first','other_facade_first','terrain_first','tree_first','page0_first','air_first','car_first','empty_first'))==len(sub)
            neigh.append((*q,family,2*rad+1,len(sub),*(metrics[k]for k in items)))
    table('centers.csv','serial x y family model_first tag material area_px2 margin_px tilt_from_horizontal_deg winding z_bits stored_z_bits stored_minus_model_ulp axial_m stored_axial_m stored_minus_model_m east_m height_m z_m second_non_tree second_tag second_minus_first_m snapped_first snap_changes solved_first solve_changes singular_layers tied_non_tree_pairs first_exact_plane_repeats non_tree_exact_plane_pairs',front)
    table('layers.csv','serial x y rank_all role id geometry tag winding area_px2 edge_px clip_mask depth_bits depth axial_m east_m height_m z_m i0 i1 i2',strata)
    table('occlusion.csv','serial x y family first facade_n direct_glass_n other_facade delta_other_facade_m first_nonfacade delta_nonfacade_m terrain delta_terrain_m tree_pre_alpha delta_tree_m page0 delta_page0_m car delta_car_m static_aircraft bind_only sea_min_m sea_max_m sea_may_precede',occ)
    table('terrain.csv','serial x y family tile order0 first_index axial_m area_px2 base base_minus_fine_m stored_minus_fine_m vertex_sha index_sha',tiles)
    table('four_before.csv','serial x y prior_first new_first tag repeated_raw_layers stored_minus_model_ulp actual_tile actual_draws base base_minus_fine_m',comp)
    table('repeat.csv','serial x y first area_px2 margin_px stored_axial_m stored_minus_model_ulp other_facade delta_other_facade_m first_nonfacade delta_nonfacade_m terrain snapped_first solved_first',repeat)
    table('edges.csv','serial x y family first f32_edge_px f64_edge_px nearest_edge observed_neighbor_indices observed_neighbor_tags kept4_1p256 same_tag_across4_1p256 other_tag_across4_1p256 kept4_1p16 same_tag_across4_1p16 other_tag_across4_1p16 kept4_quarter same_tag_across4_quarter other_tag_across4_quarter',margins)
    table('rays.csv','serial x y rank_all geometry tag inside axial_m wa wb wc minus_model_ulp residual_m',solves)
    table('neighbors.csv','serial x y family side centers '+' '.join(items),neigh)
    print('front',Counter((r[3],r[6])for r in front),'all layers',len(strata),'f64 solves',len(solves),'shift',sum(r[24]for r in front),sum(r[26]for r in front))
    print('diagnostic distance ULP, m',max(abs(r[13])for r in front),max(abs(r[16])for r in front))
    print('non-facade nearest type',Counter((r[3],r[9].split('/')[0])for r in occ))
    print('tree/page0/car',[(j,sum(bool(r[j])for r in occ)) for j in (13,15,17)],'sea',sum(r[-1]for r in occ))
    print('non-glass modeled gaps',[round(r[9],3)for r in repeat])
def process():
    guard()
    rows=read('all_points.csv');assert Counter(r['family']for r in rows)=={'same':7,'alt':15,'prior':4,'repeat':7}
    allhits=coverage();selected=active();views=g.rays();depth=depth_images()
    grid=sample_grid(rows,allhits,selected,views,depth)
    register(rows,allhits,selected,views,depth,grid)
    store('layers.sha256')
if __name__=='__main__':process()
