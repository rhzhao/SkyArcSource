"""D1 R4 single-CPU offline Arc07 registration. Independent of Metal and project builds."""
import os,sys,subprocess,itertools,collections
from pathlib import Path
Q=Path(__file__).resolve().parent
sys.path.insert(0,str(Q.parent/'r3'))
import inputs as u, build as b,registration as g, independent as indep
from inputs import R,D,T,J,B,S,M,Y,G,W,H,digest,table,nums,xy,read,store,np,csv,json,hashlib,Counter,defaultdict
V=Y/'x550v1'
ORDER=[211,*range(289,349),490,*range(520,580),610]
LOCK=[296,314,322,325,333,523,524,530,534,550,558,565]
NAMES=('x550a','x550b','x550c','xmotion01')
PRIOR=[(314,626,278),(322,924,283),(333,573,267),(523,936,207)]
def guard():
    assert __debug__ and sys.dont_write_bytecode
    assert str(Q)=='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r4'
    assert Path.cwd().parent==Q and Path(os.environ['TMPDIR']).resolve()==Q/'tmp'
    assert Path.cwd().resolve()==Path.cwd()
def locked():
    guard()
    assert digest(T/'handoff.sha256')=='0bfb31c16fffcc843b612ed7f03edc837ca7f862fa1f0be7882759053c8ca935'
    for root,p in [(T,T/'handoff.sha256'),(D,M/'inputs-lock.sha256')]:
        digest(p)
        for line in p.read_text().splitlines():
            stamp,k=line.split('  ',1)
            assert digest(root/k)==stamp,k
    b.verify()
    for path in [V/'inputs.sha256',D/'tools/xfull/check550.py',D/'work/labfull/graphics/src/apple/pilot231.metal',
                 S/'geometry.rs',S/'scene.rs',S/'frame.rs',B/'src/world/grove.rs',B/'src/world.rs',G]:digest(path)
def rgba(a):
    return ''.join(f'{int(i):02x}'for i in a[[2,1,0,3]])
def pins_v():
    return {k:h for h,k in (s.split('  ',1) for s in (V/'inputs.sha256').read_text().splitlines())}
def audit_points():
    frames=read(V/'frames.csv');setfr={(r['group'],r['process'],int(r['serial']),r['layer']):r for r in frames}
    assert len(frames)==len(setfr)==3012
    pairs=read(V/'pairs.csv'); pts=read(V/'points.csv')
    assert len(pts)==284 and len(pairs)==5349 and len(set(tuple(r.values())for r in pts))==len(pts)
    raw=defaultdict(list);deltas=defaultdict(list);pairs_ok=[]
    for r in pts:
        ident=(r['group'],r['a'],r['b'],int(r['serial']),r['layer'])
        raw[ident].append((*nums(r,'x y'),*nums(r,'dR dG dB dA')))
    pins=pins_v()
    entries=defaultdict(list)
    for r in pairs:
        a,b=r['a'],r['b']
        if 'N'in(a,b):continue
        group,s,layer=r['group'],int(r['serial']),r['layer']
        ident=(group,a,b,s,layer); n=int(r['px'])
        side=[setfr[group,k,s,layer]for k in(a,b)]
        assert (side[0]['sha']==side[1]['sha'])==(n==0)
        assert len(raw.get(ident,[]))==n
        if not n:continue
        assert layer in ('main','post')
        im=[]
        for item in side:
            k=item['process'];f=M/(group+'-'+k)/('main'if layer=='main'else '')/f'{s}-0000.bgra'
            assert digest(f)==item['sha']==pins[str(f.relative_to(D))]
            im.append(np.fromfile(f,'u1').reshape(H,W,4))
        sub=im[1].astype('<i2')-im[0]
        yy,xx=np.nonzero(np.any(sub,axis=2))
        assert len(xx)==n and int(abs(sub).max())==int(r['peak'])
        assert hashlib.sha256(sub[:,:,[2,1,0,3]].astype('<i2').tobytes()).hexdigest()==r['signed_rgba16']
        event=[(int(x),int(y),*map(int,sub[y,x,[2,1,0,3]]))for y,x in zip(yy,xx)]
        assert event==raw.pop(ident)
        pairs_ok.append((*ident,n,int(r['peak']),r['signed_rgba16']))
        for x,y,*d in event:
            out='F1' if s in (523,530) else 'D'
            assert (a==out)^(b==out)
            i=0 if a==out else 1
            if i==0:d=[-v for v in d]
            item=(group,out,rgba(im[1-i][y,x]),rgba(im[i][y,x]),*d)
            entries[(s,x,y,layer)].append(item)
    assert not raw
    table('image_tests.csv','group a b serial layer pixels peak signed_rgba16',pairs_ok)
    rows=[];centers={}
    for (s,x,y,layer),events in sorted(entries.items()):
        assert len(set(events))==1 and len(events)==(3 if s==550 else 4)
        group,out,base,exc,*delta=events[0]
        kind='same' if out=='F1' else 'alt'
        rows.append((s,x,y,layer,kind,len(events),group,out,base,exc,*delta))
        if layer=='main':centers[(s,x,y)]=kind
    assert Counter(centers.values())=={'same':7,'alt':15}
    assert sum(v[5]for v in rows if v[3]=='main')==81
    assert not set(centers)&{xy(r)for r in read(T/'proof/points.csv')}
    table('xpositions.csv','serial x y layer family pair_events group exception reference_rgba exception_rgba dR dG dB dA',rows)
    assert [xy(r)for r in read(T/'proof/points.csv')if r['class']=='main']==PRIOR
    for q in PRIOR:centers[q]='prior'
    table('points.csv','serial x y family', [(*q,k)for q,k in sorted(centers.items())])
    print('images',len(pairs_ok),'positive pairs, 81 main events -> 22 centers, post positions',len(rows)-22,flush=True)
    return centers,setfr
def inputs(centers,setfr,labs):
    control={(s,768,540) for s in LOCK}
    control|={(325,806,640),(325,893,340),(325,2,979)}
    extra={xy(r)for r in read('xpositions.csv')if r['layer']=='post'}
    pixels=set();windows=[]
    for q in sorted(set(centers)|control|extra):
        s,x,y=q;rad=12 if q in centers else 4
        a,b,c,d=max(x-rad,0),min(x+rad+1,W),max(y-rad,0),min(y+rad+1,H)
        pixels|={(s,i,j)for j in range(c,d)for i in range(a,b)}
        windows.append((*q,centers.get(q,'post' if q in extra else 'control'),a,b,c,d))
    assert {p[0]for p in pixels}==set(LOCK)
    table('windows.csv','serial x y family x_begin x_end y_begin y_end',windows)
    table('pixels.csv','serial x y',sorted(pixels))
    expected=read(D/'jobs/D3/r2/expected_f.csv'); draws=defaultdict(list)
    for r in expected:
        s=int(r['serial']);assert int(r['draw0'])==len(draws[s])
        draws[s].append(nums(r,'page first_index end_index index_bytes')+(0,))
    table('expected_f.csv',' '.join(expected[0]),[r.values()for r in expected if int(r['serial'])in LOCK])
    views={int(r['serial']):r for r in read(D/'jobs/D2/r2/views.csv')}
    assert sorted(views)==sorted(draws)==ORDER
    sequence={};runs=[];cameras=[];history=[]
    origins=sorted({(k,p)for k,p,s,l in setfr if k in NAMES and p!='N'})
    old_runs=[('stage1',s)for s in ('a','b','c')]
    model=digest(G);alternate=digest(D/'work/labfull/graphics/src/apple/pilot231.metal')
    for k,p in origins+old_runs+[(i,'') for i in labs]:
        run=k+'-'+p if p else k
        a=M/run
        obs=read(a/'observed.csv');routes=read(a/'routes.csv')
        seq=tuple(nums(r,'serial rep uploads charged')for r in obs)
        assert len(seq)==len(routes)
        expected_order=[550] if k in ('x550a','x550b')else ORDER[:93] if k=='x550c'else [s for s in LOCK for i in range(4)] if run in ('i01','i02') else ORDER
        assert [r[0]for r in seq]==expected_order
        sid=sequence.setdefault(seq,len(sequence)+1);runs.append((sid,run,len(seq)))
        if k in NAMES:actual=read(a/'switch.csv');assert len(actual)==len(seq)
        commands=defaultdict(list)
        for r in read(a/'draws.csv'):commands[nums(r,'serial rep')].append(nums(r,'page first_index end_index index_bytes alternate'))
        for i,(o,r) in enumerate(zip(obs,routes)):
            s,t,up,chg=seq[i];v=views[s]
            assert (s,t)==nums(r,'serial rep')
            assert (o['sha'],o['origin'],o['library'],o['rt'],o['planar'],o['role'])==(model,'F','2','true','true','read')
            assert (r['mode'],r['shader'],r['active_draws'],r['switches'])==('F',model,'0','0')
            assert all(np.float32(o[c]).tobytes()==np.float32(v[c]).tobytes() for c in 't px py pz eye_x eye_y eye_z'.split())
            assert commands[s,t]==draws[s],(run,s,t)
            style='F'
            if k in NAMES:
                r=actual[i];z=setfr[k,p,s,'main'];style=p[0]
                assert (r['variant'],z['actual'],r['src'])==(style,style,model if style=='F'else alternate)
                assert (up,chg,len(draws[s]))==nums(z,'uploads charged draws')
                assert [r[c]for c in ('aux','resolve','mask')]==[str(style in code).lower()for code in ('CD','D','CD')]
            if s in LOCK:cameras.append((run,sid,s,t,style,len(draws[s]),up,chg))
    table('series.csv','series run length',runs)
    table('sequences.csv','series serial rep uploaded charged',[(sid,*r)for seq,sid in sequence.items()for r in seq])
    table('cameras.csv','run series serial rep actual draws uploads charged',cameras)
    print('views and commands',sum(t[-1]for t in runs),'stream lengths',list(map(len,sequence)),'pixels',len(pixels),flush=True)
def cpu(label,source,run,exe=True):
    guard();path=J/'data/build.json';digest(path)
    args=json.loads(path.read_text())
    args[args.index(str(J/'project.rs'))]=str(source.resolve())
    tmp=Q/'tmp'/('tool-'+run);tmp.mkdir(exist_ok=True)
    binary=tmp/label
    args[args.index('project')]=str(binary)
    args+=['--remap-path-prefix=/Volumes/SkyArcStorage=store','--remap-path-prefix='+str(Path.home())+'=home']
    assert not binary.exists()
    print('standalone',label,flush=True)
    subprocess.run(['nice','-n','15',*args],check=True)
    if exe:subprocess.run(['nice','-n','15',str(binary)],check=True)
def project():
    guard()
    run=Path.cwd().name
    for label in ('probe','other_cpu','ground_cpu','grove_cpu'):
        src=(T/'probe.rs') if label=='probe' else T/'proof'/f'{label}.rs'
        cpu(label,src,run)
    assert read('geo.csv')==read(Y/'fc1/geo.csv')
    views={int(r['serial']):r for r in read(D/'jobs/D2/r2/views.csv')}
    for r in read('view_check.csv'):
        s=int(r['serial']);a=views[s]
        assert a['vp_f32_hex']==r['vp_f32_hex']
        assert all(np.float32(a[k])==np.float32(r[k])for k in 'px py pz eye_x eye_y eye_z'.split())
    assert read('height_crc.csv')==read(T/'proof/height_crc.csv')
    stream=read('stream.csv')
    assert all(nums(r,'uploads charged')==nums(r,'prior_n prior_bytes')for r in stream)
    print('geometry and planner agree',len(stream),flush=True)
def run(name,labs):
    assert name.isalnum() and not name.startswith('tmp')
    dest=Q/name;dest.mkdir();os.chdir(dest)
    locked()
    centers,frames=audit_points()
    inputs(centers,frames,labs)
    project()
    store('replay.sha256')
if __name__=='__main__':run(sys.argv[1],sys.argv[2:])
