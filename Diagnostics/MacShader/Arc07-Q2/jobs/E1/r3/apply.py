"""E1/r3: exact patch for one fresh copy of M/work/host3. Images and evidence only, timing stays on native03.

python3 -B apply.py <M/work/host5>          patch it and print the digests as JSON
python3 -B apply.py <copy> --check          build everything in memory, write nothing
Two separate groups: FIX (real slot counts, frozen private chains) and then MATH (MAC_MATH=safe).
All inputs and every replacement are checked before the first write.
"""
from pathlib import Path
import difflib, hashlib, json, os, sys

HERE = Path(__file__).resolve().parent
M = HERE.parents[2]
SUB = 'graphics/src/apple/'
CFG = '#[cfg(all(test,target_os="macos"))]\n'
INPUT = {
    'pipeline.rs': 'd78a06ec5f0b586b646587964ec2a086e7d13aa05d4db522cd076dfcfd7c4f45',
    'scene.rs': '02769b170ecac22440d231ac666ab0c37fb485cbbc3f7a878ba78470c8db9793',
    'review.rs': '0eab3d3afc032e4b0dbd28695393c7cfb63a3ca2464ca03669bf358f52de4056',
    'mac_period.rs': '8b8c4cf17f990942f8a07176fec6af006fab4283181da2006e452e7a3e4cf283',
    # Not edited. Checked because the patched code relies on them.
    'geometry.rs': '4be4b384c241d2b8ae5306db03f1659a90a87cbca81a35f59e5ef1c535b75bb4',
    'mac_multi.rs': '4f1f82f8248ad8a1b75ce64a076a5aac14a8cb8dc57da17c31e72e56704aa482',
    'mac_clean.rs': '26cc122cbf6072f392a77fae5118d1655019af7e9113f3b1dfaa8132df4e959e',
    'mac_b_route.rs': 'e23f2a431f2c0e522d3386d0127e67491d80d3c4139aac4245a3a65c8de47a00',
    'mac_label_draws.csv': '60c3436779302c0284a273067e85c73d9b45dcff4381861f559827a8f97d522e',
    'bench219/F/daylight.metal': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
    'bench219/F/clear_dusk.metal': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc',
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def edit(name, text, pairs):
    for old, new, *times in pairs:
        n = text.count(old)
        if n != (times or [1])[0]:
            raise SystemExit(f'{name}: anchor found {n} times, expected {(times or [1])[0]}:\n{old}')
        text = text.replace(old, new)
    return text


# ---- FIX. P1-1: count real slots. The old columns keep their F/not F meaning, two columns are added.
FIX = {'scene.rs': [
    ('    pub drawn_switches: usize,\n    pub bindings: usize,\n',
     '''    pub drawn_switches: usize,
    /// The two above only see F or not F. These two see every change of library.
    pub slot_switches: usize,
    pub slot_drawn: usize,
    pub bindings: usize,
'''),
    ('    pub trace: Vec<(usize,u32,u32,u32,bool)>,\n', '    /// Page, first and end index, index bytes, slot.\n    pub trace: Vec<(usize,u32,u32,u32,u8)>,\n'),
    ('uses:0,bindings:0,switches:0,drawn_switches:0,pages:0,\n', 'uses:0,bindings:0,switches:0,drawn_switches:0,slot_switches:0,slot_drawn:0,pages:0,\n'),
    ('        let mut last_draw:Option<bool>=None;\n', '        let mut last_draw=None;\n'),
    ('r.binding5(&mut prev,alt);', 'r.binding5(&mut prev,slot);', 2),
    ('r.draw5(&mut last_draw,alt);', 'r.draw5(&mut last_draw,slot);'),
    ('m.main_index_bytes219(),alt)); }', 'm.main_index_bytes219(),slot)); }'),
    ('        assert!(r.drawn_switches<=r.switches);\n',
     '        assert!(r.drawn_switches<=r.switches);\n        assert!(r.slot_drawn<=r.slot_switches && r.switches<=r.slot_switches && r.slot_switches<22);\n'),
    ('self.switches=0; self.drawn_switches=0;\n', 'self.switches=0; self.drawn_switches=0;\n        self.slot_switches=0; self.slot_drawn=0;\n'),
    ('''    pub(super) fn binding5(&mut self,prev:&mut Option<bool>,alt:bool){
        self.bindings+=1;
        if prev.replace(alt).is_some_and(|p| p!=alt){self.switches+=1;}
    }
    pub(super) fn draw5(&mut self,prev:&mut Option<bool>,alt:bool){
        if prev.replace(alt).is_some_and(|p| p!=alt){self.drawn_switches+=1;}
        self.uses+=usize::from(alt);
    }
}
''', '''    pub(super) fn binding5(&mut self,prev:&mut Option<u8>,slot:u8){
        self.bindings+=1;
        let (any,alt)=flip231(prev.replace(slot),slot);
        self.slot_switches+=any;self.switches+=alt;
    }
    pub(super) fn draw5(&mut self,prev:&mut Option<u8>,slot:u8){
        let (any,alt)=flip231(prev.replace(slot),slot);
        self.slot_drawn+=any;self.drawn_switches+=alt;
        self.uses+=usize::from(slot!=0);
    }
}
/// Another library, and a change between F and any candidate.
''' + CFG + '''fn flip231(old:Option<u8>,slot:u8)->(usize,usize){
    old.map_or((0,0),|p|(usize::from(p!=slot),usize::from((p!=0)!=(slot!=0))))
}
''' + CFG + '''#[test]
fn mac_slot_switches(){
    let count=|slots:&[u8]|{
        arm231("P1B",true);
        let mut s=retire231();
        let (mut bind,mut draw)=(None,None);
        for &x in slots {s.binding5(&mut bind,x);s.draw5(&mut draw,x);s.draw5(&mut draw,x);}
        assert_eq!((s.bindings,s.uses),(slots.len(),2*slots.iter().filter(|&&x|x!=0).count()));
        assert_eq!((s.slot_drawn,s.drawn_switches),(s.slot_switches,s.switches));
        let out=(s.slot_switches,s.switches);
        s.reset5();
        assert_eq!((s.slot_switches,s.slot_drawn),(0,0));
        out
    };
    // Page 5 is one library and page 6 another: the old count sees one change, there are two.
    assert_eq!(count(&[0,0,0,0,1,2,2]),(2,1));
    assert_eq!(count(&[1,2,3,1]),(3,0));
    assert_eq!(count(&[0,1,0,2,0]),(4,4));
    assert_eq!((count(&[]),count(&[3]),count(&[2,2])),((0,0),(0,0),(0,0)));
    for n in 0..1024u32 {
        let v:Vec<u8>=(0..5u32).map(|i|(n>>(2*i)&3) as u8).collect();
        let any=(1..5).filter(|&i|v[i]!=v[i-1]).count();
        let alt=(1..5).filter(|&i|v[i].min(1)!=v[i-1].min(1)).count();
        assert_eq!(count(&v),(any,alt),"{v:?}");
    }
}
'''),
], 'review.rs': [
    ('page_switches,drawn_switches,control,facade_binds").unwrap();', 'page_switches,drawn_switches,control,facade_binds,slot_switches,slot_drawn_switches").unwrap();'),
    ('filter(|w|w[0].4!=w[1].4).count());\n', 'filter(|w|(w[0].4!=0)!=(w[1].4!=0)).count());\n'
     '                        assert_eq!(state.slot_drawn,state.trace.windows(2).filter(|w|w[0].4!=w[1].4).count());\n'),
    ('filter(|row|row.4).count()', 'filter(|row|row.4!=0).count()'),
    ('{},{},{},{},{control},{}",state.pages,state.uses,state.switches,state.drawn_switches,state.bindings)',
     '{},{},{},{},{control},{},{},{}",state.pages,state.uses,state.switches,state.drawn_switches,state.bindings,state.slot_switches,state.slot_drawn)'),
    ('all(|t|t.4==(r.slot!=0))', 'all(|t|t.4==r.slot)'),
    ('''                    if state.plan.is_empty() {
                        assert_eq!(state.rows.iter().filter(|r|r.bind_switch).count(),state.switches);
                        assert_eq!(state.rows.iter().filter(|r|r.draw_switch).count(),state.drawn_switches);
                    } else if !dir''', '''                    // For every layout, also with two candidates side by side.
                    assert_eq!(state.rows.iter().filter(|r|r.bind_switch).count(),state.slot_switches);
                    assert_eq!(state.rows.iter().filter(|r|r.draw_switch).count(),state.slot_drawn);
                    if state.plan.is_empty() {
                        assert_eq!((state.switches,state.drawn_switches),(state.slot_switches,state.slot_drawn));
                    } else if !dir'''),
    ('for (page,lo,hi,bytes,alt) in state.trace{', 'for (page,lo,hi,bytes,slot) in state.trace{'),
    ('{bytes},{},{role}",u8::from(alt)).unwrap();', '{bytes},{},{role}",u8::from(slot!=0)).unwrap();'),
    ('state.binding5(&mut binds,route);', 'state.binding5(&mut binds,u8::from(route));'),
    ('state.draw5(&mut draws,route);', 'state.draw5(&mut draws,u8::from(route));'),
], 'mac_period.rs': [
    # P1-2: a private copy may be frozen while the unused original stays live.
    ('''    // Daylight with single lines frozen. Merely containing a line such as
    // `float _e6 = 0.0f;` is fine, so the live original must also be gone.
    if period == 0 {
        for line in day.difference(&dusk).filter(|l| !mine.contains(**l)) {
            let frozen = dusk_of(line);
            if !day.contains(frozen.as_str()) && mine.contains(frozen.as_str()) {
                return Err(format!("not daylight: frozen line {frozen}"));
            }
        }
    }
''', '''    // Daylight with single lines frozen, anywhere in the file. A candidate may keep
    // all of F as dead code beside a private copy, so a surviving live original
    // proves nothing. No frozen form of an F line is an ordinary line of day F.
    if period == 0 {
        for line in day.difference(&dusk) {
            let frozen = dusk_of(line);
            if !day.contains(frozen.as_str()) && mine.contains(frozen.as_str()) {
                return Err(format!("not daylight: frozen line {frozen}"));
            }
        }
        // Catches renamed lines too. Zero is too common for the same rule.
        let sun = |l: &&str| l.match_indices(LIVE[0].1).any(|(i, _)| !l[..i].ends_with(|c: char| c.is_ascii_digit()));
        if !day.iter().any(sun) {
            if let Some(l) = mine.iter().find(|l| sun(*l)) { return Err(format!("not daylight: clear dusk sun in {l}")); }
        }
    }
'''),
    ('return a * 0.0f + 0.24f; // was g.sun.w', 'return a * 0.0f + 0.25f; // was g.sun.w, 0.24f'),
    ('''        // The same generic line beside its live original is ordinary code.
        assert!(content(&format!("{DAY}float a = 0.24f;\\n"), 0, DAY, &dusk).is_ok());
''', '''        // A private copy frozen beside the live original, for each global.
        for line in ["float a = 0.24f;", "float b = 0.0f;", "float c = 0.0f;"] {
            let e = content(&format!("{DAY}float qh() {{\\n    {line}\\n}}\\n"), 0, DAY, &dusk).unwrap_err();
            assert!(e.contains("frozen line"), "{e}");
        }
        // Renamed: the sun is still recognised, a plain zero is not.
        assert!(content(&format!("{DAY}float q = 0.24f;\\n"), 0, DAY, &dusk).unwrap_err().contains("clear dusk sun"));
        assert!(content(&format!("{DAY}float q = 0.0f;\\nfloat r = 10.24f;\\n"), 0, DAY, &dusk).is_ok());
'''),
], 'pipeline.rs': [
    ('''    let half=format!("{dusk}\\n{site}\\n");
''', '''    // The original stays, only a private copy of any one site is frozen.
    let mut sites=0;
    for live in day.lines().map(str::trim).filter(|l|!l.starts_with("//") && mac_period::dusk_of(l)!=**l) {
        let copy=format!("{day}\\nfloat qh_private() {{\\n{}\\n}}\\n",mac_period::dusk_of(live));
        assert!(go(&copy,0,&[line(0,&copy)]).unwrap_err().contains("frozen line"),"{live}");
        sites+=1;
    }
    assert!(sites>=77,"{sites}");
    let half=format!("{dusk}\\n{site}\\n");
'''),
    (CFG + "type Extra231=(&'static str,u8,&'static str,Pipe);\n",
     '''/// Every daylight library in MAC_LINEAGE, with each live line frozen alone. No GPU.
''' + CFG + '''#[test]
#[ignore = "reads the files listed in MAC_LINEAGE"]
fn mac_chain_files(){
    let hex=source_digest::sha256_hex;
    let list=std::fs::read_to_string(std::env::var("MAC_LINEAGE").unwrap()).unwrap();
    let (mut files,mut cases,mut hidden)=(0,0,0);
    for row in list.lines().skip(1).filter(|r|r.starts_with("0\\t")){
        let path=row.split('\\t').nth(4).unwrap();
        let text=std::fs::read_to_string(path).unwrap();
        let lines:Vec<&str>=text.lines().collect();
        for (i,live) in lines.iter().enumerate(){
            let frozen=mac_period::dusk_of(live);
            if frozen==**live || live.trim().starts_with("//") {continue}
            let mut bad=lines.clone();
            bad[i]=&frozen;
            hidden+=usize::from(bad.iter().any(|l|l.trim()==live.trim()));
            let bad=bad.join("\\n");
            let own=format!("{}\\n0\\t{}\\t{}\\t{}\\t/x.metal",mac_period::HEADER,hex(F231[0].as_bytes()),hex(bad.as_bytes()),hex(mac_period::dusk_of(&bad).as_bytes()));
            let e=mac_period::admit(&bad,&hex(bad.as_bytes()),0,F231[0],F231[1],&own,hex).expect_err(path);
            assert!(e.contains("frozen line"),"{path}: {e}");
            cases+=1;
        }
        files+=1;
    }
    assert!(files>0 && cases>files && hidden>0);
    eprintln!("MAC_CHAIN_OK,{files},{cases},{hidden}");
}
''' + CFG + "type Extra231=(&'static str,u8,&'static str,Pipe);\n"),
]}

# ---- MATH. P1-4: the main view facade without fast math, F and candidates alike.
MATH = {'mac_period.rs': [
    ('/// The clear dusk form of a source.', '''/// MAC_MATH: unset keeps every compile as it was, "safe" is for images only.
pub fn math(v: Option<OsString>, read: Option<OsString>) -> Result<bool, String> {
    match v.as_deref().map(|s| s.to_str()) {
        None => Ok(false),
        Some(Some("safe")) if read.as_deref().and_then(|s| s.to_str()) == Some("1") => Ok(true),
        Some(Some("safe")) => Err(format!("MAC_MATH=safe needs SKYARC_READ=1, not {read:?}")),
        _ => Err(format!("MAC_MATH must be unset or safe, not {v:?}")),
    }
}

/// The clear dusk form of a source.'''),
    ('''    #[test]
    fn both_periods_and_edited_candidates_pass() {''', '''    #[test]
    fn safe_math_is_for_images() {
        let go = |v: Option<&str>, r: Option<&str>| math(v.map(OsString::from), r.map(OsString::from));
        for r in [None, Some("0"), Some("1")] { assert_eq!(go(None, r), Ok(false)); }
        assert_eq!(go(Some("safe"), Some("1")), Ok(true));
        for r in [None, Some("0"), Some(""), Some("yes")] { assert!(go(Some("safe"), r).unwrap_err().contains("SKYARC_READ=1")); }
        for v in ["", "0", "1", "fast", "relaxed", "SAFE", "safe "] {
            assert!(go(Some(v), Some("1")).unwrap_err().contains("unset or safe"), "{v:?}");
        }
    }
    #[test]
    fn both_periods_and_edited_candidates_pass() {'''),
], 'pipeline.rs': [
    ('    pub(super) multi231: Option<Multi231>,\n', '    pub(super) multi231: Option<Multi231>,\n    /// F for the main view under MAC_MATH=safe. `facade` also draws the mirror and stays as it was.\n    '
     + CFG + '    pub(super) safe231: Option<Pipe>,\n'),
    ('            multi231: multi231(d,&shader,src,rt)?,\n', '            multi231: multi231(d,&shader,src,rt)?,\n            ' + CFG + '            safe231: base231(d,&shader,src,rt)?,\n'),
    (CFG + 'fn make231(other', CFG + '''pub(super) const SAFE231:&str=" [safe]";
''' + CFG + '''pub(super) fn safe231()->bool {
    use std::env::var_os;
    mac_period::math(var_os("MAC_MATH"),var_os("SKYARC_READ")).unwrap_or_else(|e|panic!("{e}"))
}
/// mathMode (0 safe, 1 relaxed, 2 fast) and mathFloatingPointFunctions (0 fast, 1 precise), read back
/// from the options. metal 0.31 has no wrapper. Needs macOS 15, older systems stop here.
''' + CFG + '''fn record231(name:&str,want:&str,sha:&str,o:&CompileOptionsRef)->(isize,isize){
    use objc::{msg_send,sel,sel_impl};
    let has:[objc::runtime::BOOL;2]=unsafe{[msg_send![o,respondsToSelector:sel!(setMathMode:)],
        msg_send![o,respondsToSelector:sel!(setMathFloatingPointFunctions:)]]};
    assert!(has.iter().all(|&b|b!=objc::runtime::NO),"MAC_MATH: this Metal has no mathMode");
    if want=="safe" {
        let _:()=unsafe{msg_send![o,setMathMode:0isize]};
        let _:()=unsafe{msg_send![o,setMathFloatingPointFunctions:1isize]};
    }
    let got:(isize,isize)=unsafe{(msg_send![o,mathMode],msg_send![o,mathFloatingPointFunctions])};
    eprintln!("MAC_MATH,{name},{want},{sha},{},{}",got.0,got.1);
    got
}
/// Unchanged default options, unless safe math was requested.
''' + CFG + '''fn options231(safe:bool,name:&str,sha:&str)->CompileOptions {
    let o=CompileOptions::new();
    if safe {assert_eq!(record231(name,"safe",sha,&o),(0,1),"MAC_MATH: options were not accepted");}
    o
}
/// The F fragment again, compiled safe, with the vertex function of the original library.
''' + CFG + '''fn base231(d:&DeviceRef,base:&LibraryRef,src:&str,rt:bool)->Result<Option<Pipe>,String>{
    if !safe231() || !rt || src!=F231[usize::from(period231())] {return Ok(None)}
    let sha=source_digest::sha256_hex(src.as_bytes());
    // What the original library was compiled with: the same untouched options.
    record231("original","default",&sha,&CompileOptions::new());
    let lib=d.new_library_with_source(src,&options231(true,"F",&sha))?;
    Ok(Some(make231(&lib,None,d,base,"facade_vs","facade_fs",false,false,true)?))
}
''' + CFG + 'fn make231(other'),
    ('vs: &str, fs: &str, alpha: bool, probe: bool)\n    -> Result<Pipe, String> {\n    let p = RenderPipelineDescriptor::new();\n    p.set_label(&format!("{vs} + {fs}"));\n    p.set_vertex_function(Some(&*lib.get_function(vs, None)?));\n    p.set_vertex_descriptor(descriptors(vs));\n    if !matches!(fs, "cloud_fs" | "shock_fs" | "fs" | "compose_fs") {\n        p.set_depth_attachment_pixel_format(DEPTH);\n    }\n    if !fs.is_empty() {\n        p.set_fragment_function(Some(&*other',
     'vs: &str, fs: &str, alpha: bool, probe: bool, safe: bool)\n    -> Result<Pipe, String> {\n    let p = RenderPipelineDescriptor::new();\n    p.set_label(&format!("{vs} + {fs}{}",if safe {SAFE231} else {""}));\n    p.set_vertex_function(Some(&*lib.get_function(vs, None)?));\n    p.set_vertex_descriptor(descriptors(vs));\n    if !matches!(fs, "cloud_fs" | "shock_fs" | "fs" | "compose_fs") {\n        p.set_depth_attachment_pixel_format(DEPTH);\n    }\n    if !fs.is_empty() {\n        p.set_fragment_function(Some(&*other'),
    ('    let lib=d.new_library_with_source(&txt,&CompileOptions::new())?;\n    let ps=make231(&lib,keeper,d,base,"facade_vs",&name,false,false)?;\n',
     '    let safe=safe231();\n    let lib=d.new_library_with_source(&txt,&options231(safe,"single",hex))?;\n    let ps=make231(&lib,keeper,d,base,"facade_vs",&name,false,false,safe)?;\n'),
    ('''    let libraries:Vec<Library>=plan.libraries.iter().enumerate().map(|(i,text)|
        d.new_library_with_source(text,&CompileOptions::new())
''', '''    let safe=safe231();
    let first=|i:usize|plan.rules.iter().find(|r|r.library==i).unwrap();
    let libraries:Vec<Library>=plan.libraries.iter().enumerate().map(|(i,text)|
        d.new_library_with_source(text,&options231(safe,first(i).name,first(i).sha))
'''),
    ('"facade_vs",mac_multi::ENTRY,false,false)', '"facade_vs",mac_multi::ENTRY,false,false,safe)'),
], 'scene.rs': [
    ('    pub defer: bool,\n    pub uses: usize,\n', '    pub defer: bool,\n    /// MAC_MATH=safe: every facade page must use a pipeline that was compiled safe.\n    safe: bool,\n    pub uses: usize,\n'),
    ('unwrap_or_else(|e|panic!("{e}")),uses:0,', 'unwrap_or_else(|e|panic!("{e}")),\n            safe:super::pipeline::safe231(),uses:0,'),
    ('        assert_eq!(extra,pipes.option231.is_some() || multi.is_some());\n',
     '        assert_eq!(extra,pipes.option231.is_some() || multi.is_some());\n        assert_eq!(r.safe,pipes.safe231.is_some(),"MAC_MATH");\n'),
    ('                (0,_)=>(&pipes.facade,"F",""),\n', '                (0,_)=>(pipes.safe231.as_ref().unwrap_or(&pipes.facade),"F",""),\n'),
    ('            let mut bound_here=!r.defer;\n', '            if r.safe {assert!(chosen.label().ends_with(super::pipeline::SAFE231),"MAC_MATH: page {page} {name}");}\n            let mut bound_here=!r.defer;\n'),
], 'review.rs': [
    ('    eprintln!("MAC_OPTIONS,', '    // Refused here for timing, before a device exists.\n    let safe=super::pipeline::safe231();\n    eprintln!("MAC_OPTIONS,'),
    ('Read routes.csv, draws.csv and log together.")).unwrap();', 'Read routes.csv, draws.csv and log together.{}",\n        if safe {" Facade compiled with MAC_MATH=safe: compare only with other safe runs."} else {""})).unwrap();'),
]}
GROUPS = [('1-fix.patch', FIX), ('2-math.patch', MATH)]
EDITED = [n for n in INPUT if any(n in g for _, g in GROUPS)]


def build(before):
    """The text after each group, and one diff per group."""
    now, diffs = dict(before), {}
    for name, group in GROUPS:
        new = {n: edit(n, now[n], group.get(n, [])) for n in EDITED}
        diffs[name] = ''.join(''.join(difflib.unified_diff(now[n].splitlines(True), new[n].splitlines(True), 'a/' + SUB + n, 'b/' + SUB + n))
                              for n in sorted(new))
        now = new
    return now, diffs


def main():
    args = sys.argv[1:]
    check = args[1:] == ['--check']
    if not args or len(args) > 1 and not check: raise SystemExit(__doc__)
    root = Path(args[0]).resolve(strict=True)
    if not check and root != (M / 'work').resolve() / 'host5' and (HERE / 'tmp').resolve() not in root.parents:
        raise SystemExit(f'refusing {root}: use a fresh copy of work/host3 named work/host5')
    before = {}
    for name, want in INPUT.items():
        p = root / SUB / name
        if p.resolve() != p or not p.is_file() or p.stat().st_nlink != 1: raise SystemExit(f'{p}: not a private regular file')
        raw = p.read_bytes()
        if sha(raw) != want: raise SystemExit(f'{name}: sha256 {sha(raw)}, expected {want}. Use a fresh copy of work/host3')
        before[name] = raw.decode()
    after, diffs = build({n: before[n] for n in EDITED})
    out = {'output': {n: sha(t.encode()) for n, t in after.items()}, 'patches': {n: sha(t.encode()) for n, t in diffs.items()}}
    pin = HERE / 'output.json'
    if pin.exists() and json.loads(pin.read_text()) != out: raise SystemExit('result differs from output.json')
    if not check:
        for name, text in after.items():
            p = root / SUB / name
            tmp = p.with_name(name + '.e1r3')
            with open(tmp, 'xb') as f: f.write(text.encode())
            os.chmod(tmp, p.stat().st_mode & 0o777)
            os.replace(tmp, p)
            assert sha(p.read_bytes()) == out['output'][name]
    print(json.dumps({'root': str(root), 'written': not check, 'input': INPUT, **out}, indent=1))
    return out, diffs


if __name__ == '__main__':
    main()
