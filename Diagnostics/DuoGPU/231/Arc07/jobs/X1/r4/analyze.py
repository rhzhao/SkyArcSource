"""Front/runner, subpixel and material diagnostics. Only CPU, no ray tests."""
from same import *

def number(x):return '%.10g'%float(x)
def multiple(a):return int(len(set(a))>1)
def materials(a):return {str(k):int(v) for k,v in sorted(Counter(a).items())}
def diff_pixels(rows):return [r for r in rows if r['changed']]
def counts(rows,k):return sum(int(r[k]) for r in rows)
def role(rows,kind):
    return diff_pixels(rows) if kind=='changed' else [r for r in rows if not r['changed']] if kind=='unchanged' else rows
def minimum(rows,k):
    a=[float(r[k]) for r in rows if r[k]!='']
    return min(a) if a else None
def maximum(rows,k):
    a=[float(r[k]) for r in rows if r[k]!='']
    return max(a) if a else None
def operation(r):return (r['key'],r['tag'],r['zword'])
def raw_row(s,x,y,changed,stack,t):
    rows=[]
    for i,r in enumerate(stack):
        row=dict(serial=s,x=x,y=y,changed=int(changed),rank0=i)
        row.update({k:r[k] for k in ('key','page','first_index','face1','draw0','layer','i0','i1','i2','tag','clipped')})
        row.update(D32=hx(r['zword']),area=number(r['area']),edge_px=number(r['edge']),
                   bc=' '.join(number(v) for v in r['bary']))
        rows.append(row)
    return rows
def variants(ctx,pt):
    out={}
    for mode in MODES:
        out[mode]=(mode,pt,hit(ctx,pt,mode))
    for k,d in SHIFTS.items():
        out['shift_'+k]=('screen32',pt+d,hit(ctx,pt+d,'screen32'))
    return out

def analyze_point(sn,x,y,changed,ctx,cam,actual,lookup):
    pt=np.array([x+.5,y+.5])
    suite=variants(ctx,pt)
    nominal=suite['raw64'][2]
    assert nominal and all(t[2] for t in suite.values())
    f=nominal[0]
    sec=nominal[1] if len(nominal)>1 else None
    nearest,dist,bound=outside(ctx,pt,nominal)
    def get(r,key):return r[key] if r else ''
    profile=[]
    geometry=[]
    k0=[]
    k1=[]
    deep=[]
    original_material=F(f['tag'])
    down,up=[np.nextafter(original_material,F(sign*np.inf)) for sign in (-1,1)]
    changed_by_ulp=multiple([route(r) for r in (down,original_material,up)])
    for label,(mode,pos,st) in suite.items():
        h0=st[0];h1=st[1] if len(st)>1 else None
        r=raw_attribute(ctx,h0)
        k0.append(h0['key'])
        k1.append(get(h1,'key'))
        deep.append(tuple(a['key'] for a in st))
        assert h0['tag'] in (0,32,33)
        assert np.rint(r)==h0['tag']
        a=glass_inputs(ctx,h0,cam,pos,x,y,mode)
        geometry.append(a)
        delta=h0['zword']-actual if actual is not None else ''
        second_delta=(h1['zword']-actual) if h1 and actual is not None else ''
        item=dict(serial=sn,x=x,y=y,changed=int(changed),test=label,hits=len(st),front=k0[-1],
                  tag=h0['tag'],D32=hx(h0['zword']),edge_px=number(h0['edge']),area=number(h0['area']),
                  runner=k1[-1],second_tag=get(h1,'tag'),second_D32=hx(h1['zword']) if h1 else '',
                  gap_ULP=h0['zword']-h1['zword'] if h1 else '',
                  measured_D32=hx(actual) if actual is not None else '',front_minus_measured=delta,
                  runner_minus_measured=second_delta,raw_hex=hx(zword(r)),route=route(r),
                  runner_raw_hex=hx(zword(raw_attribute(ctx,h1))) if h1 and not h1['clipped'] else '',
                  runner_route=route(raw_attribute(ctx,h1)) if h1 and not h1['clipped'] else '',
                  footprint=number(a['fp']),distance=number(a['dist']),reflected_y=number(a['ray_y']) if h0['tag']==32 else '')
        for nm in ('select_z','height_gate','below_horizon','positive_normal_side','distance_gate','mark_fade'):
            item[nm]=int(a[nm]) if h0['tag']==32 else ''
        profile.append(item)
    tags=[r['tag'] for r in profile]
    routes=[r['route'] for r in profile]
    active=[r for r in profile if r['test'] in MODES]
    zmax32=max(abs(r['front_minus_measured']) for r in active) if actual is not None else ''
    later=[abs(r['runner_minus_measured']) for r in active if r['runner_minus_measured']!='']
    adj=[lookup[(x^1,y)],lookup[(x,y^1)]]
    comp=glass_inputs(ctx,f,cam,pt,x,y,'raw64',[b['g']['local'] for b in adj])
    fp_diff=abs(float(comp['fp']-geometry[0]['fp']))
    norm_diff=float(np.max(np.abs(comp['n']-geometry[0]['n'])))
    flags=('select_z','height_gate','below_horizon','positive_normal_side','distance_gate','mark_fade')
    row=dict(serial=sn,x=x,y=y,changed=int(changed),quad_x=x&~1,quad_y=y&~1,coverage=len(nominal),
             front=f['key'],page=f['page'],first_index=f['first_index'],face1=f['face1'],draw0=f['draw0'],
             tag=f['tag'],D32=hx(f['zword']),area=number(f['area']),edge_px=number(f['edge']),
             nearest_outside_key=nearest,nearest_outside_edge_px=number(dist),outside_lower_bound=int(bound),
             runner=get(sec,'key'),second_tag=get(sec,'tag'),second_D32=hx(sec['zword']) if sec else '',
             gap_ULP=f['zword']-sec['zword'] if sec else '',runner_area=number(sec['area']) if sec else '',
             min_gap_ULP=minimum(active,'gap_ULP'),min_edge_px=minimum(active,'edge_px'),
             front_changed=multiple(k0[:5]),runner_changed=multiple(k1[:5]),stack_changed=multiple(deep[:5]),
             shift_front_changed=multiple([k0[2]]+k0[5:]),shift_runner_changed=multiple([k1[2]]+k1[5:]),
             shift_stack_changed=multiple([deep[2]]+deep[5:]),tag_changed=multiple(tags),
             route=route(original_material),route_changed=multiple(routes[:5]),any_route_changed=multiple(routes),
             adjacent_ulp_changes_route=changed_by_ulp,glass_gate_changed=int(any(multiple([a[nm] for a in profile]) for nm in flags)),
             cross_key=int(any(b['f']['key']!=f['key'] for b in adj)),
             cross_face=int(any((b['f']['page'],b['f']['face1'])!=(f['page'],f['face1']) for b in adj)),
             cross_material=int(any(b['f']['tag']!=f['tag'] for b in adj)),
             fp=number(geometry[0]['fp']),wrong_helper_fp_delta=number(fp_diff),
             wrong_helper_n_delta=number(norm_diff),wrong_helper_fp_changed=int(fp_diff!=0),
             view_distance=number(geometry[0]['dist']),reflected_y=number(geometry[0]['ray_y']) if f['tag']==32 else '',
             measured_D32=hx(actual) if actual is not None else '',
             raw_minus_measured=profile[0]['front_minus_measured'],
             front_max_abs_ULP=zmax32,runner_min_abs_ULP=min(later) if later else '')
    return row,profile,raw_row(sn,x,y,changed,nominal,ctx['t'])

def summarize(data):
    if not data:return {}
    m=dict(pixels=len(data),unique_fronts=len(set(r['front'] for r in data)),
           distinct_source_faces=len(set((r['page'],r['face1']) for r in data)),
           tag_counts=materials([r['tag'] for r in data]),runner_tags=materials([str(r['second_tag']) for r in data]),
           area_min=minimum(data,'area'),area_max=maximum(data,'area'),nearest_edge_px=minimum(data,'edge_px'),
           min_gap_ULP=minimum(data,'gap_ULP'),max_gap_ULP=maximum(data,'gap_ULP'),
           min_gap_all_roundings=minimum(data,'min_gap_ULP'),nearest_edge_all_roundings=minimum(data,'min_edge_px'),
           min_noncovering_edge_px=minimum(data,'nearest_outside_edge_px'),
           total_fragments=counts(data,'coverage'),max_front_abs_depth_ULP=maximum(data,'front_max_abs_ULP'),
           min_runner_abs_depth_ULP=minimum(data,'runner_min_abs_ULP'),min_fp=minimum(data,'fp'),max_fp=maximum(data,'fp'),
           reflected_y_min=minimum(data,'reflected_y'),reflected_y_max=maximum(data,'reflected_y'),
           area_bins=[sum(lo<=float(r['area'])<hi for r in data) for lo,hi in [(0,.25),(.25,1.),(1.,4.),(4.,np.inf)]],
           nearest_foreground_ties=sum(r['gap_ULP']==0 for r in data),runner_present=sum(r['runner']!='' for r in data),
           depth_exact_raw=sum(r['raw_minus_measured']==0 for r in data))
    for k in ('front_changed','runner_changed','stack_changed','shift_front_changed','shift_runner_changed',
              'shift_stack_changed','tag_changed','route_changed','any_route_changed','adjacent_ulp_changes_route',
              'glass_gate_changed','cross_key','cross_face','cross_material','wrong_helper_fp_changed'):
        m[k]=counts(data,k)
    return m

def analyze(prefix,serials,cohort,keys,grid,actual):
    cams=load_cameras(serials)
    pixels=[];profiles=[];stack=[];sources=[];summary={}
    for sn in serials:
        t=cohort[sn]
        ctx=prep(t)
        assert project(t['world'],cams[sn]).tobytes()==t['clip'].tobytes()
        lookup={}
        for x,y in grid[sn]:
            pt=np.array([x+.5,y+.5])
            front=hit(ctx,pt,'raw64')[0]
            lookup[x,y]=dict(f=front,g=glass_inputs(ctx,front,cams[sn],pt,x,y,'raw64'))
        for x,y in grid[sn]:
            a,b,c=analyze_point(sn,x,y,(sn,x,y) in keys,ctx,cams[sn],actual.get((sn,x,y)),lookup)
            pixels.append(a);profiles.extend(b);stack.extend(c)
        subset=[r for r in pixels if r['serial']==sn]
        summary[sn]={k:summarize(role(subset,k)) for k in ('all','changed','unchanged')}
        summary[sn].update(clipped_triangles=count(ctx['clipped']),contributing_clipped_rows=sum(r['clipped'] for r in stack if r['serial']==sn))
        used={z['key'] for z in stack if z['serial']==sn}
        for r in t:
            m,q,v=r['m'],r['clip'],r['world']
            k=hx(source(m[0],m[1]))
            if k in used:
                meta=dict(serial=sn,key=k)
                meta.update((field,int(word)) for field,word in zip(FIELDS,m))
                meta.update(world_3x3_LE=v.tobytes().hex(),clip_3x4_LE=q.tobytes().hex())
                sources.append(meta)
    assert len(diff_pixels(pixels))==len(keys)
    publish(prefix+'-pixels.csv',pixels)
    publish(prefix+'-changed.csv',diff_pixels(pixels))
    publish(prefix+'-variants.csv',profiles)
    publish(prefix+'-stack.csv',stack)
    publish(prefix+'-sources.csv',sources)
    return dict(by_serial=summary,totals={k:summarize(role(pixels,k)) for k in ('all','changed','unchanged')})

if __name__=='__main__':
    pts,keys,grid=sample_input()
    main=analyze('x550',SN,recover(),keys,grid,{})
    altp,altk,altg=alt_grid()
    actual={(int(r['serial']),int(r['x']),int(r['y'])):int(r['z3'],16) for r in rows(R/'same-observed.csv')}
    same=analyze('same',ALT,read_alt(),altk,altg,actual)
    data=dict(inputs=inputs,artifacts=outputs,original_x550=main,additional_i02=same)
    put('audit.json',json.dumps(data,indent=2,sort_keys=True,allow_nan=False)+'\n')
    for label,r in [('x550',main),('i02',same)]:print(label,r['totals']['changed'])
