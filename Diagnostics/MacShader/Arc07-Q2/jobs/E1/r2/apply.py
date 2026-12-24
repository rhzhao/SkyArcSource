"""E1/r2: exact patch for one fresh copy of M/work/host2.

python3 -B apply.py <copy>          patch it and print the digests as JSON
python3 -B apply.py <copy> --check  build everything in memory, write nothing
All inputs and every replacement are checked before the first write.
"""
from pathlib import Path
import difflib, hashlib, json, sys

HERE = Path(__file__).resolve().parent
M = HERE.parents[2]
SUB = 'graphics/src/apple/'
CFG = '#[cfg(all(test,target_os="macos"))]\n'
INPUT = {
    'geometry.rs': '9315f1e83e7e960c8d04f0bbad06cd15434eb0ec8b7f2fe63ec1a76cd5fbf765',
    'pipeline.rs': 'c6c9fd40717d44eeecf87df94ded2342a6c333d55df0966aa4b6d82000bcf50d',
    'scene.rs': '952d4105d3346de636c7d0c668e54e9932881b3e3986c0497e8f353ebf7a107d',
    'review.rs': 'e7c67fd64f009eac0377256a8c4ebabb91dc7ed08d4c83ad1985580c106d4cb0',
    'mac_multi.rs': 'c4035f8730010ee7de9afca6451dede96b306fb29a573698664396621a84e0b1',
    # Not edited. Checked because the patched code relies on them.
    'mac_clean.rs': '26cc122cbf6072f392a77fae5118d1655019af7e9113f3b1dfaa8132df4e959e',
    'mac_b_route.rs': 'e23f2a431f2c0e522d3386d0127e67491d80d3c4139aac4245a3a65c8de47a00',
    'bench219/F/daylight.metal': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
    'bench219/F/clear_dusk.metal': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc',
}
NEW = {
    'mac_period.rs': None,
    # Byte copy of DuoGPU/231/Arc07/maclab/r3a-fc/draws.csv, 154 lines.
    'mac_label_draws.csv': '60c3436779302c0284a273067e85c73d9b45dcff4381861f559827a8f97d522e',
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def edit(name, text, pairs):
    for old, new in pairs:
        n = text.count(old)
        if n != 1:
            raise SystemExit(f'{name}: anchor found {n} times, expected 1:\n{old}')
        text = text.replace(old, new)
    return text


GEOMETRY = [
    ('    pub(super) packed231: (usize,usize,u32,u32,u128,bool,usize,usize),\n',
     '''    /// Vertices, vertices of material 31, vertex and index CRC, material mask,
    /// one material per triangle, direct glass vertices, wall vertices.
    pub(super) packed231: (usize,usize,u32,u32,u128,bool,usize,usize),
'''),
    ('let (mask,same,n37,nglass)=capability_mac(vert,idx,nb);', 'let (mask,same,panes,walls)=capability_mac(vert,idx,nb);'),
    ('{mask:x},{same},{n37},{nglass},{}",now', '{mask:x},{same},{panes},{walls},{}",now'),
    ('super::gp219::crc(idx),mask,same,n37,nglass)', 'super::gp219::crc(idx),mask,same,panes,walls)'),
    (CFG + 'fn capability_mac(',
     '''/// Vertex counts for the log only, no route reads them. Materials in F:
/// 32, 37, 63 call `facade_glass` directly. 38..=45 and 64 are `wall_finish`.
/// Counted as neither: 1..=5 paving and roofs whose glass depends on the normal,
/// 54..=58 painted procedural windows without `facade_glass`, 59 a curtain wall
/// that adds a grid over `facade_glass`, 60 ribbed wall tile.
''' + CFG + 'fn capability_mac('),
    ('let (mut mask,mut n37,mut glass)=(0u128,0,0);', 'let (mut mask,mut panes,mut walls)=(0u128,0,0);'),
    ('        n37+=usize::from(k==37);\n        glass+=usize::from(matches!(k,38..=45|64));\n',
     '        panes+=usize::from(matches!(k,32|37|63));\n        walls+=usize::from(matches!(k,38..=45|64));\n'),
    ('    (mask,same,n37,glass)\n', '    (mask,same,panes,walls)\n'),
    ('(1u128<<32,true,0,0));\n', '(1u128<<32,true,3,0));\n'),
    ('        assert!(!capability_mac(&v,&ix[..nb*2],nb).1);\n    }\n',
     '''        assert!(!capability_mac(&v,&ix[..nb*2],nb).1);
        // One triangle of each material.
        ix[0]=0;
        for k in 0..128u8 {
            for at in [15,39,63] {v[at]=k;}
            let want=match k {32|37|63=>(3,0),38..=45|64=>(0,3),_=>(0,0)};
            let (mask,same,panes,walls)=capability_mac(&v,&ix,nb);
            assert_eq!((mask,same,(panes,walls)),(1u128<<k,true,want),"material {k}");
        }
    }
'''),
]

BASE231 = '''    let period=period231();
    let (base_src,profile)=(F231[usize::from(period)],2+period);
'''
PIPELINE = [
    ('#[path = "mac_multi.rs"]\npub(super) mod mac_multi;\n',
     '#[path = "mac_multi.rs"]\npub(super) mod mac_multi;\n' + CFG + '#[path = "mac_period.rs"]\npub(super) mod mac_period;\n'),
    (CFG + "type Extra231=(&'static str,u8,&'static str,Pipe);\n",
     CFG + '''const F231:[&str;2]=[include_str!("bench219/F/daylight.metal"),include_str!("bench219/F/clear_dusk.metal")];
/// Never defaulted: a missing or misspelled period stops the test.
''' + CFG + '''pub(super) fn period231()->u8 {
    mac_period::period(std::env::var_os("SKYARC_PERIOD")).unwrap_or_else(|e|panic!("{e}"))
}
/// Refuses a facade library of the wrong or an unknown period before Metal compiles it.
''' + CFG + '''fn admit231(name:&str,text:&str,sha:&str,period:u8){
    let path=std::env::var("MAC_LINEAGE").unwrap_or_else(|e|panic!("MAC_PERIOD {name}: MAC_LINEAGE: {e}"));
    assert!(path.starts_with('/'),"MAC_PERIOD {name}: MAC_LINEAGE must be absolute");
    let list=std::fs::read_to_string(&path).unwrap_or_else(|e|panic!("MAC_PERIOD {name}: {path}: {e}"));
    let found=mac_period::admit(text,sha,period,F231[0],F231[1],&list,source_digest::sha256_hex)
        .unwrap_or_else(|e|panic!("MAC_PERIOD {name}: {e}"));
    let [a,b,c]=found.live;
    eprintln!("MAC_PERIOD,{name},{period},{sha},{},{a},{b},{c},{},{}",source_digest::sha256_hex(list.as_bytes()),found.kept,found.sites);
}
''' + CFG + '''#[test]
fn mac_period_real_sources(){
    let hex=source_digest::sha256_hex;
    let [day,dusk]=F231;
    assert_eq!(mac_period::dusk_of(day),dusk);
    let line=|p:u8,text:&str|format!("{p}\\t{}\\t{}\\t{}\\t/x.metal",hex(F231[usize::from(p)].as_bytes()),hex(text.as_bytes()),hex(mac_period::dusk_of(text).as_bytes()));
    let go=|text:&str,p:u8,rows:&[String]|{
        let list=format!("{}\\n{}\\n",mac_period::HEADER,rows.join("\\n"));
        mac_period::admit(text,&hex(text.as_bytes()),p,day,dusk,&list,hex)
    };
    for (p,text,other) in [(0u8,day,dusk),(1,dusk,day)] {
        let both=[line(p,text),line(1-p,other)];
        let found=go(text,p,&both).unwrap();
        assert!(found.sites>0 && found.kept==found.sites);
        assert_eq!(found.live.iter().all(|&n|n>0),p==0);
        // The other period's library: honest row, false row, no row, two rows.
        assert!(go(other,p,&both).unwrap_err().contains("registered for period"));
        assert!(go(other,p,&[line(p,other)]).unwrap_err().contains("live globals"));
        assert!(go(text,p,&both[1..]).unwrap_err().contains("not registered"));
        assert!(go(text,p,&[line(p,text),line(p,text)]).unwrap_err().contains("repeated"));
    }
    // One line of a daylight library frozen, and one line of a dusk library live.
    let site=day.lines().map(str::trim).find(|l|l.ends_with("= g.sun.w;")).expect("site");
    let half=day.replace(site,&mac_period::dusk_of(site));
    assert!(half!=day && go(&half,0,&[line(0,&half)]).unwrap_err().contains("frozen line"));
    let half=format!("{dusk}\\n{site}\\n");
    assert!(go(&half,1,&[line(1,&half)]).unwrap_err().contains("live globals"));
}
/// Every library in MAC_LINEAGE passes in its period and is refused in the other. No GPU.
''' + CFG + '''#[test]
#[ignore = "reads the files listed in MAC_LINEAGE"]
fn mac_lineage_files(){
    let hex=source_digest::sha256_hex;
    let list=std::fs::read_to_string(std::env::var("MAC_LINEAGE").unwrap()).unwrap();
    let mut seen=[0;2];
    for row in list.lines().skip(1){
        let c:Vec<&str>=row.split('\\t').collect();
        let text=std::fs::read_to_string(c[4]).unwrap();
        assert_eq!(hex(text.as_bytes()),c[2],"{}",c[4]);
        let p:u8=c[0].parse().unwrap();
        for q in 0..2u8 {
            let r=mac_period::admit(&text,c[2],q,F231[0],F231[1],&list,hex);
            assert_eq!(r.is_ok(),p==q,"{} in period {q}: {r:?}",c[4]);
            // The code alone decides the same.
            assert_eq!(mac_period::content(&text,q,F231[0],F231[1]).is_ok(),p==q,"{}",c[4]);
        }
        seen[usize::from(p)]+=1;
    }
    assert!(seen[0]>0 && seen[1]>0);
    eprintln!("MAC_LINEAGE_OK,{},{}",seen[0],seen[1]);
}
''' + CFG + "type Extra231=(&'static str,u8,&'static str,Pipe);\n"),
    ('''    let period=std::env::var("SKYARC_PERIOD").unwrap();
    let (base_src,profile)=match period.as_str(){
      "0"=>(include_str!("bench219/F/daylight.metal"),2u8),
      "1"=>(include_str!("bench219/F/clear_dusk.metal"),3u8),
      _=>panic!("bad period")
    };
''', BASE231),
    ('''{return Ok(None)} // see multi231
''', '''{return Ok(None)} // see multi231
    // Here, not at the first page, so a run without any candidate page fails too.
    let rule=std::env::var("MAC_RULE").unwrap();
    assert!(super::scene::material_rule(&rule,false).is_some(),"MAC_RULE must be set or cleanfb, not {rule:?}");
'''),
    ('''    assert_eq!(std::env::var("MAC_DIGEST").unwrap(),sha);
''', '''    assert_eq!(std::env::var("MAC_DIGEST").unwrap(),sha);
    admit231("single",&txt,&sha,period);
'''),
    ('''    let (base_src,profile)=match std::env::var("SKYARC_PERIOD").unwrap().as_str(){
      "0"=>(include_str!("bench219/F/daylight.metal"),2u8),
      "1"=>(include_str!("bench219/F/clear_dusk.metal"),3u8),
      _=>panic!("bad period")
    };
''', BASE231),
    ('''.unwrap_or_else(|e|panic!("MAC_MULTI: {e}"));
''', '''.unwrap_or_else(|e|panic!("MAC_MULTI: {e}"));
    // All libraries are admitted before the first one is compiled.
    for (i,text) in plan.libraries.iter().enumerate(){
        let r=plan.rules.iter().find(|r|r.library==i).unwrap();
        admit231(r.name,text,r.sha,period);
    }
'''),
]

SCENE = [
    ('    capture: bool,\n    pub uses: usize,\n',
     '    capture: bool,\n    /// MAC_DEFER=1: a facade page binds at its first real draw, not before.\n    pub defer: bool,\n    pub uses: usize,\n'),
    ('Some(Lab231{mode:mode.to_string(),capture,uses:0,',
     'Some(Lab231{mode:mode.to_string(),capture,\n            defer:super::pipeline::mac_period::flag("MAC_DEFER",std::env::var_os("MAC_DEFER")).unwrap_or_else(|e|panic!("{e}")),uses:0,'),
    ('let (nv,n31,vc,ic,mask,same,n37,nglass)=m.packed231;', 'let (nv,n31,vc,ic,mask,same,panes,walls)=m.packed231;'),
    ('route_mac(mask,same,n37,nglass,nv,Choice::takes(m.clean231))', 'route_mac(mask,same,Choice::takes(m.clean231))'),
    ('{mask:x},{same},{n37},{nglass},{}",u8', '{mask:x},{same},{panes},{walls},{}",u8'),
    ('''            e.set_render_pipeline_state(chosen);
            r.binding5(&mut prev,alt);
''', '''            let mut bound_here=!r.defer;
            if bound_here {
                e.set_render_pipeline_state(chosen);
                r.binding5(&mut prev,alt);
            }
'''),
    ('''                m.draw(e,ix.clone());
                draws+=1;''', '''                if !bound_here {
                    e.set_render_pipeline_state(chosen);
                    r.binding5(&mut prev,alt);
                    bound_here=true;
                }
                m.draw(e,ix.clone());
                draws+=1;'''),
    ('let bind_switch=bound.replace(slot)', 'let bind_switch=bound_here && bound.replace(slot)'),
    ('bind_switch,draw_switch,clean,clean_ns});', 'bind_switch,draw_switch,clean,clean_ns,bound:bound_here});'),
    ('''impl Lab231 {
    pub(super) fn reset5(''', '''impl Lab231 {
    /// Every facade page binds once. With MAC_DEFER=1 only the drawn ones do.
    pub(super) fn expected_binds(&self)->usize {
        if self.defer {self.rows.iter().filter(|r|r.draws>0).count()} else {22}
    }
    pub(super) fn reset5('''),
    (CFG + 'fn route_mac(mask:u128,same:bool,n37:usize,glass:usize,nv:usize,clean:bool)->bool {',
     '''/// None refuses the name, extra231 checks it once. lowglass, wall and noglass were removed: they read the
/// wall count as glass and the count of material 37 as walls.
''' + CFG + '''pub(super) fn material_rule(rule:&str,clean:bool)->Option<bool> {
    match rule {"set"=>Some(true),"cleanfb"=>Some(clean),_=>None}
}
''' + CFG + '''#[test]
fn mac_rule_names(){
    for clean in [false,true] {
        assert_eq!((material_rule("set",clean),material_rule("cleanfb",clean)),(Some(true),Some(clean)));
        for bad in ["lowglass","wall","noglass","","SET","set ","cleanfb2"] {assert_eq!(material_rule(bad,clean),None,"{bad}");}
    }
}
''' + CFG + 'fn route_mac(mask:u128,same:bool,clean:bool)->bool {'),
    ('''    match rule.as_str(){
       "set"=>true, "lowglass"=>glass*5<nv,"wall"=>n37>0,"noglass"=>glass==0,"cleanfb"=>clean,
       _=>panic!("bad material rule")
    }
''', '    material_rule(rule,clean).expect("MAC_RULE")\n'),
]

MULTI = [
    ("    pub clean: &'static str,\n    pub clean_ns: u64,\n}\n",
     "    pub clean: &'static str,\n    pub clean_ns: u64,\n    /// False only for a page without draws under MAC_DEFER=1.\n    pub bound: bool,\n}\n"),
]

REVIEW = [
    ('    assert!(warm >= 1 || capture || sequence);\n',
     '    assert!(warm_ok(warm,capture,sequence),"timing needs SKYARC_WARM>=2");\n'),
    ('    let period:u8=env::var("SKYARC_PERIOD").map_or(0,|v|v.parse().unwrap());\n',
     '''    let period=super::pipeline::period231();
    let defer=super::pipeline::mac_period::flag("MAC_DEFER",env::var_os("MAC_DEFER")).unwrap_or_else(|e|panic!("{e}"));
    eprintln!("MAC_OPTIONS,{period},{},{}",u8::from(defer),u8::from(sequence));
'''),
    ('gpu_start,gpu_end,gpu_ms,heat,allocated").unwrap();\n', 'gpu_start,gpu_end,gpu_ms,heat,allocated,heat_before,read_blits").unwrap();\n'),
    ('"serial,rep,page,first_index,end_index,index_bytes,alternate").unwrap();\n', '"serial,rep,page,first_index,end_index,index_bytes,alternate,role").unwrap();\n'),
    ('bind_switch,draw_switch,clean,clean_ns").unwrap();\n', 'bind_switch,draw_switch,clean,clean_ns,bound").unwrap();\n'),
    ('assert_eq!((state.frames,state.pages,state.bindings),(1,22,22));', 'assert_eq!((state.frames,state.pages,state.bindings),(1,22,state.expected_binds()));'),
    ('''                    super::scene::arm231(&mode,capture && rep>=warm);
                    let begin=Instant::now();
''', '''                    super::scene::arm231(&mode,capture && rep>=warm);
                    let heat_before=thermal_state();
                    let begin=Instant::now();
'''),
    ('                    assert_eq!((state.pages,state.bindings),(22,22));\n',
     '''                    assert_eq!(state.defer,defer);
                    assert_eq!((state.pages,state.bindings),(22,state.expected_binds()));
'''),
    ('                        assert_eq!(mine.count(),r.draws);\n',
     '                        assert_eq!(mine.count(),r.draws);\n                        assert_eq!(r.bound,!defer || r.draws>0);\n'),
    ('{role},{},{},{},{},{},{}",r.page,', '{role},{},{},{},{},{},{},{}",r.page,'),
    ('u8::from(r.draw_switch),r.clean,r.clean_ns).unwrap();', 'u8::from(r.draw_switch),r.clean,r.clean_ns,u8::from(r.bound)).unwrap();'),
    ('{serial},{rep},{page},{lo},{hi},{bytes},{}",u8::from(alt))', '{serial},{rep},{page},{lo},{hi},{bytes},{},{role}",u8::from(alt))'),
    ('''                    let heat:isize=unsafe{
                        let info:*mut objc::runtime::Object=msg_send![objc::class!(NSProcessInfo), processInfo];
                        msg_send![info, thermalState]
                    };
''', '                    let heat=thermal_state();\n'),
    ('{:.6},{heat},{alloc}",lab::lib_origin(id)', '{:.6},{heat},{alloc},{heat_before},{}",lab::lib_origin(id)'),
    ('p.x,p.y,p.z,1000.*(end-start)).unwrap();\n',
     '''p.x,p.y,p.z,1000.*(end-start),u8::from(read.is_some())).unwrap();
                    // After the row, so a refused frame can still be inspected.
                    assert!(settled(role,sequence,uploads,bytes),"timed frame {serial}/{rep} uploaded {uploads}, {bytes} bytes");
'''),
    ('''pub(super) fn valid_pair4(mode:&str,control:&str)->bool {
''', '''fn thermal_state()->isize {
    unsafe{
        let info:*mut objc::runtime::Object=msg_send![objc::class!(NSProcessInfo), processInfo];
        msg_send![info, thermalState]
    }
}
/// Fixed timing discards at least two frames per point. A sequence has its own gate.
fn warm_ok(warm:usize,capture:bool,sequence:bool)->bool {capture || sequence || warm>=2}
/// A fixed timed frame must not stream. Reads and sequences may, and report it.
fn settled(role:&str,sequence:bool,uploads:u32,bytes:u64)->bool {
    role!="time" || sequence || (uploads,bytes)==(0,0)
}
#[test]
fn mac_timing_gates(){
    assert!(warm_ok(2,false,false) && warm_ok(8,false,false) && warm_ok(0,true,false) && warm_ok(0,false,true));
    assert!(!warm_ok(0,false,false) && !warm_ok(1,false,false));
    assert!(settled("time",false,0,0));
    for (uploads,bytes) in [(1,0),(0,1),(3,4096)] {
        assert!(!settled("time",false,uploads,bytes));
        assert!(settled("time",true,uploads,bytes) && settled("warm",false,uploads,bytes) && settled("read",false,uploads,bytes));
    }
}

pub(super) fn valid_pair4(mode:&str,control:&str)->bool {
'''),
    ('for c in ["","A","F","TRUE","FC","COPY","HLP","none","f"] {', 'for c in ["","A","F","TRUE","FC","COPY","ALT","HLP","none","f"] {'),
    ('["TRUE","COPY","FC"].contains(&c)', '["TRUE","COPY","FC","ALT"].contains(&c)'),
    ('    assert_eq!(request5(None,None).unwrap(),None);\n',
     '''    assert!(valid_pair4("P1B","ALT") && request5(Some("P1B".into()),Some("ALT".into())).is_ok());
    for (p,c) in [("F","ALT"),("ALT","ALT"),("P1B","alt"),("P1B","ALT ")] {
        assert!(!valid_pair4(p,c) && request5(Some(p.into()),Some(c.into())).is_err());
    }
    assert_eq!(request5(None,None).unwrap(),None);
'''),
    ('include_str!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/maclab/r3a-fc/draws.csv")', 'include_str!("mac_label_draws.csv")'),
]
EDITS = {'geometry.rs': GEOMETRY, 'pipeline.rs': PIPELINE, 'scene.rs': SCENE, 'mac_multi.rs': MULTI, 'review.rs': REVIEW}


def main():
    args = sys.argv[1:]
    check = args[1:] == ['--check']
    if not args or len(args) > 1 and not check:
        raise SystemExit(__doc__)
    root = Path(args[0]).absolute()
    if not check:
        # Only a new directory beside the frozen hosts, or a private one of this job.
        real = root.resolve()
        frozen = [(M / 'work' / n).resolve() for n in ('host', 'host2', 'x1', 'xref', 'x1fix')]
        inside = real.parent == (M / 'work').resolve() or (HERE / 'tmp').resolve() in real.parents
        if real in frozen or not inside:
            raise SystemExit('refusing this directory, use a fresh copy of host2 in M/work')
    dest = root / SUB
    before, after = {}, {}
    for name, want in INPUT.items():
        p = dest / name
        if p.resolve() != p or not p.is_file() or p.stat().st_nlink != 1:
            raise SystemExit(f'{p}: not a private regular file')
        raw = p.read_bytes()
        if sha(raw) != want:
            raise SystemExit(f'{name}: sha256 {sha(raw)}, expected {want}. Use a fresh copy of work/host2')
        before[name] = raw.decode()
    for name, pairs in EDITS.items():
        after[name] = edit(name, before[name], pairs)
    for name, want in NEW.items():
        raw = (HERE / 'src' / name).read_bytes()
        if want and sha(raw) != want:
            raise SystemExit(f'src/{name} changed')
        if (dest / name).exists() or (dest / name).is_symlink():
            raise SystemExit(f'{name} already exists')
        after[name] = raw.decode()
    # A pinned result also catches an accidental edit of this script or src/.
    pin = HERE / 'output.json'
    out = {n: sha(t.encode()) for n, t in after.items()}
    if pin.exists() and json.loads(pin.read_text()) != out:
        raise SystemExit('result differs from output.json')
    diff = ''.join(''.join(difflib.unified_diff(before.get(n, '').splitlines(True), after[n].splitlines(True),
        fromfile='a/' + SUB + n if n in before else '/dev/null', tofile='b/' + SUB + n)) for n in sorted(after))
    if not check:
        for name, text in after.items():
            (dest / name).write_bytes(text.encode())
            assert sha((dest / name).read_bytes()) == out[name]
    print(json.dumps({'root': str(root), 'written': not check, 'input': INPUT, 'output': out,
        'patch_sha256': sha(diff.encode())}, indent=1))
    return diff


if __name__ == '__main__':
    main()
