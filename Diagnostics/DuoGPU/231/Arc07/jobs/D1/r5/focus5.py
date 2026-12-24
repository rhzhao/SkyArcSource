"""CPU sparse scene, selected surfaces, and independently verified own-arm evidence."""
from raster5 import *
def group_tables(stage):
    batches={};captures={};canon={}
    for name in ('pilot','formal','repeat'):
        for r in read(stage/(name+'_index.csv')):
            run=r['run'];s,t=nums(r,'serial rep')
            batches[run,s,t]=r;canon.setdefault((run,s),[]).append(t)
        for r in read(stage/(name+'_captures.csv')):
            captures[r['run'],int(r['rep']),xy(r)]=r
    return batches,captures,canon
def surface_source(k):
    raw={}
    for p in ('raw-facade-fine.csv','raw-page0.csv'):
        for r in read(p):
            mesh,pg,first,lane=nums(r,'mesh page first lane')
            if (mesh,pg,first)in k:
                submitted=bytes.fromhex(r['submitted_le'])
                a=struct.unpack('<11f',bytes.fromhex(r['raw_le']))
                assert len(submitted)==(24,44,28)[mesh]
                normal=struct.unpack_from('<3b',submitted,12)if mesh!=1 else ''
                raw[mesh,pg,first,lane]=(a,normal,r)
    return raw
def idx(h):
    if not h:return ()
    m={'facade':0,'fine':1,'town':2,'town_bind':2,'town_water':2}
    return (m[h.t.kind],h.t.page,h.t.first)if h.t.kind in m else ()
def coverage_maps(qs):
    act=defaultdict(set)
    for r in read('active.csv'):act[int(r['serial'])].add(int(r['tile']))
    a,b0=geo.coverage()
    chosen={(i,q):geo.considered(t[q],q[0],act)for i,t in enumerate((a,b0))for q in qs}
    broad={q:geo.lookup(a[q],{'base','far'})for q in qs}
    return chosen,broad
def projection(srcname):
    watch();stage=A/srcname
    batches,captures,canon=group_tables(stage)
    points=lookup(stage/'points.csv')
    all_events=read('events.csv');events={(r['run'],xy(r)):r for r in all_events}
    queries=sorted(set(points)|{q for run,q in events})
    old=lookup(F/'centers.csv')
    assert set(old)=={q for q,r in points.items()if r['family']!='stored'}
    allq=sorted(lookup('pixels.csv'));assert set(queries)<=set(allq)
    focus=set(queries)
    sample,base=coverage_maps(allq)
    print('sparse',len(allq),'inputs',len(queries),flush=True)
    lens=set()
    for q in queries:
        hs=sample[0,q]
        for h in (g.first(hs),geo.lookup(hs,{'fine'}),geo.lookup(hs,{'facade'})):
            if idx(h):lens.add(idx(h))
    meta=surface_source(lens)
    view=g.rays();centers=[];tiles=[];sources=[];detailed=[];grid=[];summarized=[]
    active={nums(r,'serial tile'):r for r in read('active.csv')}
    exp=keyed('expected_f.csv','serial draw0')
    for q in queries:
        s,x,y=q;near=view[s][2];hs=sample[0,q];h=g.first(hs);sn=g.first(sample[1,q]);fac=geo.lookup(hs,{'facade'})
        if q in old:
            d=old[q]
            assert (d['model_first'],d['tag'],d['z_bits'])==(g.address(h),str(g.tag(h)),str(h.z))
            assert abs(float(d['area_px2'])-h.t.area)<1e-8
        assert h
        o,v,n=g.ray(view,q);t,beta,depth,hit,err=geo.world_ray(view,q,h)
        p=o+t*v
        k=idx(h)
        if k:
            info=[meta[(*k,i)][2]['info']for i in range(3)]
            part=[meta[(*k,i)][2]['part']for i in range(3)]
            der=all(meta[(*k,i)][1]==(0,0,0)for i in range(3))
        else:part=info=[];der=''
        t0=h.t;land=geo.lookup(hs,{'fine'});other=geo.lookup(hs,geo.LOWER)
        if fac:
            cmd=exp[s,fac.t.draw];lo,hi,pg,byte=nums(cmd,'first_index end_index page index_bytes')
            assert lo<=fac.t.first<hi and pg==fac.t.page and fac.t.first%3==0
            packet=(pg,fac.t.first,fac.t.draw,(fac.t.first-lo)//3,fac.t.first*byte,g.tag(fac))
        else:packet=['']*6
        oldfamily=points[q]['family']if q in points else ''
        types='+'.join(sorted(run for run,key in events if key==q))
        centers.append((*q,oldfamily,types,g.address(h),g.tag(h),geo.typ(h),*t0.ijk,','.join(part),','.join(info),der,t0.area,h.edge,geo.slope(t0),t0.winding,t0.clip,h.z,near/g.z(h),*p,*beta,int(hit),err,g.address(sn),int(geo.same_primitive(h,sn)),*packet,g.address(land),g.address(other),g.address(base[q]),len(hs),g.ties(hs),g.front_repeats(hs),int(q in old)))
        if land:
            d=active[s,land.t.page]
            assert land.t.first+3<=int(d['cut'])
            tiles.append((*q,land.t.page,d['order0'],land.t.first,*land.t.ijk,land.t.area,land.edge,geo.slope(land.t),land.z,near/g.z(land),geo.dz(h,land,near),g.address(base[q]),geo.dz(land,base[q],near),d['vsha'],d['isha']))
        for role,obj in [('first',h),('facade',fac),('fine',land)]:
            if not idx(obj):continue
            for i in range(3):
                a,nrm,r=meta[(*idx(obj),i)]
                assert int(r['vertex'])==obj.t.ijk[i] and a[:3]==obj.t.xyz[i]
                sources.append((*q,role,g.address(obj),i,r['vertex'],*a,r['raw_le'],r['submitted_le']))
    table('surface.csv','serial x y family event_runs first cpu_tag type i0 i1 i2 original_parts original_info sentinel area_px2 edge_px tilt_deg winding clip depth_bits axial_m east_m height_m z_m bary0 bary1 bary2 inside residual_m snapped same_snap page first_index draw0 primitive0 offset_bytes material fine nearest_ground coarse layers ties front_coplanar r4_checked',centers)
    table('fine.csv','serial x y tile selected_order first_index i0 i1 i2 area_px2 edge_px tilt_deg z_bits axial_m fine_minus_first_m coarse coarse_minus_fine_m vsha isha',tiles)
    table('source.csv','serial x y role address lane vertex east_m height_m z_m nx ny nz paint0 paint1 paint2 info part original_bytes submitted_bytes',sources)
    # Sparse whole-scene categories versus the own-arm facade attachment only.
    nominal=defaultdict(list)
    for s,x,y in allq:nominal[s].append((x,y))
    cross=defaultdict(Counter)
    for s in SN:
        px=nominal[s];full=np.frombuffer(zlib.decompress((stage/f'whole-{s}.z').read_bytes()),'<u4').reshape(H,W,4)
        for run in [k[0]for k in canon if k[1]==s]:
            arm=run[-1];tlist=canon[run,s]
            for t in tlist:
                record=batches[run,s,t]
                z=np.memmap(data(run,s,t,'mainZ'),'<u4','r',shape=(H,W))
                rawkey=np.memmap(data(run,s,t,'a'),'<u4','r',shape=(H,W,4))[:,:,0]if arm!='F'else None
                main=np.memmap(image(run,s,t,'main'),'u1','r',shape=(H,W,4))
                for x,y in px:
                    q=s,x,y
                    if t>0 and q not in focus:continue
                    hs=sample[0,q];first=g.first(hs);fac=geo.lookup(hs,{'facade'})
                    fullkey=int(full[y,x,0]);fz=int(full[y,x,1])
                    assert addr(fac)==fullkey and (fac.z if fac else 0)==fz,(q,geo.label(fac),address(fullkey))
                    key=int(rawkey[y,x])if rawkey is not None else None
                    dz=int(z[y,x])-first.z if first else ''
                    if key is None:state='unobserved'
                    elif key==0:state='zero_expected_no_facade'if not addr(first)else'zero_despite_model_facade'
                    elif addr(first)==key&0x7fffffff:state='same'
                    elif fullkey==key&0x7fffffff:state='same_facade_other_surface_in_front'
                    else:state='different'
                    if t==0:
                        cross[run,s][state]+=1
                        if arm=='W'and not run.startswith('obs0'):
                            grid.append((run,*q,geo.label(first),geo.label(fac),geo.label(geo.lookup(hs,{'fine'})),key,address(key),state,dz))
                    if q not in points and (run,q)not in events:continue
                    bgra=main[y,x].tobytes().hex()
                    if q in points:
                        c=captures[run,t,q]
                        assert bgra==c['main_bgra']and (key is None and c['key']==''or key==int(c['key']))and int(z[y,x])==int(c['mainZ_bits'])
                    e=events.get((run,q))
                    detailed.append((run,*q,t,points[q]['family']if q in points else '',e['changed']if e else '',bgra,int(z[y,x]),dz,(view[s][2]/g.asf(int(z[y,x]))-view[s][2]/g.z(first))if first and z[y,x]else'',geo.label(first),geo.label(fac),key if key is not None else'',*(dec(key)if key else ['']*4),state))
    table('paired.csv','run serial x y rep family event main_bgra mainZ_bits mainZ_minus_cpu_ulp axial_delta_m model facade key page first_index material high state',detailed)
    table('sparse.csv','run serial x y model facade fine key actual state mainZ_minus_cpu_ulp',grid)
    states='same zero_expected_no_facade zero_despite_model_facade same_facade_other_surface_in_front different unobserved'
    table('sparse_counts.csv','run serial total '+states,[(run,s,sum(a.values()),*(a[k]for k in states.split()))for (run,s),a in sorted(cross.items())])
    store('focus.sha256')
    print('center cohort',len(centers),'fine',len(tiles),'unique historical',len(points),'event rows',len(events),flush=True)
if __name__=='__main__':projection(sys.argv[1])
