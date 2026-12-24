"""F review, Arc07. Read-only frozen inputs. Run via python3 -B audit.py.
Output on stdout. Exact 1-ULP cases are tests, not a hardware interpolation bound.
"""
import csv, hashlib, json, math, re, struct, sys, zlib
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path
from statistics import median
from functools import lru_cache
assert __debug__
HERE = Path(__file__).resolve().parent
D = HERE.parents[1]
A, C = D/'jobs/A3', D/'jobs/C1'
O = D.parents[1]/'228/F406'
P = O/'jobs/D1'
B = O/'work/f230/graphics/src/apple'
F = B/'bench219/F'
H = Path('/Volumes/SkyArcStorage/SideChat/2026-12-21-GPU230')
def rows(path):
    with path.open(newline='') as fp:
        return list(csv.DictReader(fp))
def sha(data):
    return hashlib.sha256(data).hexdigest()
def f(v):
    return struct.unpack('<f', struct.pack('<f', v))[0]
def as_u(v):
    return struct.unpack('<I', struct.pack('<f', v))[0]
def as_f(v):
    return struct.unpack('<f', struct.pack('<I', v))[0]
def pct(x,y):
    return round(100*x/y,5)
def abbr(ranges):
    r = []
    for i in ranges:
        if not r or i > r[-1][1]+1:
            r.append([i,i])
        else:
            r[-1][1] = i
    return ','.join(str(a) if a==b else f'{a}–{b}' for a,b in r) or '-'
def audit_archives():
    # Each bin is an exact per-tile histogram. No per-triangle prefix arrays.
    frozen = {Path(path):h for h,path in (l.split('  ',1) for l in
              (P/'frozen.sha256').read_text().splitlines() if l.endswith('.z'))}
    packs = sorted(frozen, key=lambda p:p.name)
    assert len(packs)==8
    pages, tiles = {}, {}
    row_mats = rows(P/'materials.csv')
    mats=defaultdict(Counter)
    for r in row_mats:
        p,k,n=map(int, (r['page'], r['material'], r['triangles']))
        assert n>0 and k not in mats[p]
        mats[p][k]=n
    for r in rows(P/'pages.csv'):
        p=int(r['page'])
        data=tuple(int(r[k]) for k in ('layer','vertices','triangles','tiles','mixed'))
        assert pages.setdefault(p,data)==data
    for r in rows(P/'tiles.csv'):
        key=(int(r['page']),int(r['tile']))
        assert key not in tiles
        tiles[key]=(int(r['first_index']),int(r['end_index']))
    by_start = {}
    page = 0
    def emit():
        nonlocal page
        page += 1
        totals, start = Counter(), 0
        for j,(_,counts) in enumerate(sorted(bins.items())):
            end = start+3*sum(counts.values())
            assert tiles[page,j]==(start,end)
            by_start[page,start]=(end,counts)
            totals.update(counts)
            if counts[31]:
                print('31 tile',page,j,'indices',start,end, 'n31=',counts[31])
            start=end
        assert totals==mats[page] and pages[page]==(layer,vertices,start//3,len(bins),0)
    record = struct.Struct('<3B3xf4xf')
    assert record.size==18
    for layer,src in enumerate(packs,1):
        compressed = src.read_bytes()
        assert sha(compressed)==frozen[src]
        assert sha((B.parents[1]/'assets'/src.parent.name/src.name).read_bytes())==frozen[src]
        raw = zlib.decompress(compressed)
        magic,nfaces,nv,ni=struct.unpack_from('<8sIII',raw)
        assert magic==b'KOVIK005'
        pos,vertices,vcheck,icheck = 20,0,0,0
        bins = defaultdict(Counter)
        for _ in range(nfaces):
            if vertices>=1_000_000:
                emit()
                bins,vertices=defaultdict(Counter),0
            n,detail,k,x,z=record.unpack_from(raw,pos)
            assert n in (3,4) and detail<=3
            pos+=6+12*(n+(24<=k<=27))
            vertices+=n
            vcheck+=n
            icheck+=3*(n-2)
            bins[detail,math.floor(f(x/448)),math.floor(f(z/448))][k]+=n-2
        emit()
        assert (vcheck,icheck)==(nv,ni)
        for size in (48,16,36):
            pos+=4+size*struct.unpack_from('<I',raw,pos)[0]
        assert pos==len(raw)
        del raw
    assert page==len(pages)==len(mats)==22 and len(by_start)==len(tiles)==455
    print('D1 packs same as B, exact page/tile/material counts', page,len(by_start),len(row_mats))
    for r in rows(A/'page_capabilities.csv'):
        p=int(r['page'])
        assert set(map(int,r['materials'].split('|')))==set(mats[p])
        assert int(r['tris_31'])==mats[p][31]
    for r in rows(C/'wall_static_pages.csv'):
        p=int(r['page'])
        assert int(r['total_tris'])==sum(mats[p].values())
        for k in (38,39,40,41,64,42,43,44,45):
            assert int(r[next(i for i in r if i.startswith('m'+str(k)))])==mats[p][k]
    @lru_cache(None)
    def draw_counts(p,start,end):
        n=Counter()
        while start<end:
            start,b = by_start[p,start]
            n.update(b)
        assert start==end
        return n
    whole = rows(P/'whole.csv')
    assert [int(r['serial']) for r in whole]==list(range(691))
    draws=defaultdict(list)
    for row in rows(P/'parent.csv'):
        i,p,s,e=[int(row[k]) for k in ('serial','page','first_index','end_index')]
        assert row['t']==whole[i]['t'] and 0<=s<e and s%3==e%3==0
        n=draw_counts(p,s,e)
        assert sum(n.values())==(e-s)//3
        draws[i].append((p,n))
    frames={}
    for i,row in enumerate(whole):
        agg = Counter()
        for _,n in draws[i]:
            agg.update(n)
        assert len(draws[i])==int(row['draws']) and sum(agg.values())==int(row['triangles'])
        frames[i]=agg
    photos = [i for i,r in enumerate(whole) if r['shot']=='1']
    assert photos==[211,325,490,565,610]
    sel = lambda a,b:[i for i,r in enumerate(whole) if i>0 and a<=float(r['t'])<b and i not in photos]
    windows = dict(static_all_22_pages=[0],route_formal_non_shot=sel(0,21),
              route_all_non_shot_incl_lead=sel(-2,21),**{'old_town_7.37_9.60':sel(7.37,9.6),
              'dome_8.60_9.60':sel(8.6,9.6),'east_bank_16.30_17.30':sel(16.3,17.3),
              'frame_325_t8.80_single':[325]})
    wall = [38,39,40,41,42,43,44,45,64]
    bricks = [38,39,40,41,64]
    wm = rows(C/'wall_materials_windows.csv')
    win = rows(C/'wall_windows.csv')
    assert len(win)==7 and len(wm)==63
    for r in win:
        label=r['window']
        ids=windows[label]
        ds=[n for i in ids for _,n in draws[i]]
        sums=Counter()
        for n in ds: sums.update(n)
        w=sum(sums[k] for k in wall)
        b=sum(sums[k] for k in bricks)
        t=sum(sums.values())
        assert [int(r[key]) for key in ('frames','total_draws','total_submitted_tris','wall_all_tris','masonry_tris','mat40_tris')]==[len(ids),len(ds),t,w,b,sums[40]]
        for keys,tag in ((wall,'wall'),(bricks,'masonry'),([40],'40')):
            assert sum(any(n[k] for k in keys) for n in ds)==int(r['draws_with_'+tag])
            if tag!='40':
                assert sum(any(frames[i][k] for k in keys) for i in ids)==int(r['frames_with_'+tag])
                assert max(pct(sum(frames[i][k] for k in keys),sum(frames[i].values())) for i in ids if frames[i])==float(r['max_frame_'+tag+'_pct'])
        assert [float(r[k]) for k in ['wall_all_pct','masonry_pct_of_all','masonry_pct_of_wall','mat40_pct_of_all','mat40_pct_of_masonry']]==[pct(w,t),pct(b,t),pct(b,w),pct(sums[40],t),pct(sums[40],b)]
        assert [int(r[k]) for k in ['masonry_other_38_39_41_64_tris','wood_43_44_tris','fins_42_tris','metal_45_tris']]==[b-sums[40],sums[43]+sums[44],sums[42],sums[45]]
        for v in wm:
            if v['window']==label:
                m=int(v['material'])
                assert [float(v[k]) for k in ['submitted_tris','pct_of_total_submitted','pct_of_wall_submitted']]==[sums[m],pct(sums[m],t),pct(sums[m],w)]
        print(label,'frames/draws/tris',len(ids),len(ds),t,'wall/brick/40',w,b,sums[40],
              '31tri/31draws/31frames',sums[31],sum(n[31]>0 for n in ds),sum(frames[i][31]>0 for i in ids),
              '64tri',sums[64])
    for r in rows(H/'coverage.csv'):
        ids = windows[{'old':'old_town_7.37_9.60','east':'east_bank_16.30_17.30','route':'route_formal_non_shot'}[r['window']]]
        excluded={31} if r['test']=='without31' else {32,37,63}
        bad={p for p in pages if set(mats[p])&excluded}
        draws_c=[(p,sum(n.values())) for i in ids for p,n in draws[i]]
        eligible=[t for p,t in draws_c if p not in bad]
        flags=[[p in bad for p,_ in draws[i]] for i in ids]
        changes=[sum(a!=b for a,b in zip(q,q[1:])) for q in flags]
        assert set(map(int,r['pages_with_excluded_value'].split('|')))==bad
        assert [float(r[k]) for k in 'frames draws triangles eligible_d eligible_t eligible_t_pct frames_with_excluded_page transitions_median transitions_max'.split()]==[len(ids),len(draws_c),sum(t for _,t in draws_c),len(eligible),sum(eligible),pct(sum(eligible),sum(t for _,t in draws_c)),sum(map(any,flags)),median(changes),max(changes)]
    print('All 6 H coverage rows match. All 7 C1 windows, 63 material rows and totals match.')
    tile31=[i for i in range(1,691) if frames[i][31]]
    print('31 by 1-based serial',abbr(tile31))
    for label,q in [('photos',photos),('motion1',range(289,349)),('motion2',range(520,580)),('all123',sorted(set(photos)|set(range(289,349))|set(range(520,580))))]:
        print(label,'frames with p19',sum(any(p==19 for p,_ in draws[i]) for i in q),
              '31 frames',abbr([i for i in q if frames[i][31]]),'31 triangles',sum(frames[i][31] for i in q))
    print('East 39/43 by page', {p:tuple(sum(n[m] for i in windows['east_bank_16.30_17.30'] for pg,n in draws[i] if pg==p) for m in (39,43)) for p in pages if any(mats[p][k] for k in (39,43))})
    print('Static layer 6 material 40',sum(mats[p][40] for p in pages if pages[p][0]==6))
    for m in (40,43):
        pts=[r for r in rows(P/'reply/samples.csv') if int(r['material'])==m]
        x,y,z=[sum(int(r[key]) for r in pts) for key in ('interior_samples','identical_input','unsafe_path_changes')]
        print('D1 CPU points',m,x,y,x-y,100*(x-y)/x,z)
    return mats

def narrow_31():
    """Arc07 archived rounded camera positions. No depth, occluder or raster model."""
    raw=zlib.decompress((B.parents[1]/'assets/atlas150/07.z').read_bytes())
    q, pos = [],20
    for _ in range(struct.unpack_from('<I',raw,8)[0]):
        n,d,k=raw[pos:pos+3]
        if k==31:
            assert n==4 and d==3
            q.append([struct.unpack_from('<3f',raw,pos+6+12*i) for i in range(4)])
        pos += 6+12*(n+(24<=k<=27))
    assert len(q)==48
    print('31 world ranges',[(min(a),max(a)) for a in zip(*(v for quad in q for v in quad))])
    def sub(a,b):
        return [x-y for x,y in zip(a,b)]
    def dot(a,b):
        return sum(x*y for x,y in zip(a,b))
    def unit(a):
        s=math.sqrt(dot(a,a)); return [x/s for x in a]
    def cross(a,b):
        x,y,z=a; i,j,k=b
        return [y*k-z*j,z*i-x*k,x*j-y*i]
    full_height=[]
    dist=[]
    suspects = defaultdict(dict)
    def margin(p,a,b):
        dx,dy=sub(b,a)
        ux,uy=sub(p,a)
        return (dx*uy-dy*ux)/math.hypot(dx,dy)
    for row in list(csv.reader((P/'poses.csv').read_text().splitlines()))[:179]:
        s=int(row[0])
        target=list(map(float,row[3:6])); eye=list(map(float,row[6:9]))
        view=unit(sub(target,eye))
        right=unit(cross(view,[0,1,0])); up=cross(right,view)
        def project(v):
            p=sub(v,eye)
            l=dot(view,p)
            t=math.tan(math.radians(19.5))
            return (768*(1+dot(p,right)/(l*t*(2853/2007))),540.5*(1-dot(p,up)/(l*t)))
        for quad in q:
            assert all(dot(view,sub(v,eye))>.55 for v in quad)
            vv=list(map(project,quad))
            a,b=vv[:2]
            for ii,jj,kk in ((0,1,2),(0,2,3)):
                tri=[vv[ii],vv[jj],vv[kk]]
                xs,ys=zip(*tri)
                for i in range(max(0,math.ceil(min(xs)-.5)),min(1536,math.floor(max(xs)-.5)+1)):
                    for j in range(max(0,math.ceil(min(ys)-.5)),min(1081,math.floor(max(ys)-.5)+1)):
                        distances=[margin((i+.5,j+.5),tri[t-1],tri[t]) for t in range(3)]
                        inside=max(min(distances),-max(distances))
                        if inside>0:
                            suspects[s][i,j]=max(suspects[s].get((i,j),0.),inside)
            full_height.append(math.hypot(*sub(a,b)))
            dist.append(math.dist(quad[0],eye))
    print('31 geometric pixel center candidates (ignoring occlusion)',len(suspects),'frames, formal serials',abbr(sorted(s for s in suspects if s>=61)))
    for count,s,items in sorted([(len(hits),s,hits) for s,hits in suspects.items() if s>=61],reverse=True)[:3]:
        print('31 potential serial / count / two deepest pixel centers xy and edge margins',s,count,sorted(items.items(),key=lambda kv:-kv[1])[:2])
    print('31 approx vertical edge lengths in internal pixels', min(full_height), max(full_height), 'camera d', min(dist), max(dist))


def structural():
    """Compare each submitted diff and each final file to approved text edits only."""
    catalog = json.loads((C/'n02_hashes.json').read_text())
    out={}
    for lib in ('daylight','clear_dusk'):
        base=(F/(lib+'.metal')).read_bytes()
        assert sha(base)==catalog['inputs'][lib]
        lines=base.decode().splitlines(keepends=True)
        assert lines[3108].startswith('metal::float3 wall_finish(') and lines[3179]=='}\n'
        assert lines[3176].strip()=='float _e290 = noise(q_18 * 11.0, noise_tex, repeat_samp);'
        for arm in ('n02_null','n02'):
            key=arm+'-'+lib
            spec=catalog['outputs'][key]
            data=(C/'tmp'/(key+'.metal')).read_bytes()
            patch=(C/spec['diff_file']).read_bytes()
            assert sha(data)==spec['metal_sha256'] and sha(patch)==spec['diff_sha256']
            from difflib import unified_diff
            final=data.decode().splitlines(keepends=True)
            assert patch.decode()==''.join(unified_diff(lines,final,fromfile='bench219/F/'+lib+'.metal',tofile='C1/'+arm+'/'+lib+'.metal'))
            # 74 lines inserted just after the original function. Comment is nonsemantic.
            assert final[:3180]==lines[:3180] and final[3180]=='\n' and final[3181].startswith('// duo231 C1 ')
            clone=final[3182:3254]
            clone[0]=clone[0].replace('wall_finish_n02(', 'wall_finish(')
            if arm=='n02':
                assert clone[42].strip()=='}' and clone[43]==lines[3176] and clone[44].strip()=='if (k_2 == 39.0) {'
                clone.insert(68,clone.pop(43))
            assert clone==lines[3108:3180]
            tail=final[3254:]
            assert tail[5017-3180]==lines[5017].replace('wall_finish(', 'wall_finish_n02(')
            tail[5017-3180]=lines[5017]
            assert tail==lines[3180:]
            print(key,'only clone, 5018 rewire, approved _e290 position',sha(data))
            out[lib,arm]=data
        out[lib,'F']=base
    for tag in ('F','n02','n02_null'):
        assert out['daylight',tag].replace(b'g.sun.w',b'0.24f').replace(b'g.climate.x',b'0.0f').replace(b'g.atmosphere.x',b'0.0f')==out['clear_dusk',tag]
    return out

def negative_tests(out):
    # Exercise only the read-only comparator functions under review.
    sys.path[:0]=[str(A),str(C)]
    import material_semantics_checker as mat
    import wall_counterexamples as wall
    import test_n02 as candidate
    assert not __import__('sys').flags.optimize
    caps={'CAP_WATER_31_RINT_2909','CAP_WATER_31_EXACT_5056'}
    page14=next(r for r in rows(A/'page_capabilities.csv') if r['page']=='14')
    p=mat.PageSpec(14,6,499073,0,set(map(int,page14['materials'].split('|'))),100)
    kwargs=dict(page=p,template=mat.TemplateSpec('N01',caps),expected_generation=100,shader_sha_ok=True,
                pso_ready=True,map_or_preview=False,plan_kind='n01')
    cases={
        'missing bounds & p19 evidence':{},
        'unaudited indirect caller':dict(indirect_caller_audited=False),
        'empty page material set':dict(page=replace(p,materials=set())),
        'unknown plan':dict(plan_kind='unregistered'),
        'unknown capability':dict(template=mat.TemplateSpec('N01',{'CAP_UNKNOWN'})),
        'unrelated removal':dict(template=mat.TemplateSpec('N01',caps|{'CAP_KOVIK_54_60'})),
        'no exclusion':dict(template=mat.TemplateSpec('N01',set())),
        'claimed unready F on preview':dict(map_or_preview=True,shader_sha_ok=False,pso_ready=False,template=mat.TemplateSpec('F',set(),is_fallback_f=True)),
        'injected 31 control':dict(page=replace(p,materials=p.materials|{31})),
        '30/32 mixed control':dict(page=replace(p,materials={30,32},mixed_triangles=1)),
        'stale control':dict(expected_generation=101),
        'missing bounds explicit':dict(interpolation_bound_proved=False),
    }
    for k,v in cases.items():
        r=mat.verify_route_decision(**{**kwargs,**v})
        print('A3',k,'admitted',r['admitted'],r['effective_route'])
    tex,_=wall.build_fixed_noise_tex()
    ref=wall.build_27_cases(tex)
    for name,variant in [('empty', []), ('missing last',ref[:-1]),
        ('extra',ref+[ref[-1]]),('mirror flip',[replace(ref[0],enters_wall_landscape=True)]+ref[1:]),
        ('uv missing',[replace(ref[0],sample_uvs_json='[]')]+ref[1:])]:
        print('A3 wall27',name,'passed',wall.compare_candidate_against_frozen_f(ref,variant)['passed'])
    for lib in ('daylight','clear_dusk'):
        base=out[lib,'F'].decode()
        body=out[lib,'n02'].decode()
        intro, rest=body.split('metal::float3 wall_finish_n02(')
        for a,b in [('q_18 * 11.0','q_18 * 12.0'),('0.44 : -0.39','0.43 : -0.39'),
                    ('k_2 == 43.0','k_2 == 42.0'),('q_18.y * 0.078','q_18.y * 0.079')]:
            mutant=intro+'metal::float3 wall_finish_n02('+rest.replace(a,b,1)
            assert mutant!=body
            print('C1',lib,a,'->',b, 'errors',candidate.check_structural_invariants(base,mutant,'N02'))
    print('C1 counts', Counter(v.split(':',1)[0] for v in json.loads((C/'selftest.json').read_text())['negative_controls'].values()))
    print('31 split bits / rint=31 / raw=31 / routed branch')
    for center in (30.5,31.,31.5):
        for step in (-1,0,1):
            b=as_u(center)+step; v=as_f(b)
            truth=(round(v)==31,v==31)
            r=mat.classify_f1_forward(v)
            assert ('CAP_WATER_31_RINT_2909' in r['caps'], 'CAP_WATER_31_EXACT_5056' in r['caps'])==truth
            print(format(b,'08x'),truth,r['branch'])


class Q(float):
    """Scalar binary32 with per-operation rounding. No FMA or device approximation."""
    def __new__(cls,x):
        return super().__new__(cls,f(x))
    def __add__(self,b): return Q(float(self)+f(b))
    def __sub__(self,b): return Q(float(self)-f(b))
    def __mul__(self,b): return Q(float(self)*f(b))
    def __truediv__(self,b): return Q(float(self)/f(b))
    def __abs__(self): return Q(abs(float(self)))

def fixture_tex(use_a):
    if use_a:
        def v(i):
            x,y=i%256,i//256
            a=(x*0x9e3779b1^y*0x85ebca77^0xa3231f07)&0xffffffff
            for s,j in ((16,0x7feb352d),(15,0x846ca68b)):
                a=((a^(a>>s))*j)&0xffffffff
            return Q(((a^(a>>16))&0xffffff)/2**24)
        data=list(map(v,range(65536)))
        assert sha(struct.pack('<65536f',*data))==json.loads((A/'wall27_summary.json').read_text())['fixed_inputs']['noise_tex_256x256_sha256']
        return data
    v=0x20261221
    data=[]
    for _ in range(65536):
        v=(v*1664525+1013904223)%2**32
        data.append(Q((v>>24)/255))
    return data

def model(raw,tex,use_a,footprint=0.04):
    """Evaluate the local wall return or the district_paving tail for the specified 27 cases."""
    if use_a:
        x,y,z=map(Q,[137.8,18.366,-84.19]); base=list(map(Q,[.62,.54,.46]))
    else:
        x,y,z=map(Q,[1412.37,19.74,-3318.42]); base=list(map(Q,[.58,.41,.32]))
    fp=Q(footprint)
    k=39 if round(raw)==64 else raw
    log=[]
    def frac(x): return min(x-math.floor(x),Q(1-2**-24))
    def gamma(t): return t*t*(Q(3.)-t*2)
    def ramp(a,b,x): return gamma(Q(min(1,max(0,(x-Q(a))/(Q(b)-a)))))
    def lerp(a,b,t): return a+(b-a)*t
    def N(tag,u,v):
        def uv(a): return (Q(math.floor(a))+gamma(frac(a))+.5)/256
        s,t=uv(u),uv(v)
        log.append((tag,[u,v],[s,t]))
        a,b=s*256-.5,t*256-.5
        def pix(i,j): return tex[256*(j%256)+(i%256)]
        i,j=math.floor(a),math.floor(b)
        def row(j): return lerp(pix(i,j),pix(i+1,j),frac(a))
        return lerp(row(j),row(j+1),frac(b))
    def curb(d,h,p):
        s=max(Q(.012),p*.5)
        return (Q(1)-ramp(h-s,h+s,abs(d)))*min(Q(1),h/s)
    if not 38<=k<=45:
        tag='district_paving_else'
        assert round(k) in (38,45)
        intensity=Q(.85)+Q(.16)*N('1141',x*.23,z*.23)-Q(.21)*curb(frac(y*.193)-.5,Q(.036),fp*.193)
    elif k==42:
        tag='louver_42'
        intensity=Q(.78)+Q(.46)*(Q(math.cos(y*29.4))*(Q(1)-ramp(.04,.21,fp)))
    elif k==43 or k==44:
        tag='wood_'+str(int(k))
        a,b,s=(x,y,Q(.169)) if k==43 else (y,x,Q(.208))
        r=a/s
        t=abs(frac(r)-.5)
        fibre=N('62',a*45,b*1.73)-.5
        board=N('72',Q(math.floor(r))*7.1,b*.2)-.5
        wear=N('79',a*.94,b*.27)-.5
        detail=board*.15-Q(.36)*ramp(.405,.495,t)+(Q(1)-ramp(.013,.061,abs(t-.376)))*.124+fibre*.13
        intensity=Q(1)+wear*.094+(Q(1)-ramp(.17,.87,fp/s))*detail
    elif k==45:
        tag='metal_45'
        r=abs(frac(x/.515)-.5)
        fade=Q(1)-ramp(.04,.275,fp)
        fac=Q(.79)+N('136',x*.13,z*.13)*.21
        blend=Q(.24)+N('143',Q(math.floor(y*.27)),Q(.32))*.38
        base=[lerp(a,Q(b),blend) for a,b in zip(base,(.135,.147,.143))]
        intensity=fac+N('160',x*.4,z*.4)*.14+((Q(1)-ramp(.01,.044,abs(r-.057)))*.28-(Q(1)-ramp(.01,.054,r))*.52)*fade
    else:
        tag=('brick_'+str(int(k)) if k in (38,39,40,41) else 'brick_default_fallback')+('_from_64' if round(raw)==64 else '')
        a,b=map(Q,{39:(2.7,1.65),40:(.356,.132),41:(.84,1.21)}.get(k,(1.44,.68)))
        v=y/b
        u=x/a+(.5 if k in (38,40) and math.floor(v)%2 else 0)
        dist=min((Q(.5)-abs(frac(u)-.5))*a,(Q(.5)-abs(frac(v)-.5))*b)
        cl=Q(1)-ramp(.23,.98,fp/b)
        joint=curb(dist,Q(.008 if k==40 else .019),fp)*cl
        t0=N('275',Q(math.floor(u))+.23,Q(math.floor(v))+.23)
        t1=N('287',x*1.31,y*.078)
        t2=N('290',x*11,y*11)
        intensity=Q(1)+((t0-.5)*.31+(t2-.5)*.084)*cl+(t1-.5)*.12+joint*(.44 if k==40 else -.39)
    return tag,log,[v*intensity for v in base]

def audit_27():
    sys.path.insert(0,str(C))
    import test_n02 as candidate
    real = empty = 0
    a=rows(A/'wall27_counterexamples.csv')
    c=rows(C/'wall_27_cases.csv')
    d={(int(r['nominal']),int(r['offset'])):r for r in rows(P/'reply/ulp.csv')}
    inputs=[(k,j) for k in [*range(38,46),64] for j in (-1,0,1)]
    assert len(a)==len(c)==len(inputs)==27
    tx=fixture_tex(True)
    ty=fixture_tex(False)
    count=Counter()
    as_hex=lambda values:','.join(format(as_u(v),'08x') for v in values)
    for idx,((k,j),v,u) in enumerate(zip(inputs,a,c),1):
        b=as_u(k)+j
        raw=as_f(b)
        assert int(v['case_id'])==idx and v['raw_w_hex']==u['raw_bits']==format(b,'08x')
        assert all((int(r['nominal']),int(r['ulp_offset']))==(k,j) for r in [u,v])
        tag,log,rgb=model(raw,tx,True)
        assert tag==v['subbranch']
        assert json.loads(v['sample_coords_json'])==[r[1] for r in log] and json.loads(v['sample_uvs_json'])==[r[2] for r in log]
        assert as_hex(rgb)==v['result_hex'],(k,j,rgb,v['result_hex'])
        assert [r[0] for r in log]==re.findall(r'e(\d+)',v['sample_tags'])
        iswall=tag!='district_paving_else'
        assert v['enters_wall_landscape']==v['enters_wall_f1_forward']==str(iswall)
        assert float(v['rint_material_1'])==float(u['rint'])==round(raw)
        assert int(v['sample_count'])==len(log)
        flip=(j!=0 and k!=64)
        assert v['differs_from_exact_nominal']==str(flip) and int(u['diff_vs_nominal_branch'])==int(flip)
        assert v['missed_by_d1_old_comparator']==str(flip and iswall)
        count[tag]+=1
        if (k,j) in d:
            old=d[k,j]
            assert v['raw_w_hex']==old['bits'] and v['d1_old_path']==old['original'] and v['d1_old_changed_by_unsafe']==old['changed_by_unsafe']
            count['archived inputs']+=1
            count['archived missed']+=int(flip and iswall)
        tag2,log2,rgb2=model(raw,ty,False)
        assert tag2==tag
        branch={'district_paving_else':'None','wood_43':'Wood43','wood_44':'Wood44','louver_42':'Fins42','metal_45':'Metal45','brick_39_from_64':'Masonry39','brick_default_fallback':'MasonryDefault'}.get(tag, 'Masonry'+str(k))
        assert u['sub_branch']==branch and int(u['entered_wall'])==int(iswall)
        for fp in (.04,.18,2.):
            _,_,expected = model(raw,ty,False,fp)
            for arm in ('F','N02'):
                sample=candidate.eval_wall_path(raw,(.58,.41,.32),(1412.37,19.74,-3318.42),(0,0,1),fp,arm)
                if iswall:
                    assert as_hex(sample['rgb'])==as_hex(expected)
                    real+=1
                else:
                    assert sample['rgb'] is None
                    empty+=1
        if iswall:
            assert u['noise_coords_F']==';'.join(f'_{a}({x:.4f},{y:.4f})' for a,(x,y),_ in (('e'+a,p,t) for a,p,t in log2))
            assert u['rgb_F']==','.join(f'{v:.6f}' for v in rgb2)
            order=['_e'+t[0] for t in log2]
            assert u['noise_order_F']==','.join(order)
            if tag.startswith('brick_'): order=order[-1:]+order[:-1]
            assert u['noise_order_N02']==','.join(order)
        else:
            print('C1 bypass',idx,u['rgb_F'] or 'blank','bit_exact',u['rgb_N02_bit_exact'],'independent fixture district RGB',as_hex(rgb2),'local noise',log2)
    print('27 local cases',count)

    assert (real,empty)==(150,12)
    print('C1 F/N02 RGB pairs checked against independent model',real//2,'empty pairs',empty//2)
if __name__=='__main__':
    audit_archives()
    narrow_31()
    negative_tests(structural())
    audit_27()
