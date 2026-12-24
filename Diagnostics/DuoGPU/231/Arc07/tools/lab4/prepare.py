"""Make prospective label amendments only on new, separate, test-only clones.
Given immutable inputs, generate unified diffs and new local Rust tests. Does not run GPU.
"""
from pathlib import Path
import hashlib,difflib,subprocess
if not __debug__:raise RuntimeError
D=Path(__file__).resolve().parents[2]
def replace(s,old,new):
 assert s.count(old)==1,old
 return s.replace(old,new)
for label,gate,choices,key in [('fc','P1B','"TRUE"|"COPY"|"FC"','84eeff2e854a7adf564cf86e0061ac42c11ba9f6ce6334d536984d6373dca818'),('glass','GLASS','"HLP"|"COPY"','a0370b1a72633c195834bf04536e7d71e017251fb091df36541593d0559db2a9')]:
 old=D/f'work/lab{label}';new=D/f'work/lab4-{label}';root=Path('graphics/src/apple')
 assert old.is_dir() and old.resolve()==old and not new.exists() and new.resolve()==new
 doc=D/f'analysis/{label}1/SHA256SUMS'
 assert hashlib.sha256(doc.read_bytes()).hexdigest()==key
 auth={n:h for h,n in map(lambda r:r.split('  ',1),doc.read_text().splitlines())}
 subprocess.run(['cp','-cR',old,new],check=True)
 diff=[]
 for f in ['scene.rs','pipeline.rs','review.rs']:
  path=root/f;p=new/path
  assert p.is_file() and p.resolve()==p and p.stat().st_nlink==1 and not p.samefile(old/path)
  s=base=p.read_text();assert hashlib.sha256(base.encode()).hexdigest()==auth[str((old/path).relative_to(D))]
  if f=='scene.rs':
   s=replace(s,'    pub switches: usize,','    pub switches: usize,\n    pub drawn_switches: usize,')
   s=replace(s,'mode.to_string(),capture,uses:0,switches:0,','mode.to_string(),capture,uses:0,switches:0,drawn_switches:0,')
   s=replace(s,'        let mut prev=None;\n        for (page,m) in city.iter().enumerate() {','        let mut prev=None;\n        let mut last_draw:Option<bool>=None;\n        for (page,m) in city.iter().enumerate() {')
   s=replace(s,'                if alt {r.uses+=1}', '''                if last_draw.is_some_and(|v|v!=alt){r.drawn_switches+=1;}
                last_draw=Some(alt);
                if alt {r.uses+=1}''')
   a=s.index('        if !measured {r.uses=0;r.switches=0;r.pages=0;');b=s.index('\n',a)
   s=s[:a]+'''        assert!(r.drawn_switches<=r.switches);
        if !measured {r.uses=0;r.switches=0;r.drawn_switches=0;r.pages=0;r.profile=0;r.source="";}'''+s[b:]
  elif f=='pipeline.rs':
   s=replace(s,'std::env::var("SKYARC_LAB_GATE").unwrap_or_default();','std::env::var("SKYARC_LAB_GATE").expect("explicit offline route");')
  else:
   a=s.index('    let mode=env::var("SKYARC_LAB_GATE")');b=s.index('    let mut enc=',a)
   s=s[:a]+'''    let mode=env::var("SKYARC_LAB_GATE").expect("explicit host route");
    let control=env::var("SKYARC_CONTROL").expect("explicit experiment name");
    assert!(valid_pair4(&mode,&control));
    assert!(capture && period==0 && env::var("SKYARC_MOBILE_BUDGET").as_deref()==Ok("1"));
    fs::write(dir.join("EXPERIMENT.txt"),format!("macOS daytime only; host library F, route {mode}/{control}. Read routes.csv, draws.csv and log together.")).unwrap();
'''+s[b:]
   s=replace(s,'shader,pages,active_draws,switches"', 'shader,pages,active_draws,page_switches,drawn_switches,control"')
   s=replace(s,'if state.profile!=0 {assert_eq!(state.profile,id);}', '''assert_eq!(state.profile!=0,control!="F");
                    if state.profile!=0 {assert_eq!(state.profile,id);}
                    if rep>=warm {
                        assert_eq!(state.drawn_switches,state.trace.windows(2).filter(|w|w[0].4!=w[1].4).count());
                        assert_eq!(state.uses,state.trace.iter().filter(|row|row.4).count());
                    }''')
   s=replace(s,'{key},{},{},{}",state.pages,state.uses,state.switches)', '{key},{},{},{},{},{control}",state.pages,state.uses,state.switches,state.drawn_switches)')
   s+='''
fn valid_pair4(mode:&str,control:&str)->bool {
    matches!((mode,control),("F","F")|("@gate",@choices))
}
#[test]
fn strict_labels_4(){
    assert!(valid_pair4("F","F"));
    for p in ["F","@gate","","missing","x"] {
        for c in ["","A","F","TRUE","FC","COPY","HLP","none","f"] {
            let expected=(p=="F" && c=="F") || (p=="@gate" && [@array].contains(&c));
            assert_eq!(valid_pair4(p,c),expected);
        }
    }
}
'''.replace('@gate',gate).replace('@choices',choices).replace('@array',choices.replace('|',','))
  diff.extend(difflib.unified_diff(base.splitlines(True),s.splitlines(True),fromfile='a/'+str(path),tofile='b/'+str(path)))
  p.write_text(s)
 with (D/'tools/lab4'/f'{label}.diff').open('x')as h:h.writelines(diff)

