from pathlib import Path
import re
for name in ['profile/selector.rs','profile/guards.rs','profile/asset_cases.rs']:
    p=Path(name)
    s=p.read_text()
    if name.endswith('selector.rs'):
        s=s.replace('impl Route<\'_> {','''// A fresh group.select result and its approved publication epoch.
// Branch spelling is exact: main/on is never a profile/on authorization.
pub struct Approval<'a> {
    pub generation: u64,
    pub branch: &'a str,
}

impl Route<'_> {''')
        s=s.replace('approved: Mode,', "approved: Approval<'_>,")
        s=s.replace('|| current.mode != approved','''|| current.snapshot.generation != approved.generation
            || !matches!((current.mode, approved.branch),
                 (Mode::Off, "A") | (Mode::Split, "profile/split") | (Mode::On, "profile/on"))''')
        s=s.replace('.lookup(plan, plan.mode, draw, actual, plan.snapshot)', '.lookup(plan, approval(plan.mode,plan.snapshot.generation), draw, actual, plan.snapshot)')
    if name.endswith('guards.rs'):
        s='''fn approval(mode:Mode, generation:u64)->Approval<'static>{
    Approval { generation, branch:match mode {
        Mode::Off=>"A",Mode::Split=>"profile/split",Mode::On=>"profile/on"
    }}
}

'''+s
        a=s.index('        for mode in [Mode::On, Mode::Split, Mode::Off]')
        s=s[:a]+'''        for wrong in [
            approval(Mode::On,f.generation-1),
            Approval{generation:f.generation,branch:"main/on"},
            Approval{generation:f.generation,branch:"profile"},
            Approval{generation:f.generation,branch:"rough/on"},
        ] {
            assert_eq!(saved.lookup(&plan,wrong,draw,f.body,&f),Err(Replan));
        }
'''+s[a:]
    s=re.sub(r'\.lookup\(([^,]+), (Mode::On|mode),',r'.lookup(\1, approval(\2,f.generation),',s)
    p.write_text(s)
