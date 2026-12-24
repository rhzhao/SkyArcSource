from pathlib import Path
p=Path("census.rs")
s=p.read_text().replace('struct Pose {','pub struct Pose {').replace('mod r1;','mod r1;\nmod v3_core;')
s=s.replace('    audit: va::Frame,','''    audit: va::Frame,
    split: va::Frame,
    v3: v3_core::Summary,''')
s=s.replace('        let mut audit = va::Frame::default();','''        let mut split=va::Frame::default();
        let mut v3=v3_core::Summary::default();
        v3.page(0,0,4,std::iter::empty()).unwrap();
        split.check(0,4,0,&[], |_|false, None);
        let mut audit = va::Frame::default();''')
s=s.replace('            audit,\n','            audit,split,v3,\n')
s=s.replace('        let c = table.submit(','''        let entries=m.scenery.iter().enumerate().filter(|(_,t)|picked(t))
            .map(|(i,t)|(i,t.far.clone(),t.reach.to_bits()));
        s.v3.page(page,page as u64,if short{2}else{4},entries).unwrap();
        let vs=table.submit(page,&m.scenery,va::Mode::Split,&s.view,picked,&mut s.split,
            |_|panic!("unexpected VS physical draw"));
        let c = table.submit(''')
s=s.replace('        s.new_runs += c.batches;', '''        assert_eq!((vs.batches,vs.selected,vs.rejected,vs.triangles),(c.batches,c.selected,0,0));
        s.new_runs += c.batches;''')
s=s.replace('    for (i, s) in samples.iter().enumerate() {\n        writeln!(','''    let mut cross=std::fs::File::create_new("cpu_v3_summary.csv").unwrap();
    writeln!(cross,"serial,pages,parents,draws,uploads,parent_hash,a_hash").unwrap();
    for (i, s) in samples.iter().enumerate() {
        assert!(s.audit.finish(va::Mode::Observe,s.new_runs,s.edge_runs,s.new_tris,s.edge_tris));
        let a=&s.v3;
        assert_eq!((a.pages,a.parents,a.draws),(23,s.parents as usize,s.original as usize));
        writeln!(cross,"{},{},{},{},{:016x},{:016x},{:016x}",i+1,a.pages,a.parents,a.draws,a.uploads,a.parent_hash,a.a_hash).unwrap();
        writeln!(''')
s=s.replace('''            let (n2, f2, k2) = h.derivative(p, true);
            writeln!(''','''            let (n2, f2, k2) = h.derivative(p, true);
            // Hold the incoming direction fixed to isolate the normal contribution.
            let incoming=h.interpolate(p,true).0.normalize();
            let reflected=|n:Vec3| incoming-2.*incoming.dot(n)*n;
            let delta=(reflected(n1)-reflected(n2)).length();
            writeln!(''')
s=s.replace('"{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}",','"{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}",')
s=s.replace('u8::from(!(54..=60).contains(&h.mat))','u8::from(!(54..=60).contains(&h.mat)),delta')
s=s.replace('rint1,rint2,uses_dnormal"', 'rint1,rint2,uses_dnormal,dray"')
p.write_text(s)
p=Path('forensic.py')
s=p.read_text().replace("    files=patch.plan(B)","""    files=patch.plan(B)
    v3=(HERE.parent/'V3/v3_core.rs').read_bytes()
    print('V3 CPU audit source SHA',hashlib.sha256(v3).hexdigest(),flush=True)
    (work/'v3_core.rs').write_bytes(v3)""")
s=s.replace("    with subprocess.Popen([work/'census'],cwd=work,stdin=subprocess.PIPE) as p:", """    sample_dir=work/'Documents/SkyTrials/CPU-Only'
    sample_dir.mkdir(parents=True)
    # Standalone CPU fixture with an isolated fake HOME under V1/tmp.
    with subprocess.Popen([work/'census','--duo','nora-stages','--run','CPU-Only'],cwd=work,
            env=dict(os.environ,HOME=str(work)),stdin=subprocess.PIPE) as p:""")
s=s.replace("    assert len(trace)==690", """    logged=csvrows(work/'Documents/SkyTrials/CPU-Only/v1.frames.csv')
    cross=csvrows(work/'cpu_v3_summary.csv')
    assert len(trace)==len(logged)==len(cross)==690
    for a,b,t in zip(logged,cross,trace):
        assert all(a[key]==val for key,val in b.items())
        assert a['a_hash']==a['merged_hash'] and a['valid']=='1'
        assert a['batches']==t['logical'] and a['tris']==t['tris']
        assert a['candidate_tris']==t['edge_tris'] and a['candidates']==t['edge_runs']
    assert [int(t['serial']) for t in trace if t['logical']=='0']==list(range(652,691))
    print('CPU V1 vs V3 690/690 summaries match including 39 legitimate empty selections. Base survey intentionally stubbed.')""")
s=s.replace("'fp_2','k1','k2'", "'fp_2','k1','k2','dray'")
p.write_text(s)
