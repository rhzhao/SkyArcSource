"""Stop221 / V1. Host CPU-only reconstruction. No app or device access."""
import csv, hashlib, json, os, re, subprocess, tempfile
from collections import Counter, defaultdict
from pathlib import Path

D=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
HERE=Path(__file__).resolve().parent
J=D/'jobs/05/Stop221/V1'
P=D/'packages/dev221c/proof/src'
A=P/'graphics/src/apple'
R=D/'frames/b221/images'
I=D/'images/b221'
LOCK='844f4640fe1f8c8aa91bfbfe6081225b98e3ccc662a2c36fd8e116057e1cd4b7'
LAYERS=[(150,1),(150,2),(152,3),(152,4),(150,5),(152,6),(150,7),(154,8)]
INPUTS={}
STATS=('batches','candidates','tris','candidate_tris')
if not __debug__:
    raise RuntimeError('Assertions must be enabled')

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1<<20),b''):h.update(chunk)
    return h.hexdigest()

def take(path,expected=None):
    assert D in path.resolve().parents and path.is_file() and not path.is_symlink(),path
    if path not in INPUTS:INPUTS[path]=sha(path)
    assert expected is None or INPUTS[path]==expected,path
    return path

def read(path):return json.loads(take(path).read_text())

def rows(path):
    with path.open(newline='') as src:
        stream=csv.DictReader(src,strict=True)
        for row in stream:
            assert None not in row and None not in row.values(),path
            yield row

def write(path,lines):
    with path.open('x',newline='') as out:
        emit=csv.DictWriter(out,fieldnames=list(lines[0]),lineterminator='\n')
        emit.writeheader()
        emit.writerows(lines)

def checked_run(path,period,arm):
    m=read(path/'run.json')
    done=read(path/'complete.json')
    assert m['build']==221 and m['period']==period and m['quality']==1 and m['weather']==0
    assert m['model']=='Arc07' and m['arm']==arm and m['lock']==LOCK and m['run']==done['run']
    assert m['mode']==('nora-stages' if arm=='VO' else 'photos')
    assert ('--v3-proof' in m['args'])==(arm=='VO')
    if arm=='VO':
        assert INPUTS[path/'complete.json']==read(I/'evV1/verify.json')['evidence'][str(path.relative_to(R))]
    names=['run.json','data/route218.csv','data/flight.csv']
    if arm=='VO':
        names += ['data/'+n for n in ['v1.frames.csv','v3.frames.csv','v3.rows.csv','v3.pages.csv','v3.groups.csv','v3.seal','nora219.json']]
        assert (path/'data/v3.seal').read_text().strip()=='VO,690,'+m['run']
        meta=read(path/'data/nora219.json')
        assert meta['run']==m['run'] and meta['rows']==690 and meta['interrupted'] is False
    else:
        assert m['ids']==['%02d'%(i+14*period) for i in range(1,15)]
        names+=['data/'+s+'.png' for s in m['ids']]
    for name in names:take(path/name,done['hashes'][name])
    route=list(rows(path/'data/route218.csv'))
    flight=list(rows(path/'data/flight.csv'))
    assert len(route)==len(flight)==(690 if arm=='VO' else 14)
    for serial,(r,f) in enumerate(zip(route,flight),1):
        assert r['serial']==str(serial) and r['arm']==r['actual']==r['requested']==arm
        assert r['library_origin']=='A' and r['resources']=='b7223c8befd5f07a'
        assert r['library']==str(period+2)
        assert f['period']==str(period) and f['quality']==f['fx']==f['rt']=='1'
        assert (f['w'],f['h'],f['out_w'],f['out_h'])==('1536','1081','2853','2007')
        assert f['status']=='4' and f['interrupted']==f['weather']=='0'
        if arm=='VO':
            assert abs(float(f['t'])-(serial-61)/30)<0.00001
        else:assert f['id']==m['ids'][serial-1]
    return path,m,flight,route

def inputs():
    take(D/'reviews/measure/edge-stop-221.md')
    proof=read(take(P.parent/'valid.json',LOCK))
    v=read(I/'evV1/verify.json')
    assert proof['source']==v['source'] and v['lock']==LOCK and proof['tag']=='dev221c'
    take(I/'evV1/stats.csv',v['stats'])
    for period in range(2):
        allowed=read(D/f'device/v-allowed-221-{period}-1.json')
        assert allowed['lock']==LOCK and allowed['for_photos_only']
    for name in ('scene','geometry','v219','c04b219','trial','v3','v3_core','route','route/nora','frame'):
        take(A/(name+'.rs'))
    for name in ('world.rs','world/kovik.rs'):take(P/'graphics/src'/name)
    return {arm:[checked_run(R/folder/name,p,arm) for p,name in enumerate(pair)]
            for arm,folder,pair in [('VO','voProof',('01-VO-d0q1','02-VO-d1q1')),
                ('V','vFixed',('02-V-d0q1','01-V-d1q1')),('A','fixed01',('02-A-d0q1','01-A-d1q1'))]}

def model(out,runs):
    def block(text,start,end):
        a=text.index(start)
        return text[a:text.index(end,a)]
    scene=(A/'scene.rs').read_text()
    geom=(A/'geometry.rs').read_text()
    core=(A/'v219.rs').read_text()
    assert 'EDGE_ENABLED: bool = true' in core
    assert 'for ix in draws { m.draw(e, ix.clone()); }' in scene
    assert 'u64::from(ix.start) * width' in geom and 'ix.len() as u64' in geom
    for f in ('v219.rs','c04b219.rs','route.rs'):(out/f).write_bytes((A/f).read_bytes())
    world=(P/'graphics/src/world.rs').read_text()
    city=(P/'graphics/src/world/kovik.rs').read_text()
    nora=(A/'route/nora.rs').read_text()
    (out/'cluster.rs').write_text('impl Mesh {\n'+block(world,'    fn cluster(','    fn landmarks(')+'}\n')
    (out/'pack.rs').write_text(block(city,'struct Pack<','pub(super) fn port_clear')+
        block(city,'fn flush(batch:', '    let m = scene;')+'}\n')
    (out/'camera.rs').write_text('const DURATION:f32=21.;\n'+block(nora,'type Knot =','pub fn fly('))
    (out/'select.rs').write_text(block(scene,'fn planes(','fn send(')+block(scene,"fn subset<'a>(",'// Same uniforms, material functions'))
    gates=block(scene,'        let visible = |sides:', '        let proxy = if quad')
    (out/'gates.rs').write_text('{\n'+gates+'move |t: &Tile| visible(&clip,t) && range(t,1.)\n}\n')
    (out/'planner.rs').write_bytes((HERE/'planner.rs').read_bytes())
    tool=Path((P/'.local/rust-home').read_text().strip())/'rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc'
    deps=D/'target/native-82777499fe4033d6c6bb/release/build'
    cmd=[tool,'--edition=2021','-C','opt-level=1','planner.rs','-o','plan']
    for name,tag in [('glam','a9b74585eb23c0a3'),('sky_world','e95172daf69d0bab'),('flate2','21e91b89807056fe'),('bytemuck','b407a64899f084ca')]:
        lib=take(deps/name.replace('_','-')/tag/'out'/f'lib{name}-{tag}.rlib')
        cmd+=['--extern',f'{name}={lib}']
    for path in deps.glob('*/*/out'):cmd+=['-L','dependency='+str(path)]
    env=dict(os.environ,HOME=str(out),TMPDIR=str(out),CLANG_MODULE_CACHE_PATH=str(out/'clang'))
    subprocess.run(cmd,env=env,cwd=out,check=True)
    data=[take(P/f'graphics/assets/atlas{a}/{b:02}.z') for a,b in LAYERS]
    books=[x[0]/'data/v3.rows.csv' for x in runs['VO']]
    subprocess.run([out/'plan',*books,*data],env=env,cwd=out,check=True)

def photos(out,runs):
    diag=I/'edgeDiag1'
    meta=read(diag/'manifest.json')
    for f in ('coverage.csv','coordinates.csv','matched.csv'):take(diag/f,meta['files'][f])
    raw=list(rows(take(I/'vFixed.csv',meta['source'])))
    pairs={(r['image'][:2],r['arm']):r for r in raw}
    assert len(raw)==len(pairs)==56
    pixels=defaultdict(dict)
    for p in rows(diag/'coordinates.csv'):
        xy=int(p['x']),int(p['y'])
        a,v=(tuple(map(int,p[k].split())) for k in ('a','v'))
        diff=max(abs(x-y) for x,y in zip(a,v))
        points=pixels[p['image']]
        assert len(a)==len(v)==4 and xy not in points and diff==int(p['peak'])>0
        points[xy]=(diff,a,v)
    evidence=[]
    for i,diagrow in enumerate(rows(diag/'coverage.csv')):
        n='%02d'%(i+1)
        period,j=divmod(i,14)
        a,b=pairs[n,'A'],pairs[n,'V']
        assert diagrow['image']==n and int(diagrow['period'])==period
        assert diagrow['candidate']==b['sha256'] and diagrow['original']==b['base_sha']==a['sha256']
        assert all(diagrow[k]==b[k] for k in ('changed','peak','over8'))
        assert a['run']==b['reference']
        for arm,row in [('A',a),('V',b)]:
            path,m,flight,route=runs[arm][period]
            assert m['run']==row['run'] and INPUTS[path/'data'/row['image']]==row['sha256']
            assert flight[j]['id']==n and route[j]['serial']==str(j+1)
        fa=runs['A'][period][2][j]
        assert all(flight[j][k]==fa[k] for k in ('id','scene','t','x','y','z','bank','yaw','pitch'))
        assert all(route[j][k]==diagrow['rejected' if k=='candidates' else k] for k in STATS)
        pts=pixels[n]
        assert len(pts)==int(b['changed']) and sum(v[0]>8 for v in pts.values())==int(b['over8'])
        assert max((v[0] for v in pts.values()),default=0)==int(b['peak'])
        if pts:
            x,y,ch=b['at'].split(',')
            peak,a_rgba,v_rgba=pts[int(x),int(y)]
            assert peak==int(b['peak'])==abs(a_rgba['RGBA'.index(ch)]-v_rgba['RGBA'.index(ch)])
        evidence.append(dict(image=n,period=period,scene=fa['scene'],serial=j+1,run=m['run'],
            changed=b['changed'],peak=b['peak'],peak_at=b['at'],over8=b['over8'],
            **{k:route[j][k] for k in STATS},omitted_ix_from_counter=3*int(route[j]['candidate_tris'])))
    assert len(evidence)==28
    for match in rows(diag/'matched.csv'):
        d,e=(set(pixels[match[k]]) for k in ('day','dusk'))
        assert (len(d&e),len(d|e))==(int(match['common']),int(match['union']))
    d,e=(set(pixels[k]) for k in ('07','21'))
    assert (len(d&e),len(d|e))==(284,542)
    for n in ['07','21']:print('fixed RGBA',n,'(2443,1341)',pixels[n][2443,1341])
    old=list(rows(take(I/'vFixed-old.csv')))
    assert {(r['image'],r['label']) for r in old}=={(i,l) for i in ('01.png','15.png') for l in 'ML'} and len(old)==4
    for r in old:
        n=r['image'][:2]
        assert r['original']==pairs[n,'A']['sha256'] and r['candidate']==pairs[n,'V']['sha256']
        x,y,w,h=[int(r[k]) for k in ('x','y','w','h')]
        assert (x,y,w,h)=={'M':(930,995,12,12),'L':(67,724,7,5)}[r['label']]
        assert r['count']==r['peak']=='0' and not any(x<=a<x+w and y<=b<y+h for a,b in pixels[n])
    print('fixed V views',len(evidence),'changed',sum(bool(int(r['changed'])) for r in evidence),
        'pixels',sum(int(r['changed']) for r in evidence),'over8',sum(int(r['over8']) for r in evidence),'old clusters 01/15 both zero')
    write(out/'observed.csv',evidence)

def scopes(basis,i):
    if basis=='fixed_model':return ['photos14']+(['07_21'] if i==7 else [])
    result=['all690','lead60' if i<=60 else 'route630']
    for name,begin in [('port',247),('dome',319),('east',550)]:
        if begin<=i<begin+30:result.append(name)
    return result

def check_frames(out,runs):
    totals=defaultdict(Counter)
    pages=list(rows(out/'pages.csv'))
    assert len(pages)==704*22
    for index,r in enumerate(pages):
        frame,page=divmod(index,22)
        basis='fixed_model' if frame<14 else 'vo_model'
        i=frame+1 if frame<14 else frame-13
        assert (r['basis'],int(r['serial']),int(r['page']))==(basis,i,page+1)
        totals[basis,i].update({k:int(r[k]) for k in STATS+('selected','draws','planned')})
    ref=list(rows(I/'evV1/stats.csv'))
    for period,(path,m,flight,route) in enumerate(runs['VO']):
        data=path/'data'
        p3=list(rows(data/'v3.pages.csv'))
        v1=list(rows(data/'v1.frames.csv'))
        v3=list(rows(data/'v3.frames.csv'))
        groups=iter(rows(data/'v3.groups.csv'))
        assert len(p3)==22*690 and len(v1)==len(v3)==690
        for p,q in zip(pages[14*22:],p3):
            assert all(p[k]==q[k] for k in ('serial','page','parents','indices','main_width','selected','draws'))
            assert q['generation']==q['page'] and q['width']=='4'
        for i,(r,t,u) in enumerate(zip(route,v1,v3),1):
            assert all(t[k]==u[k] for k in u) and t['valid']=='1' and t['serial']==str(i)
            assert t['a_hash']==t['merged_hash'] and t['arm']=='VO'
            assert t['uploads']==v1[0]['uploads'] and t['pages']=='23' and t['compact']=='22'
            assert all(t[k]==r[k] for k in STATS)
            assert int(t['draws'])>=totals['vo_model',i]['draws']
            slots=int(r['batches'])
            for g,lo in enumerate(range(0,max(1,slots),8190)):
                expected=[i,period,1536,1081,2+period,g,lo,min(8190,slots-lo),1,2]
                assert list(map(int,next(groups).values()))==expected
        assert next(groups,None) is None
        assert [i for i,t in enumerate(v1,1) if int(t['batches'])==0]==list(range(652,691))
        for scope,key in [('port','port'),('dome','dome'),('east','east'),('route630','all'),('lead60','lead')]:
            match,=[r for r in ref if r['period']==str(period) and r['scope']==key]
            sample=[r for i,r in enumerate(v1,1) if scope in scopes('vo_model',i)]
            assert len(sample)==int(match['frames'])
            assert all(sum(int(r[k]) for r in sample)==int(match[k]) for k in STATS+('draws',)),key
        for arm,basis in [('VO','vo_model'),('V','fixed_model')]:
            for i,row in enumerate(runs[arm][period][3],1):
                assert all(totals[basis,i][k]==int(row[k]) for k in STATS),(period,arm,i)
        print('period',period,'VO 690 x 22 pages, slots, groups, route, V1 / V3, 39 empty, fixed 14 x four V counters agree')
    return totals

def kind(removed,l,r):
    return 'whole' if removed else 'both' if l and r else 'head' if l else 'tail' if r else 'same'

def summarize(out,totals):
    groups,parents,frames=defaultdict(Counter),defaultdict(Counter),defaultdict(Counter)
    for row in rows(out/'ranges.csv'):
        b=row['basis']
        r={k:int(v) for k,v in row.items() if k not in ('basis','parent_ends')}
        i=r['serial']
        a,z,l,h=(r[k] for k in ('a_first','a_end','keep_first','keep_end'))
        omitted=l==h
        assert (omitted and l==h==0) or a<=l<h<=z
        left,right=(0,0) if omitted else (l-a,z-h)
        cut=kind(omitted,left,right)
        ix=z-a
        kept=h-l
        saved=ix-kept
        w=r['width']
        assert w== (2 if r['page']==3 else 4) and (w==4 or saved==0)
        assert saved==r['whole_ix']+r['partial_head_ix']+r['partial_tail_ix']
        assert (saved>0)==(r['proposals']>0) and ix%3==kept%3==0
        n=r['tile1']-r['tile0']+1
        scopes_i=scopes(b,i)
        ends=[int(x) for x in row['parent_ends'].split('|')]
        assert len(ends)==n and ends[-1]==z
        p0=a
        local=Counter()
        for p1 in ends:
            assert p0<p1
            dl,dr=max(l,p0),min(h,p1)
            gone=dl>=dr
            x,y=(0,0) if gone else (dl-p0,p1-dr)
            part=kind(gone,x,y)
            pi=p1-p0
            loss=pi if gone else x+y
            local.update(whole_parents=int(gone),whole_ix=pi if gone else 0,partial_head_ix=x,
                         partial_tail_ix=y,partial_parents=int(bool(x or y)),both_parents=int(bool(x and y)))
            for scope in scopes_i:
                parents[b,scope,part].update(parents=1,a_ix=pi,head_ix=x,tail_ix=y,omit_ix=loss,omit_bytes=w*loss)
            p0=p1
        assert all(r[k]==local[k] for k in local)
        vals=dict(a_draws=1,planned_draws=int(not omitted),removed_draws=int(omitted),
              offset_changed=int(left>0),shorter_draws=int(saved>0 and not omitted),
              parents=n,joins_before=n-1,joins_after=n-r['whole_parents']-int(not omitted),
              slots=r['slots'],proposals=r['proposals'],a_ix=ix,keep_ix=kept,omit_ix=saved,
              a_bytes=ix*w,omit_bytes=saved*w,whole_draw_ix=ix if omitted else 0,
              head_ix=left,tail_ix=right,**local)
        assert frames[b,i]['slots']==r['first_slot']
        frames[b,i].update(vals)
        for scope in scopes_i:
            for merge in ('all','single' if n==1 else 'merged'):
                for category in ('all',cut):
                    groups[b,scope,merge,category].update(vals)
    cols=tuple(vals)
    def expand(c):return {k:c[k] for k in cols}
    stamp=[]
    for (b,i),ref in totals.items():
        f=frames[b,i]
        assert [ref[k] for k in STATS]==[f['slots'],f['proposals'],f['a_ix']//3,f['omit_ix']//3]
        assert (ref['selected'],ref['draws'],ref['planned'])==(f['parents'],f['a_draws'],f['planned_draws'])
        assert f['whole_parents']-(f['joins_before']-f['joins_after'])==f['removed_draws']
        stamp.append(dict(basis=b,serial=i,**expand(f)))
    write(out/'frames.csv',stamp)
    write(out/'draw_classes.csv',[dict(basis=b,scope=s,composition=m,change=c,**expand(v))
        for (b,s,m,c),v in sorted(groups.items())])
    write(out/'parent_classes.csv',[dict(basis=b,scope=s,change=c,**v)
        for (b,s,c),v in sorted(parents.items())])
    for (b,s,m,c),v in sorted(groups.items()):
        if m==c=='all':
            assert sum(p['omit_ix'] for (x,y,_),p in parents.items() if (x,y)==(b,s))==v['omit_ix']
            assert v['whole_draw_ix']+v['head_ix']+v['tail_ix']==v['omit_ix']
            print(b,s,'A draws',v['a_draws'],'modeled',v['planned_draws'],'indices',v['a_ix'],'omitted',v['omit_ix'],'bytes',v['omit_bytes'])

def main():
    assert J.is_dir() and not J.is_symlink()
    out=Path(tempfile.mkdtemp(prefix='archive-',dir=J/'tmp'))
    print(out,flush=True)
    runs=inputs()
    photos(out,runs)
    model(out,runs)
    summarize(out,check_frames(out,runs))
    (out/'inputs.sha256').write_text(''.join(f'{value}  {path}\n' for path,value in sorted(INPUTS.items())))
    print('Verified host reconstruction. No V flight was observed or inferred from VO.')

if __name__=='__main__':main()
