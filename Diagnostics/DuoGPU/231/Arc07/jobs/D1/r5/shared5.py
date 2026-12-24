"""Independent offline evidence reader for watch2 and frozen Arc07. No application runs."""
import os,sys,hashlib,json,csv,struct,zlib,io,subprocess,itertools,re
from pathlib import Path
from collections import defaultdict,Counter
A=Path(__file__).resolve().parent
Q=A.parent/'r4'
sys.path.insert(0,str(Q))
import replay4 as r4, layers4 as geo, attest as bytes4, surfaces4 as surfaces
from inputs import K
from replay4 import J,T,D,M,Y,R,S,B,G,H,W,u,np,g,b,nums,xy,read,digest,store,table
from terrain import src,exact,piece
F=Q/'verified'
Z=Y/'inputs01'
WATCH=D/'tools/watch2'
SN=(211,296,314,317,318,322,325,333,490,523,524,530,534,545,550,558,565,575,610)
PILOT=(322,558,610)
LOCK='925866cf4d0b69d267e65b5ddc30cc0a4b1cb0d97e98ac9430b005eb6b52f359'
PREV='4261874b57de401d689a6bfb53ba3b5f6a46df4e24d7f3c34d813f186c03b535'
SHADER='416d9094273ccb24aaeee73feb69a2784395daf49591ce83b0a522adc4239cd7'
def guard():
    assert __debug__ and sys.dont_write_bytecode
    assert A==Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r5') and Path.cwd().parent==A
    assert Path(os.environ['TMPDIR']).resolve()==A/'tmp'
def freeze(manifest,root,h):
    assert digest(manifest)==h
    for line in manifest.read_text().splitlines():
        sha,fn=line.split('  ',1)
        path=root/fn
        assert path.resolve()==path and digest(path)==sha,fn
def watch():
    guard();freeze(M/'watch2-lock.sha256',D,LOCK)
    path=WATCH/'witness.metal'
    assert digest(path)==SHADER
    code=path.read_text()
    assert code.count('w231.key=(w_base.x << 19u) | (w_base.y+w_prim) | (mat<<24u);')==2
    assert code.count('w231.key |= 0x80000000u;')==1 and 'mat=(stamp>=0.0f && stamp<127.0f)?uint(stamp):127u;'in code
    assert 'let base=[page as u32,ix.start/3];'in (D/'work/labw2/graphics/src/apple/scene.rs').read_text()
def prior():
    guard();freeze(Q/'handoff.sha256',Q,PREV)
    for p in [F/'audit.sha256',F/'surfaces.sha256',F/'attest.sha256']:
        for line in p.read_text().splitlines():
            h,fn=line.split('  ',1)
            if fn.startswith('228/'):assert digest(R/fn)==h,fn
    assert digest(T/'handoff.sha256')=='0bfb31c16fffcc843b612ed7f03edc837ca7f862fa1f0be7882759053c8ca935'
    b.verify()
def cpu(label,source):
    guard()
    args=json.loads(src(J/'data/build.json'))
    tmp=A/'tmp'/Path.cwd().name
    tmp.mkdir(exist_ok=True)
    binary=tmp/label
    if isinstance(source,str):
        p=tmp/(label+'.rs')
        with p.open('x')as h:h.write(source)
    else:p=source;digest(p)
    args[args.index(str(J/'project.rs'))]=str(p.resolve())
    args[args.index('project')]=str(binary)
    args+=['--remap-path-prefix=/Volumes/SkyArcStorage=store','--remap-path-prefix='+str(Path.home())+'=home']
    assert not binary.exists()
    print('single-source CPU',label,flush=True)
    subprocess.run(['nice','-n','15',*args],check=True)
    subprocess.run(['nice','-n','15',str(binary)],check=True)
def data(run,s,t,tag):
    return M/run/'data'/f'{s}-{t:04d}-{tag}.bin'
def image(run,s,t,tag):
    return M/run/(''if tag=='post'else tag)/f'{s}-{t:04d}.bgra'
def keyed(name,fields):
    rows=read(name);d={nums(r,fields):r for r in rows}
    assert len(d)==len(rows),name
    return d
def lookup(name):return keyed(name,'serial x y')
def project_metadata():
    expected=read(D/'jobs/D3/r2/expected_f.csv')
    rows=[r for r in expected if int(r['serial'])in SN]
    table('expected_f.csv',' '.join(rows[0]),[r.values()for r in rows])
    series={};sequences=[];labels=[]
    for run in ('i03','i04','obs01-F','obs02-W','obs03-C'):
        rr=read(M/run/'observed.csv')
        seq=tuple(nums(r,'serial rep uploads charged')for r in rr)
        assert [s for s,t,z,x in seq]==(list(PILOT) if run.startswith('obs')else r4.ORDER)
        if seq not in series:
            i=series.setdefault(seq,len(series)+1)
            sequences.extend((i,*r)for r in seq)
        labels.append((run,series[seq]))
    assert len(series)==2
    table('sequences.csv','series serial rep uploaded charged',sequences)
    table('sequence_keys.csv','run series',labels)
def positions():
    src0=read(Z/'points.csv')
    rows=[r for r in src0 if r['kind']=='stored-full' and r['tag']=='main']
    assert len(rows)==11 and all((r['left'],r['right'])==('i03_0','i04_0')for r in rows)
    cohort=lookup(F/'all_points.csv')
    assert Counter(r['family']for r in cohort.values())=={'same':7,'alt':15,'repeat':7,'prior':4}
    runs=defaultdict(list);out=[]
    for r in rows:runs[int(r['serial'])].append(r)
    fields={(r['run'],int(r['serial'])):r for r in read(Z/'fields.csv')if r['tag']=='main'and r['run']in('i03','i04')}
    for s,events in runs.items():
        pair=[]
        for run in ('i03','i04'):
            p=image(run,s,0,'main');assert digest(p)==fields[run,s]['sha256']
            pair.append(np.fromfile(p,'u1').reshape(H,W,4))
        sub=pair[1].astype('i2')-pair[0]
        yy,xx=np.nonzero(np.any(sub,axis=2));assert len(events)==len(xx)
        for y,x,r in zip(yy,xx,events):
            q=xy(r);assert q==(s,x,y)and q not in cohort
            assert nums(r,'dR dG dB dA')==tuple(sub[y,x,[2,1,0,3]])
            assert all(pair[k][y,x].tobytes().hex()==r['b'+str(k)]for k in(0,1))
            out.append((*q,*nums(r,'dR dG dB dA'),r['b0'],r['b1']))
            cohort[q]={'family':'stored'}
    table('new11.csv','serial x y dR dG dB dA i03_bgra i04_bgra',out)
    table('points.csv','serial x y family',[(*k,v['family'])for k,v in sorted(cohort.items())])
    pix=set(map(xy,read(F/'pixels.csv')))
    for s,x,y in cohort:
        pix.update((s,i,j)for i in range(max(0,x-12),min(W,x+13))for j in range(max(0,y-12),min(H,y+13)))
    for s in SN:
        pix.update((s,i,j)for i in range(764,773)for j in range(536,545))
        pix.update((s,x,y)for x in (0,W-1) for y in (0,H-1))
    assert {x[0]for x in pix}==set(SN)
    table('pixels.csv','serial x y',sorted(pix))
    print('retained 33 + new 11, sparse positions',len(pix),flush=True)
def facade_source():
    pr=src(T/'probe.rs').replace('include!("scan.rs");','include!("'+str(T/'scan.rs')+'");')
    insertion='''
                    let mut labels=Vec::with_capacity(m.indices.len()/3);
                    assert!(m.indices.len()%3==0 && m.indices.len()/3<=(1<<19));
                    for tri in m.indices.chunks_exact(3) {
                        let id=enc[tri[0]as usize].normal_material[3];
                        assert!((0..127).contains(&id));
                        assert!(tri.iter().all(|&i|enc[i as usize].normal_material[3]==id));
                        labels.push(id as u8);
                    }
                    let dst=File::create_new(format!("tags-{pg}.z")).unwrap();
                    let mut z=flate2::write::ZlibEncoder::new(BufWriter::new(dst),flate2::Compression::fast());
                    z.write_all(&labels).unwrap();z.finish().unwrap().flush().unwrap();
'''
    return exact(pr,'                    let n31 =',insertion+'                    let n31 =')
def raw_fine():
    ids=set();capture={};versions=[]
    for s in SN:
        for run in ('i03','i04'):
            f=data(run,s,0,'fine');t=data(run,s,0,'tiles')
            digest(f);digest(t)
            order=json.loads(f.read_bytes())
            records=dict(row.split('=',1)for row in t.read_text().splitlines())
            ids.update(order)
            for i in order:assert capture.setdefault(str(i),records[str(i)])==records[str(i)]
    table('tile_ids.csv','tile',[(i,)for i in sorted(ids)])
    for p in (Q/'attest.rs',Q/'surfaces4.rs',M/'i04/fixed.txt'):digest(p)
    for line in (M/'i04/fixed.txt').read_text().splitlines():
        if '='in line:
            k,v=line.split('=',1)
            if k.startswith('page')or k in ('land','jet0','outfit'):capture[k]=v
    cpu('terrain_bytes',bytes4.generate())
    assert read('geo.csv')==read(F/'geo.csv')
    src1=surfaces.source()
    src1=exact(src1,str(M/'i02/data'),str(M/'i04/data'))
    src1=exact(src1,'include!("'+str(Q/'surfaces4.rs')+'");',src(Q/'surfaces4.rs').replace('-0003-traffic.bin','-0000-traffic.bin'))
    for s in SN:digest(data('i04',s,0,'traffic'))
    cpu('other_bytes',src1)
    for r in read('byte_check.csv'):
        v=capture[r['label']].split(':')
        assert list(r.values())[1:]==v[:8],r['label']
    for r in read('more_bytes.csv'):
        v=capture[r['label']].split(':');assert list(r.values())[1:]==v[:5]+[v[7]],r['label']
    assert len(capture)==len(ids)+26
    print('reconstructed byte checks',len(capture),'distinct drawn fine',len(ids),flush=True)
def registration():
    views=keyed('view_check.csv','serial');body=keyed('camera_body.csv','serial')
    planned=defaultdict(list);known=defaultdict(list)
    for r in read('tiles.csv'):
        k=nums(r,'series serial rep')
        known[k].append(int(r['tile']))
        if r['visible']==r['in_detail']=='1':planned[k].append(int(r['tile']))
    stream=read('stream.csv');assert all(nums(r,'uploads charged')==nums(r,'prior_n prior_bytes')for r in stream)
    rows=[];fixed=defaultdict(set);controls=[]
    for run in ('i03','i04'):
        for s in SN:
            f=data(run,s,0,'fine');view=data(run,s,0,'globals');digest(view)
            v=np.fromfile(view,'<f4').reshape(48,4)
            assert v[:4].astype('>f4').tobytes().hex()==views[s,]['vp_f32_hex']
            assert v[8:12].astype('>f4').tobytes().hex()==body[s,]['body_hex']
            z=json.loads(f.read_bytes())
            assert planned[1,s,0]==z
            fixed[s].add(tuple(z))
            controls.append((run,s,len(z),digest(f),digest(view),digest(data(run,s,0,'traffic'))))
    records={r['label']:r for r in read('byte_check.csv')}
    for s,sets in sorted(fixed.items()):
        assert len(sets)==1
        for j,uid in enumerate(next(iter(sets))):
            r=records[str(uid)]
            rows.append((s,j,uid,r['cut'],r['vsha'],r['isha']))
    table('active.csv','serial order0 tile cut vsha isha',rows)
    table('old_inputs.csv','run serial fine fine_sha globals_sha traffic_sha',controls)
    print('i03/i04 pose, VP, body and fine IDs',len(controls),flush=True)
def generate(path):
    assert path.isalnum()
    dest=A/path;dest.mkdir();os.chdir(dest)
    guard();watch();prior();positions();project_metadata()
    cpu('facade',facade_source())
    for tool in ('ground_cpu','other_cpu','grove_cpu'):
        cpu(tool,T/'proof'/f'{tool}.rs')
    raw_fine();registration()
    store('cpu.sha256')
if __name__=='__main__':generate(sys.argv[1])
