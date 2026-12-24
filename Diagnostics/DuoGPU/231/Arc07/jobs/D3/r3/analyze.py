"""Conditional CPU geometry and full host draw attribution. Does not infer a GPU winner."""
from common import *
from bisect import bisect_right
import zlib
from functools import lru_cache
def index(points):
    return {tuple(int(row[k]) for k in ('serial','x','y')):row for row in points}
def asnum(seq):return [{k:int(v) for k,v in x.items()} for x in seq]
def variants(d,include_24=False):
    return tuple(i for i in ('addL','addR','snap256','tieFirst')+(('u24',) if include_24 else ()) if d[i]!=d['id'])
def region(page,a):
    if not page:return 'none'
    if page!=7:return 'before_page' if page<7 else 'after_page'
    return 'head' if a<379401 else 'focus' if a<565695 else 'tail'
def window(s,x,y,r):
    for v in range(max(0,y-r),min(H,y+r+1)):
        for u in range(max(0,x-r),min(W,x+r+1)):
            yield (s,u,v)
def snapshot():
    allpix=index(asnum(rows(J/'cpu/pixels.csv')))
    files=[J/'cpu/pixels.csv',J/'cpu/geometry.csv',J/'analyze.py',J/'common.py',J/'tile_points.csv',J/'ff_points.csv',
           R/'expected_f.csv',R/'expected_tile.csv',R/'replay1/geometry.csv',S/'sources.csv',S/'registry.csv',A/'pipeline.rs',
           A/'geometry.rs',A/'scene.rs',A/'bench219/F/daylight.metal',B/'shaders/post.wgsl',S/'policy.py',
           D/'jobs/D1/r2/context.rs']
    actual=asnum(rows(J/'cpu/geometry.csv'));reference=asnum(rows(R/'replay1/geometry.csv'))
    assert len(actual)==len(reference)==22
    for a,b in zip(actual,reference):
        assert all(a[k]==b[k] for k in a if k!='faces')
    # Compare a second team's independently encoded CPU buffers at all available centers.
    checks=[]
    for s in (211,325,490,524,558,565,610):
        path=C/f'context-{s}.z';files.append(path)
        binary=zlib.decompress(path.read_bytes());assert len(binary)==W*H*32
        n=0;errs=Counter()
        for (t,x,y),d in allpix.items():
            if t!=s:continue
            n+=1
            p,kind,tag,draw,first,z,z2,edge,sf,sp,stag,hits,zs=struct.unpack_from('<BBBBIIIfIBBHI',binary,(y*W+x)*32)
            for field,val in [('id',(p<<24)|first),('snap256',(sp<<24)|sf),('tag',tag),('z',z),('z2',z2),('hits',hits),('zsnap',zs)]:
                if val!=d[field]:errs[field]+=1
        checks.append((s,n,*[errs[k] for k in ('id','snap256','tag','z','z2','hits','zsnap')]))
    table('context_check.csv','serial,n,owner_diff,snap_diff,tag_diff,z_diff,z2_diff,hits_diff,zsnap_diff',checks)
    assert all(not any(x[2:]) for x in checks),checks
    pix_tile=index(asnum(rows(J/'tile_points.csv')))
    pix_ff=index(rows(J/'ff_points.csv'))
    assert len(pix_tile)==2112 and len(pix_ff)==23
    assert not (set(pix_tile)&set(pix_ff))
    assert all(k in allpix for p in [*pix_tile,*pix_ff] for k in window(*p,4))
    assert {k for k,p in allpix.items() if p['flags']&8}=={(325,x,y) for y in range(640,736) for x in range(704,832)}
    assert allpix.keys()=={k for p in [*pix_tile,*pix_ff] for k in window(*p,4)}|{(325,x,y) for y in range(640,736) for x in range(704,832)}
    full=groups(R/'expected_f.csv');tile=groups(R/'expected_tile.csv')
    ptiles=defaultdict(list);tp=defaultdict(list)
    for s in tile:
        for d in tile[s]:ptiles[s,d['page']].append(d);tp[s,d['page']].append(d['first_index'])
    original=defaultdict(list);op=defaultdict(list);objects={x['id']:x for x in rows(S/'registry.csv')}
    for x in rows(S/'sources.csv'):
        p=int(x['page'])
        assert int(x['first_index'])==(int(original[p][-1]['end_index']) if original[p] else 0)
        original[p].append(x);op[p].append(int(x['first_index']))
    for i,v in enumerate(actual,1):assert int(original[i][-1]['end_index'])==v['indices']
    @lru_cache(maxsize=250000)
    def map_key(s,key):
        if not key:return (0,0,'','','','','','','','','','','','','','')
        p,a=key>>24,key&0xffffff
        t=ptiles[s,p][bisect_right(tp[s,p],a)-1]; parent=full[s][t['f_draw0']]
        assert t['first_index']<=a<a+3<=t['end_index'] and a%3==0
        src=original[p][bisect_right(op[p],a)-1]
        assert int(src['first_index'])<=a<a+3<=int(src['end_index']) and int(src['tile'])==t['tile_first0']
        layer=int(src['layer'])
        assert layer==actual[p-1]['layer']
        fstart,tstart=parent['first_index'],t['first_index']
        cmp='rebase' if tstart!=fstart else ('same_start' if t['end_index']!=parent['end_index'] else 'whole')
        return p,a,layer,src['id'],src['style'],t['tile_first0'],parent['draw0'],t['draw0'],fstart,parent['end_index'],tstart,t['end_index'],(a-fstart)//3,(a-tstart)//3,cmp,t['index_bytes']
    points=[];need=defaultdict(dict)
    for cls,src in [('tile',pix_tile),('ff',pix_ff)]:
        for k,c in sorted(src.items()):
            v=allpix[k]
            s,x,y=k
            a=map_key(s,v['id'])
            p,i,layer,obj,style,tile_id,fd,td,fl,fh,tl,th,pid,tpid,cmp,width=a
            if not p:
                assert not v['hits']
            else:
                if obj!='?':
                    rec=objects[obj]
                    assert int(rec['layer'])==layer and int(rec['face0'])<=v['face0']<int(rec['face1'])
                pair=(p,v['v0'],v['tag'])
                assert need[layer].setdefault(v['face0'],pair)==pair
            if cls=='ff':
                # The recorded second F draw has no local-ID change. Suppress hypothetical TILE fields.
                td=fd;tl,th=fl,fh;tpid=pid;cmp='whole' if p else ''
            n=[allpix[j] for j in window(s,x,y,4)]
            mask=set()
            for z in n:
                mask.update(z[q] for q in ('id','addL','addR','snap256','tieFirst'))
            support=[map_key(s,key) for key in mask]
            region0=region(p,i)
            entirely=int(all(region(b[0],b[1])==region0 for b in support))
            window_reset=int(any(b[14]=='rebase' for b in support) and cls=='tile')
            window_split=int(any(b[14] in ('rebase','same_start') for b in support) and cls=='tile')
            gaps=[d['z']-d['z2'] for d in n if d['z2']]
            dv=[int(c['d'+q]) for q in 'BGRA']
            points.append(dict(mode=cls,serial=s,x=x,y=y,peak=int(c['peak']),dB=dv[0],dG=dv[1],dR=dv[2],dA=dv[3],
                page=p,first=i if p else '',layer=layer,face0=v['face0'] if p else '',v0=v['v0'] if p else '',tag=v['tag'] if p else '',
                object=obj,style=style,tile0=tile_id,F_draw=fd,compare_draw=td,F_lo=fl,F_hi=fh,compare_lo=tl,compare_hi=th,
                F_local=pid,compare_local=tpid,boundary=cmp,width=width,region=region0,hits=v['hits'],z=v['z'],runner=v['z2'],
                gap_ulp=v['z']-v['z2'] if v['z2'] else '',max_reduction_ULP=max(abs(v['z']-v['zL']),abs(v['z']-v['zR'])),
                changed_owners=' '.join(variants(v,True)),same_region_r4=entirely,rebase_r4=window_reset,split_r4=window_split,
                any_mode32_r4=int(any(variants(z) for z in n)),any_tie_r4=int(any(d['z2'] and d['z']==d['z2'] for d in n)),
                min_gap_r4=min(gaps) if gaps else '',u16_r4=int(any(b[15]==2 for b in support)),
                same_triangle_r4=int(len(mask)==1 and 0 not in mask)))
    table('points.csv',','.join(points[0]),[list(x.values()) for x in points])
    print((J/'context_check.csv').read_text())
    check_raw(need,files)
    summary(allpix,points)
    listed(files,'analysis_inputs.sha256')
def check_raw(need,files):
    # Revisit the original before clustering, independently of the Rust implementation.
    meshes=[];page=0
    folders=[150,150,152,152,150,152,150,154]
    for layer,pkg in enumerate(folders,1):
        path=B/f'assets/atlas{pkg}/{layer:02}.z';files.append(path)
        data=zlib.decompress(path.read_bytes());magic,count,nv,ni=struct.unpack_from('<8sIII',data)
        assert magic==b'KOVIK005';pos=20;vertex=0;page+=1;n=0;idx=0
        wanted=need.get(layer,{})
        for face in range(count):
            if vertex>=1_000_000:page+=1;vertex=0
            nvf=data[pos];tag=data[pos+2]
            assert nvf in (3,4)
            end=pos+6+nvf*12+12*int(24<=tag<=27)
            if face in wanted:
                assert wanted[face]==(page,vertex,tag)
                d=struct.unpack_from('<'+'f'*3*nvf,data,pos+6)
                meshes.append((layer,face,page,vertex,nvf,tag,sha(data[pos:end]),*[' '.join(f'{v:.7f}' for v in d[q::3]) for q in range(3)]))
            vertex+=nvf;n+=nvf;idx+=3*(nvf-2);pos=end
        assert n==nv and idx==ni
    assert page==22 and len(meshes)==sum(map(len,need.values()))
    print('Original polygons re-read directly',len(meshes))
    table('source_faces.csv','layer,face0,page,v0,vertices,tag,raw_sha256,xs,ys,zs',meshes)
def summary(allpix,points):
    z=[]
    for mode,flag,ser in [('TILE',1,fixed),('FF',2,()),('Xwindow',8,()),('full_query',0,())]:
        for sn in [0,*ser]:
            p=[d for k,d in allpix.items() if (not sn or k[0]==sn) and (flag==0 or d['flags']&flag)]
            gap=[d['z']-d['z2'] for d in p if d['z2']]
            z.append([mode,sn,len(p),sum(d['id']!=0 for d in p),sum(bool(d['z2']) for d in p),min(gap) if gap else '',
                      *[sum(d[k]!=d['id'] for d in p) for k in ('addL','addR','snap256','tieFirst','u24')],
                      max([max(abs(d['z']-d['zL']),abs(d['z']-d['zR'])) for d in p] or [0]),sum(d['z']!=d['zsnap'] for d in p)])
    table('depth.csv','set,serial_or_zero,centers,covered,has_runner,min_gap_ULP,F32_left,F32_right,snap256,tie_first,stress_u24,max_delta_ulp_F32,snap_depth_changes',z)
    print((J/'depth.csv').read_text())
    tile=[r for r in points if r['mode']=='tile'];ff=[r for r in points if r['mode']=='ff']
    groups=[]
    for s in [0,*fixed]:
        for region_key in ['all','head','focus','tail','before_page','after_page','none']:
            g=[r for r in tile if (r['serial']==s or not s) and (region_key=='all' or r['region']==region_key)]
            if not g and region_key!='all':continue
            groups.append([s,region_key,len(g),max([r['peak'] for r in g] or [0]),
                     *[sum(r['boundary']==b for r in g) for b in ['rebase','same_start','whole']],
                     *[sum(r[key] for r in g) for key in ['same_region_r4','same_triangle_r4','split_r4','rebase_r4','any_mode32_r4','any_tie_r4','u16_r4']],
                     sum(r['tag']==32 for r in g),sum(r['width']==2 for r in g)])
    table('support.csv','serial_or_zero,page7_region,n,peak,rebase,same_start,whole,same_region_r4,same_triangle_r4,split_r4,rebase_r4,any_mode32_r4,any_tie_r4,u16_r4,tag32,u16_centers',groups)
    print((J/'support.csv').read_text())
    owner=lambda r:(r['page'],r['first'])
    sets=[]
    for left,right in [(325,490),(211,325),(211,490),(490,565),('ALL','FF')]:
        aa=tile if left=='ALL' else [r for r in tile if r['serial']==left]
        bb=ff if right=='FF' else [r for r in tile if r['serial']==right]
        for key in [('page',),('page','tile0'),('object',),('layer','face0'),('page','first'),('page','tag'),('serial','page','first')]:
            def field(r):return tuple(r[k] for k in key)
            def count(v):return Counter(field(r) for r in v if r['page'] and (key!=('object',) or r['object']!='?'))
            a,b=count(aa),count(bb); common=a.keys()&b.keys()
            sets.append((left,right,'+'.join(key),len(a),len(b),len(common),sum(a[k] for k in common),sum(b[k] for k in common)))
    table('source_overlap.csv','left,right,key,left_unique,right_unique,common_keys,left_hits,right_hits',sets)
    src=defaultdict(Counter)
    for r in points:
        if r['page'] and r['object']!='?':
            key='ff' if r['mode']=='ff' else str(r['serial'])
            src[r['object']][key]+=1
    table('objects.csv','object,211,325,490,565,610,ff',[[o,*[v[str(k)] for k in (*fixed,'ff')]] for o,v in sorted(src.items())])
    for r in tile:
        if r['serial']!=490:continue
        assert r['width'] in ('',4)
    counter=Counter((r['region'],r['any_mode32_r4']) for r in tile if r['serial']==490)
    print('490 region,depth-sensitive windows',counter)
if __name__=='__main__':snapshot()
