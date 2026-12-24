import runpy,hashlib,os,json
from pathlib import Path
P=Path(__file__).resolve().parent
O=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406')
B=O/'work/f230'
W=P/'work/f231'
def h(s):return hashlib.sha256(s.encode()).hexdigest()
def rep(s,a,b):
    assert s.count(a)==1,(a[:110],s.count(a))
    return s.replace(a,b)
def patch(f,fn):
    text=(B/f).read_text()
    out=fn(text)
    assert text!=out
    (W/f).write_text(out)
for file in ['graphics/Cargo.toml','Cargo.lock']:
    patch(file,lambda t:rep(t,'version = "0.10.37"','version = "0.10.38"'))
patch('platform/Apple/build-native.sh',lambda t:rep(t,'CFBundleVersion="230"','CFBundleVersion="231"'))
R=Path('graphics/src/apple')
patch(R/'host.rs',lambda t:rep(t,'SkyArc 230','SkyArc 231'))
diag=W/R/'diag231';diag.mkdir(exist_ok=True)
fk=(B/R/'bench219/F/daylight.metal').read_text()
defs=[];sha={}
for owner,arm,num in [('B2','FK',2),('B2','FTW',4),('A2','FRQ',5)]:
    t=runpy.run_path(str(P/'jobs'/owner/'ablate.py'))['transform'](fk,'daylight',arm)
    (diag/(arm+'.metal')).write_text(t)
    sha[arm]=h(t)
    defs.append(f'                {"2|7" if num==2 else num} => Some((include_str!("diag231/{arm}.metal"), "{sha[arm]}")),')
print(sha)
def lab(t):
    extra="""
static ABLATE231: OnceLock<u8> = OnceLock::new();
// No preference, map, menu or photo entry. Invalid or unknown combinations are inactive.
static LINK231: OnceLock<(&'static str,String)> = OnceLock::new();
pub(super) fn pin231(h:&'static str,msg:String) {
    let old=LINK231.get_or_init(||(h,msg.clone()));
    if old.0!=h || old.1!=msg {eprintln!("Duo231 declined=conflicting links");}
}
pub(super) fn receipt231() -> serde_json::Value {
    let n=ablate231();
    let (sha256,error)=LINK231.get().cloned().unwrap_or_default();
    serde_json::json!({"selected":n, "sha256":sha256, "error":error})
}
pub(super) fn select231(args: &[String], valid: bool) -> u8 {
    if !valid { return 0; }
    let raw: Vec<_> = args.iter().filter(|s|s.starts_with("--")).collect();
    if raw.len()!=6 {return 0;}
    let value=|key:&str| args.windows(2).find(|p|p[0]==key).map(|p|p[1].as_str());
    if value("--duo")!=Some("nora") || value("--only-period")!=Some("0")
        || value("--quality")!=Some("1") || value("--experiment219")!=Some("F")
        || !value("--run").is_some_and(|r|r.starts_with("ArcF231-")) { return 0; }
    match value("--ablate") {
        Some("f")=>1,Some("facade-color")=>2,Some("half-blocks")=>3,
        Some("wall-constant")=>4,Some("facade-no-rt")=>5,Some("no-planar")=>6,Some("color-half")=>7,
        _=>0,
    }
}
pub(super) fn ablate231() -> u8 { ABLATE231.get().copied().unwrap_or(0) }
"""
    t=rep(t,'static ACTIVE:',extra+'static ACTIVE:')
    t=rep(t,'    diag_init(args);','''    let a231=*ABLATE231.get_or_init(||select231(args, trial && arm==Arm::F && table::STATE=="on"));
    if a231!=0 { eprintln!("Duo231 selected={a231}"); }
    diag_init(args);''')
    t=rep(t,'    pub hidden_sea: bool,','''    pub hidden_sea: bool,
    pub used231: u8,
    pub skip231: bool,
    pub city231: [[u64;6];2],''')
    return rep(t,'    fn normal_launch_cannot_override() {','''    fn nora_231_only() {
        let s="--run ArcF231-F-test --duo nora --only-period 0 --quality 1 --experiment219 F --ablate ";
        let pick=|a:&str, ok|select231(&a.split_whitespace().map(str::to_string).collect::<Vec<_>>(),ok);
        for (i,key) in ["f","facade-color","half-blocks","wall-constant","facade-no-rt","no-planar","color-half"].iter().enumerate() {
            let ok=format!("{s}{key}");
            assert_eq!(pick(&ok,true), (i+1) as u8);
            assert_eq!(pick(&ok,false),0);
            for tail in [" --ablate f"," --map"," --arc49"," --rt-off"," --meter"," --diag219 use"," --preview"," --motion219 1-30"] {
                assert_eq!(pick(&(ok.clone()+tail),true),0);
            }
            for (a,b) in [("nora","nora-photos"),("period 0","period 1"),("quality 1","quality 2"),("219 F","219 A"),("ArcF231-", "old")] {
                assert_eq!(pick(&ok.replace(a,b),true),0);
            }
        }
        assert_eq!(pick(s,true),0);
        assert_eq!(pick(&(s.to_string()+"unknown"),true),0);
    }
    #[test]
    fn normal_launch_cannot_override() {''')
patch(R/'lab218.rs',lab)
def pipeline(t):
    t=rep(t,'    pub facade: Pipe,','    pub facade: Pipe,\n    pub diag231: Option<Pipe>,')
    return rep(t,'            facade: pipe("facade_vs", "facade_fs")?,','''            facade: pipe("facade_vs", "facade_fs")?,
            diag231: {
                let n=super::lab218::ablate231();
                let code=match n {
'''+ '\n'.join(defs) + '''
                    _=>None
                };
                code.filter(|_|rt && src==include_str!("bench219/F/daylight.metal")).and_then(|(code,sha)| {
                    match d.new_library_with_source(code,&opt).and_then(|s|make(d,&s,"facade_vs","facade_fs",false)) {
                        Ok(p) => {super::lab218::pin231(sha,String::new()); eprintln!("Duo231 linked={n} sha256={sha}"); Some(p)},
                        Err(err) => {super::lab218::pin231(sha,err.clone()); eprintln!("Duo231 declined={err}"); None}
                    }
                })
            },''')
patch(R/'pipeline.rs',pipeline)
def scene(t):
    t=rep(t,'        if self.planar_encoded {','''        let ablate231=super::lab218::ablate231();
        let act231=if ablate231!=0 && measured && !map && !v.map && !v.preview && !quad && !arc49
            && v.period==0 && time==TimeOfDay::Day && v.quality==1 && hardware.is_some() && u.origin[3]==0.
            && self.experiment218.library==2 && super::lab218::actual_for(2)=="F" && !self.v3_active
            && (!matches!(ablate231,2|4|5|7) || pipes.diag231.is_some()) {
            ablate231
        } else {0};
        // Overwrite the exact same mirror surface even on an otherwise skipped frame.
        if act231==6 {
            self.experiment218.skip231=self.planar_encoded;
            self.planar_encoded=false;
            pass("Planar placeholder",Some(&t.mirror),None).end_encoding();
        }
        if self.planar_encoded {''')
    a='''            for m in &self.city {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
            }'''
    z=(P/'jobs/D3/half.rs.txt').read_text()
    assert h(z)=='ff4b0746aea53a604f17b70ce6557de61ea4e12b21f13d89affdf1f976f3f7ea'
    z=rep(z,'if m.facade { &pipes.facade } else { town }','if m.facade { main231 } else { town }')
    return rep(t,a+"""
        }
        if v3_tap""",'''            if act231!=0 && mode219.is_none() {
            let main231=if matches!(act231,2|4|5|7) {pipes.diag231.as_ref().unwrap_or(&pipes.facade)} else {&pipes.facade};
            let half231=matches!(act231,3|7);
'''+z+'''
            self.experiment218.used231=if applied231==half231 {act231} else {0};
            self.experiment218.city231=city231;
            } else {
'''+a+'''
            }
        }
        if v3_tap''')
patch(R/'scene.rs',scene)
def trial(t):
    t=rep(t,'        let mode = arg("--duo")?;', '''        if args.iter().any(|x|x=="--ablate" || x.starts_with("--ablate="))
            && super::lab218::select231(args,true)==0 {
            eprintln!("Duo save error invalid --ablate"); return None;
        }
        let mode = arg("--duo")?;''')
    t=rep(t,'        meta["interrupted"] = interrupted.into();','''        if super::lab218::ablate231()!=0 {meta["diag231"]=super::lab218::receipt231();}
        meta["interrupted"] = interrupted.into();''')
    pre,tail=t.split('        let mut ext = io::BufWriter::new(fs::File::create(self.path.join("route218.csv"))?);')
    tail=rep(tail,'resources,library_origin")?;', 'resources,library_origin,used231,skipped231,base_tiles,base_tris,base_draws,half_base_tiles,half_base_tris,half_base_draws,face_tiles,face_tris,face_draws,half_face_tiles,half_face_tris,half_face_draws")?;')
    tail=rep(tail,'writeln!(ext,"{},{arm:?}', 'write!(ext,"{},{arm:?}')
    tail=rep(tail,'s.hidden_sea as u8,s.batches,s.rejected,s.selected,s.triangles)?;', '''s.hidden_sea as u8,s.batches,s.rejected,s.selected,s.triangles)?;
            write!(ext,",{},{}",s.used231,s.skip231 as u8)?;
            for x in s.city231.iter().flatten(){write!(ext,",{}",x)?;}
            writeln!(ext)?;''')
    return pre+'        let mut ext = io::BufWriter::new(fs::File::create(self.path.join("route218.csv"))?);'+tail
patch(R/'trial.rs',trial)
spec=json.loads((O/'snapshots/b230/spec.json').read_text())
sp=dict(build=231,version='0.10.38',parent=hashlib.sha256((O/'snapshots/b230/source.sha256').read_bytes()).hexdigest(),arms=[],libs={k:{x:v[x] for x in ('A','F')}for k,v in spec['libs'].items()},diag=sha,scripts={p.relative_to(P).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in (P/'assemble.py',P/'jobs/D3/half.rs.txt',P/'jobs/B2/ablate.py',P/'jobs/A2/ablate.py')})
(P/'snapshots/b231/spec.json').write_text(json.dumps(sp,indent=2)+'\n')
