from pathlib import Path
p=Path('submission.rs')
s=p.read_text().replace('extern crate self as sky_world;\nmod kovik;','')
s=s.replace('    fn cancel_uploads','    fn uploaded(&self) -> (u32,u64) { (2,200) }\n    fn cancel_uploads')
s=s.replace('    photos: bool,','    photos: bool,\n    nora_stats: (u32,u64,bool),')
s=s.replace('fn row(valid: bool, mode: Mode)', 'fn row(valid: bool, mode: Mode, empty: bool)')
s=s.replace('if page == 1 {','if page == 1 && !empty {')
s=s.replace('''        batches: 1,
        selected: 1,
        rejected: if valid { 0 } else { u32::MAX },
        triangles: 0,''','''        batches: u32::from(!empty),
        selected: u64::from(!empty),
        rejected: if valid { u32::from(!empty && mode==Mode::Observe) } else { u32::MAX },
        triangles: u64::from(!empty && mode==Mode::Observe),''')
s=s.replace('''        scene.receipt219 = (!plan_failed).then(|| row(case != "badrow", Mode::Split));''','''        let mode = if std::env::var("ARM").unwrap()=="VO" { Mode::Observe } else { Mode::Split };
        let empty = trial.as_ref().is_some_and(|t| t.frames.len()<39);
        scene.receipt219 = (!plan_failed).then(|| row(case != "badrow", mode, empty));
        let mut traffic219 = None;
        if let Some(t) = trial.as_mut() {
            // ACCOUNT
        }''')
s=s.replace('''    let mut trial = Trial {''','''    if case=="zero" || case=="noop" {
        assert_eq!(finish(),case=="noop");
        assert!(!finish());
        return;
    }
    if case=="io" {
        v219::inject_io();
        return;
    }
    if case=="recheck" {
        let dir = std::path::PathBuf::from(std::env::var_os("CASE_DIR").unwrap());
        let result = verify_final219(&dir,"nora-stages","VO");
        assert_eq!(result.is_ok(),std::env::var("EXPECTED").unwrap()=="yes","{result:?}");
        return;
    }
    let mut trial = Trial {''')
s=s.replace('''    attempt(false, false, Some(&mut trial), "ok");
    attempt(true, false, None, "ok");''','''    trial.nora_stats=(5,501,true);
    attempt(false, false, Some(&mut trial), "ok");
    assert_eq!(trial.nora_stats,(5,501,true));
    assert!(trial.frames.is_empty());
    attempt(true, false, None, "ok");''')
s=s.replace('''        if i == 211 {
            attempt(false, false, Some(&mut trial), "ok");
        }''','''        if i == 211 || i == 690 {
            let before=(trial.nora_stats,trial.frames.len());
            attempt(false, false, Some(&mut trial), "ok");
            assert_eq!(before,(trial.nora_stats,trial.frames.len()));
        }''')
s=s.replace('''    assert_eq!(finish(), case == "ok");''','''    assert_eq!(finish(), case == "ok" || case == "zero-display");
    if case=="ok" || case=="zero-display" {
        let mode=if trial.diagnostic {"nora-stages"} else {"nora-photos"};
        verify_final219(&dir,mode,&std::env::var("ARM").unwrap()).unwrap();
    }''')
p.write_text(s)
p=Path('mirror/mirror_parent.rs')
s=p.read_text().replace('''        if e.serial == 0''','''        if e.serial == 0
            || !c04::valid_view(&c.rev, &c.origin)
            || !m.determinant().is_finite()
            || m.determinant().abs() < 1e-8''')
s=s.replace('if p.tight != Some(b) {','if !c04::valid_box(&b) || p.tight != Some(b) {')
s=s.replace('''        || current != page.upload''','''        || key == Key::WholeRuns
        || current != page.upload''').replace('''            submit: key != Key::WholeRuns || !proposal,''','''            submit: true,''')
s=s.replace('''// caller must use the original reflected_runs. Repeat pipeline transitions
// for *all* slots; only suppress the draw when submit is false.''','''// caller must use the original reflected_runs. R5 never omits a draw.
// Key::WholeRuns is kept only to reject outdated callers explicitly.''')
s=s.replace('''    WholeRuns,''','''    WholeRuns, // retired, rejected by visit''')
p.write_text(s)
p=Path('mirror/adversarial.rs')
s=p.read_text().replace('Key::WholeRuns,','Key::Observe,')
a=s.index('    let mut stale = tiles;')
s=s[:a]+'''    // R5 observer retains both dry and clipped original parents, including
    // a page-3 u16 start that is not aligned as an isolated Metal draw.
    let short=Upload{page:3,width:2,index_bytes:12,vertex_bytes:24*6,..u};
    let indices=[0,1,2,3,4,5];
    let small=Page::build(short,&vertices[..6],&indices,&tiles,&[true,true]).unwrap();
    let mut retained=Vec::new();
    visit(&small,short,&tiles,&[true,true],&v,epoch,Key::Observe,|d| retained.push(d)).unwrap();
    assert_eq!(retained.len(),1);
    assert!(retained[0].submit && !retained[0].proposal && retained[0].ix==(0..6));
    assert!(visit(&small,short,&tiles,&[true,true],&v,epoch,Key::WholeRuns,|_|panic!()).is_err());
    for invalid in [Upload{indices:3,..short},Upload{generation:101,..short}] {
        assert!(visit(&small,invalid,&tiles,&[true,true],&v,epoch,Key::Observe,|_|panic!()).is_err());
    }
    assert!(visit(&small,short,&tiles,&[true,true],&v,Epoch{water:2,..epoch},Key::Observe,|_|panic!()).is_err());
    let mut singular=context.rev;
    for j in 0..4 {singular[4*j]=singular[4*j+1];}
    assert!(View::new(Covered { rev:singular,..context }).is_none());
    assert!(v.proof(&p([1.,0.,0.,-1.,0.,0.])).is_none());
    assert!(v.proof(&p([0.,0.,0.,1.,f32::NAN,0.])).is_none());
    println!("page 3 retained, stale source/epoch and invalid matrix/box rejected, observation only");
'''+s[a:]
p.write_text(s)
