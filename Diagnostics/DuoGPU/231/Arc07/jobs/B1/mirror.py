"""Reconstruct dry / clipped mirror intervals. No device draws or Metal invocation."""
from evidence import *
from control import D1, APP, RUST, writecsv
START='''
fn main() {
  use std::io::Write;
  let mut ranges=std::io::BufWriter::new(std::fs::File::create("mirror.csv").unwrap());
  writeln!(ranges,"serial,page,lo,hi,width,offset_bytes,dry").unwrap();
  let mut flags=std::io::BufWriter::new(std::fs::File::create("flags.csv").unwrap());
  writeln!(flags,"page,tile,first_index,end_index,cx,cy,cz,radius,reach,dry").unwrap();
  let mut pages:Vec<(Vec<Tile>,Box<[bool]>,usize)>=Vec::new();
  for name in PACKS {
      let bytes=std::fs::read(name).unwrap();
      append_city(&mut Mesh::default(),true,&bytes,Some(&mut |m| {
          assert!(FacadeVertex::supports(&m));
          let f=MirrorFlags::new(&m,true);
          assert!(f.tiles.is_empty() && m.scenery.len()==f.scenery.len());
          for (j,t) in m.scenery.iter().enumerate(){
              writeln!(flags,"{},{},{},{},{},{},{},{},{},{}",pages.len()+1,j,t.far.start,t.far.end,t.center.x,t.center.y,t.center.z,t.radius,t.reach,f.scenery[j] as u8).unwrap();
          }
          let width=if m.vertices.len()<=65536 {2}else{4};
          pages.push((m.scenery,f.scenery,width));
      }));
  }
  assert_eq!(pages.len(),22);
  for j in 0..690 {
    let t=frame_time(j);
    let ticks=((t+LEAD)*120.).round() as u32;
    let s=at(ticks as f32/120.-LEAD);
    let (eye,vp)=camera(s,2853./2007.);
    let absolute=s.p+eye;
    let cutoff=f32::INFINITY;
    let y=s.p.y;
'''
END='''
    let sides=planes(vp*reflect);
    for (p,(tiles,flags,width)) in pages.iter().enumerate(){
       mirror_runs(tiles,flags,|t|visible(&sides,t)&&range(t,0.18),|dry,ix|{
           writeln!(ranges,"{},{},{},{},{},{},{}",j+1,p+1,ix.start,ix.end,width,ix.start as usize*width,dry as u8).unwrap();
       });
    }
  }
}
'''
def extract(text,a,b):
    i=text.index(a)
    return text[i:text.index(b,i)]
def setup(out,control,results):
    digest(D1/'handoff.sha256','2b0cb47fbfb3fdd54562c54d6e4da1d27712ff1e269617645e0ca06c4842eef5')
    host=manifest(D1/'handoff.sha256')
    for f in ['frozen.sha256','frozen.rs','poses.csv','tiles.csv','pages.csv']:
        digest(D1/f,host[f])
    ctl=js(control/'checks.json')
    digest(control/'views.csv',ctl['outputs']['views.csv'])
    src=js(results/'checks.json')
    digest(ROOT/'evidence.py',src['source'])
    digest(results/'runs.csv',src['hashes']['runs.csv'])
    digest(results/'archive.sha256',src['hashes']['archive.sha256'])
    sealed=manifest(results/'archive.sha256')
    manifests=[P221/'work/mix-dev221c/src.sha256',P225/'packages/b225/source.sha256']
    for f in manifests:digest(f,sealed[str(f)])
    a,b=[manifest(f) for f in manifests]
    inputs=manifest(D1/'frozen.sha256')
    for f,h in inputs.items():digest(f,h)
    for file in inputs:
        if '/work/solar225/graphics/' not in file:continue
        rel=str(Path(file).relative_to(P225SRC))
        if rel.endswith(('/scene.rs','/trial.rs','/mod.rs','/session.rs')):continue
        need(a[rel]==b[rel]==inputs[file],('geometry',rel))
        digest(P221SRC/rel,a[rel])
    scene=read(APP/'scene.rs')
    other=read(P221SRC/'graphics/src/apple/scene.rs')
    key='        let visible = |sides:'
    need(other[other.index(key):]==scene[scene.index(key):] and extract(other,'fn planes(vp:','fn triangle(')==extract(scene,'fn planes(vp:','fn triangle('),'pass code changed')
    globalsrc=read(APP/'frame.rs')
    frozen=read(D1/'frozen.rs')
    survey=read(APP.parent/'world/survey.rs')
    code=frozen[:frozen.index('mod reference {')]+extract(survey,'fn static_dry(','#[cfg(test)]')+START+extract(globalsrc,'        let reflect =\n','        let vp = Mat4::from_cols_array(&self.vp) * reflect;')+extract(scene,key,'        let proxy = if quad')+END
    (out/'mirror.rs').write_text(code)
    cmd=[str(RUST),'--edition=2021','-O','-Adead_code','-Aunused_variables','mirror.rs','-o','mirror']
    for f in inputs:
        if f.endswith('.rlib'):
            name=Path(f).name[3:].split('-')[0]
            cmd+=['--extern',name+'='+f]
    bld=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust/target/release/build')
    for name in ('bytemuck_derive','miniz_oxide','adler2','simd-adler32','crc32fast','cfg-if'):
        for d in sorted((bld/name).glob('*/out')):cmd+=['-L','dependency='+str(d)]
    subprocess.run(cmd,cwd=out,check=True)
    subprocess.run([str(out/'mirror')],cwd=out,check=True)
    return cmd
def ranges(out,control):
    tiles=rows(D1/'tiles.csv')
    proof=rows(out/'flags.csv')
    need(len(tiles)==len(proof)==455,'tile count')
    for a,b in zip(tiles,proof):
        need(all(b[k]==a[k] for k in a),('tile mismatch',a,b))
    width={int(r['page']):int(r['width']) for r in rows(D1/'pages.csv')}
    data=defaultdict(list)
    for r in rows(out/'mirror.csv'):
        s,p,lo,hi,w,offset,dry=map(int,r.values())
        need(1<=s<=690 and w==width[p] and offset==w*lo and 0<=lo<hi and lo%3==hi%3==0,'range')
        data[s].append([p,lo,hi,dry])
    base={(int(r['serial']),r['view']):r for r in rows(control/'views.csv')}
    work=[]
    for s in range(1,691):
        complete=base[s,'mirror']
        coalesced=[]
        c=Counter()
        for p,lo,hi,dry in data[s]:
            if coalesced and coalesced[-1][0]==p and coalesced[-1][2]==lo:coalesced[-1][2]=hi
            else:coalesced.append([p,lo,hi])
            k='dry' if dry else 'clipped'
            c[k+'_tri']+=(hi-lo)//3
            c[k+'_draws']+=1
        need('|'.join(':'.join(map(str,r)) for r in coalesced)==complete['contiguous_intervals'],'mirror extent')
        need(int(complete['triangles'])==c['dry_tri']+c['clipped_tri'],'mirror total')
        main=base[s,'main']
        work.append(dict(serial=s,t=(s-61)/30,main_tri=int(main['triangles']),main_draws=len([v for v in main['contiguous_intervals'].split('|') if v]),
                       dry_tri=c['dry_tri'],clipped_tri=c['clipped_tri'],dry_draws=c['dry_draws'],clipped_draws=c['clipped_draws']))
    writecsv(out/'poses.csv',work)
    bins=[]
    for window,(a,b) in WINS.items():
        for mode in ('stages','fixed'):
            subset=[r for r in work if a/100<=r['t']<b/100 and (mode=='stages' or r['serial'] not in (211,325,490,565,610))]
            bins.append(dict(window=window,mode=mode,count=len(subset),
                 **{k:sum(r[k] for r in subset) for k in list(work[0])[2:]},
                 zero_main=sum(r['main_tri']==0 for r in subset),zero_dry=sum(r['dry_tri']==0 for r in subset)))
    writecsv(out/'windows.csv',bins)
    print(work[324],bins[:2],flush=True)
    return work
def linked(out,work,results):
    state=js(results/'checks.json')['hashes']
    for f in ('sources.csv','stage_windows.csv','runs.csv'):digest(results/f,state[f])
    source={(u['arm'],u['library']):u['sha256'] for u in rows(results/'sources.csv') if u['build']=='221'}
    physical=rows(results/'runs.csv')
    stages=[u for u in physical if u['mode']=='nora-stages']
    poses=[l.split(',') for l in read(D1/'poses.csv').splitlines()]
    covered=0
    for u in stages:
        src=Path(u['path'])
        for f in ('flight','nora','stages'):digest(src/'data'/(f+'.csv'),u[f+'_sha'])
        data=load_run(src,221,'nora-stages',u['arm'],int(u['period']),source)
        need(len(data)==len(poses)==690,'poses')
        for q,p in zip(data,poses):
            ref=q['pose']
            need([str(q['serial']),ref[2],*ref[3:6],*ref[19:22]]==[p[0],p[1],*p[3:]],('frame match',q['serial'],ref,p))
            covered+=1
        u['records']=data
    need(covered==27600,'missing stage poses')
    zero_id={r['serial'] for r in work if r['main_tri']==r['dry_tri']==r['clipped_tri']==0}
    no_dry={r['serial'] for r in work if r['dry_tri']==0 and r['main_tri']>0 and r['serial']>60}
    old_id={r['serial'] for r in work if 7.37<=r['t']<9.60}
    need(zero_id==set(range(652,691)) and len(no_dry)==25 and len(old_id)==66,'window')
    stage_out=[]
    overlap=[]
    for group,(a,b) in CONTRAST.items():
        for period in (0,1):
            four=sorted([r for r in stages if r['group']==group and r['period']==str(period)],key=lambda r:r['folder'])
            order='ABBA' if bool(period)^(group=='fStageMirror') else 'BAAB'
            need(len(four)==4 and [r['arm'] for r in four]==[a if x=='A' else b for x in order],'bad ordering')
            match([r['records'] for r in four])
            for s in sorted(old_id):
                for u in four:
                    sample=u['records'][s-1]
                    cross=sample['main_v_mirror_f_overlap']
                    span=sample['mirror_f']
                    overlap.append(dict(run=u['run'],serial=s,arm=sample['arm'],period=period,
                        main_v_ms=ms(sample['main_v']),mirror_f_ms=ms(span),overlap_ms=ms(cross),
                        mirror_f_outside_main_v_ms=ms(span-cross),ratio=cross/span))
            for window,ids in [('zero',zero_id),('main_present_dry_zero',no_dry)]:
                batch=[[u['records'][s-1] for u in four] for s in sorted(ids)]
                for stratum,ss in [('all',batch),('quiet',[x for x in batch if all(zero(r) for r in x)])]:
                    for k in ('gpu','main_f','mirror_f'):
                        sample=metrics_valid(ss,k)
                        if not sample:continue
                        vals=[[v[k] for v in x] for x in sample]
                        diffs=[signed(x,order) for x in vals]
                        p1,p2=zip(*[paired(x,order) for x in vals])
                        stage_out.append(dict(group=group,period=period,contrast=a+'-'+b,order=order,window=window,stratum=stratum,metric=k,
                            n=len(vals),positive=sum(y>0 for y in diffs),negative=sum(y<0 for y in diffs),delta_pose_median_ms=ms(MED(diffs)),
                            pair1_ms=ms(MED(p1)),pair2_ms=ms(MED(p2))))
    writecsv(out/'stage_control.csv',stage_out)
    writecsv(out/'overlap.csv',overlap)
    need(len(overlap)==2640 and all(0<r['ratio']<=1 for r in overlap),'old overlap')
    return dict(pose_matches_221=covered,pose_matches_225=4140,overlap_n=len(overlap),
       ratio_min=min(r['ratio'] for r in overlap),ratio_med=MED([r['ratio'] for r in overlap]),
       ratio_max=max(r['ratio'] for r in overlap),
       mirror_outside_main_v_max_ms=max(r['mirror_f_outside_main_v_ms'] for r in overlap),
       zero_ids=sorted(zero_id),main_present_no_dry_ids=sorted(no_dry))
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('out',nargs='?',default='mirror_checked')
    ap.add_argument('--control',default='control')
    ap.add_argument('--results',default='result')
    args=ap.parse_args()
    out,ctl,res=[(ROOT/x).resolve() for x in (args.out,args.control,args.results)]
    need(all(q.parent==ROOT for q in (out,ctl,res)) and not out.exists(),'new job-local results')
    out.mkdir()
    os.environ.update(TMPDIR=str(ROOT/'tmp'),CLANG_MODULE_CACHE_PATH=str(ROOT/'tmp/clang'))
    cmd=setup(out,ctl,res)
    work=ranges(out,ctl)
    report=linked(out,work,res)
    print(report)
    (out/'checks.json').write_text(json.dumps(dict(summary=report,cmd=cmd,source=sha(Path(__file__).read_bytes()),
      hashes={str(k):v for k,v in SHA.items()},outputs={f.name:digest(f) for f in sorted(out.iterdir()) if f.suffix in ('.rs','.csv')}),indent=2)+'\n')
