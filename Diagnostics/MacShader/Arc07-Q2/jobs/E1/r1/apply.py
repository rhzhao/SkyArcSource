"""E1/r1: exact patch for one fresh copy of M/work/host.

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
    'geometry.rs': '6981198487155ec989a722126af3db2b4615ba06f37516bcdad72610f9d53928',
    'pipeline.rs': '09bfd85248a3984e864ac210908cba144b8b75ddbd7f301d308af84b6a033b80',
    'scene.rs': '72e97489b663dee83be9371108699ad01d41851935a75b36954c3ff48e7336d8',
    'review.rs': 'c7acafea188417bcfb53de6d6561ff54444711b55090b3e1515cf68b369691e3',
}
# B's selector is copied byte for byte. Its own ten tests run with ours.
SELECT = (M / 'jobs/B/r1/route.rs', 'e23f2a431f2c0e522d3386d0127e67491d80d3c4139aac4245a3a65c8de47a00')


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
    ('#[path = "v219.rs"]\npub(super) mod v219;\n',
     '#[path = "v219.rs"]\npub(super) mod v219;\n' + CFG + '#[path = "mac_clean.rs"]\npub(super) mod mac_clean;\n'),
    ('    pub(super) packed231: (usize,usize,u32,u32,u128,bool,usize,usize),\n',
     '''    pub(super) packed231: (usize,usize,u32,u32,u128,bool,usize,usize),
    /// B/r1 choice for exactly this upload. None unless MAC_RULE=cleanfb.
    #[cfg(all(test,target_os="macos"))]
    pub(super) clean231: Option<mac_clean::Choice>,
'''),
    ('            }else{(0,0,0,0,0,false,0,0)},\n',
     '''            }else{(0,0,0,0,0,false,0,0)},
            #[cfg(all(test,target_os="macos"))]
            clean231: (facade && mac_clean::requested()).then(|| {
                // The same immutable bytes, whose lengths packed231 just checked.
                let nb=if index_type==MTLIndexType::UInt16 {2}else{4};
                let vert=unsafe {std::slice::from_raw_parts(v.contents().cast::<u8>(),count*24)};
                let idx=unsafe {std::slice::from_raw_parts(i.contents().cast::<u8>(),nb*m.indices.len())};
                let choice=mac_clean::choose(vert,idx,nb);
                let (label,ns)=mac_clean::Choice::label(Some(choice));
                eprintln!("MAC_CLEAN,{count},{},{label},{ns}",m.indices.len());
                choice
            }),
'''),
    ('        self.cuts219 = None;\n        self.witness219 = None;\n',
     '''        self.cuts219 = None;
        self.witness219 = None;
        // Material routes describe the old bytes. Only F stays valid.
        #[cfg(all(test,target_os="macos"))]
        {
            self.packed231.4 = 0;
            self.packed231.5 = false;
            self.clean231 = None;
        }
'''),
]

PIPELINE = [
    ('use metal::*;\npub(super) const COLOR',
     'use metal::*;\n' + CFG + '#[path = "mac_multi.rs"]\npub(super) mod mac_multi;\npub(super) const COLOR'),
    ('    pub(super) option231: Option<Extra231>,\n',
     '    pub(super) option231: Option<Extra231>,\n    #[cfg(all(test,target_os="macos"))]\n'
     '    pub(super) multi231: Option<Multi231>,\n'),
    ('            option231: extra231(d,&shader,src,rt)?,\n',
     '            option231: extra231(d,&shader,src,rt)?,\n            #[cfg(all(test,target_os="macos"))]\n'
     '            multi231: multi231(d,&shader,src,rt)?,\n'),
    ('    if src!=base_src {return Ok(None)}\n    let path=std::env::var("MAC_SOURCE").unwrap();\n',
     '    if src!=base_src {return Ok(None)}\n    if var_os("MAC_MULTI").is_some() {return Ok(None)} // see multi231\n'
     '    let path=std::env::var("MAC_SOURCE").unwrap();\n'),
    (CFG + 'pub(super) fn request5(',
     CFG + '''#[derive(Clone)]
pub(super) struct Multi231 {
    pub profile: u8,
    pub text: &'static str,
    pub digest: &'static str,
    pub rules: Vec<mac_multi::Rule>,
    /// One main-view facade PSO per rule, in the same order.
    pub pipes: Vec<Pipe>,
}
/// Up to three exclusive libraries. The vertex function always comes from the
/// frozen F library, like the single alternative. Any defect stops the test.
#[cfg(all(test,target_os="macos"))]
fn multi231(d:&DeviceRef,base:&LibraryRef,src:&str,rt:bool)->Result<Option<Multi231>,String>{
    use std::env::var_os;
    let Some(path)=var_os("MAC_MULTI") else{return Ok(None)};
    let Some((mode,choice))=request5(var_os("SKYARC_LAB_GATE"), var_os("SKYARC_CONTROL"))? else{return Ok(None)};
    if !rt || mode=="F" {return Ok(None)}
    let (base_src,profile)=match std::env::var("SKYARC_PERIOD").unwrap().as_str(){
      "0"=>(include_str!("bench219/F/daylight.metal"),2u8),
      "1"=>(include_str!("bench219/F/clear_dusk.metal"),3u8),
      _=>panic!("bad period")
    };
    if src!=base_src {return Ok(None)}
    assert_eq!(choice,"ALT","MAC_MULTI needs SKYARC_CONTROL=ALT");
    for key in mac_multi::SINGLE {assert!(var_os(key).is_none(),"{key} must be unset with MAC_MULTI");}
    let path=path.into_string().expect("MAC_MULTI is not UTF-8");
    let plan=mac_multi::open(&path,source_digest::sha256_hex).unwrap_or_else(|e|panic!("MAC_MULTI: {e}"));
    let libraries:Vec<Library>=plan.libraries.iter().enumerate().map(|(i,text)|
        d.new_library_with_source(text,&CompileOptions::new())
            .unwrap_or_else(|e|panic!("MAC_MULTI library {i}: {e}"))).collect();
    let mut pipes=Vec::with_capacity(plan.rules.len());
    for (i,r) in plan.rules.iter().enumerate(){
        let begin=std::time::Instant::now();
        pipes.push(make231(&libraries[r.library],None,d,base,"facade_vs",mac_multi::ENTRY,false,false)
            .unwrap_or_else(|e|panic!("MAC_MULTI {}: {e}",r.name)));
        eprintln!("MAC_MULTI_LINK,{},{},{profile},{},{},{:x},{:x},{}",i+1,r.name,r.sha,r.library,r.allow,r.any,begin.elapsed().as_micros());
    }
    for (a,b) in mac_multi::overlaps(&plan.rules){eprintln!("MAC_MULTI_OVERLAP,{a},{b},shared pages use F");}
    Ok(Some(Multi231{profile,text:plan.text,digest:plan.digest,rules:plan.rules,pipes}))
}

''' + CFG + 'pub(super) fn request5('),
]

SCENE = [
    ("    pub source: &'static str,\n    pub profile: u8,\n}\n",
     "    pub source: &'static str,\n    pub profile: u8,\n    /// Exact MAC_MULTI text, empty for F and the single alternative.\n"
     "    pub plan: &'static str,\n    pub rows: Vec<super::pipeline::mac_multi::Row>,\n}\n"),
    ('trace:Vec::with_capacity(1024),source:"",profile:0});',
     'trace:Vec::with_capacity(1024),source:"",profile:0,plan:"",rows:Vec::with_capacity(22)});'),
    ('        assert_eq!(extra,pipes.option231.is_some());\n',
     '''        let multi=pipes.multi231.as_ref();
        assert!(multi.is_none() || pipes.option231.is_none());
        assert_eq!(extra,pipes.option231.is_some() || multi.is_some());
        if let Some(p)=multi {
            r.source=p.digest;r.profile=p.profile;r.plan=p.text;
        }
'''),
    ('        let mut last_draw:Option<bool>=None;\n',
     '        let mut last_draw:Option<bool>=None;\n        // Slot changes, including one dedicated library to another.\n'
     '        let (mut bound,mut drawn)=(None::<u8>,None::<u8>);\n'),
    ('            let alt=extra && route_mac(mask,same,n37,nglass,nv);\n',
     '''            use super::{geometry::mac_clean::Choice,pipeline::mac_multi::{pick,Row}};
            let (slot,reason)=match multi {
                Some(p)=>pick(&p.rules,mask,same),
                None if !extra=>(0,"base"),
                None if route_mac(mask,same,n37,nglass,nv,Choice::takes(m.clean231))=>(1,"single"),
                None=>(0,"rule"),
            };
            let alt=slot!=0;
'''),
    ('            let chosen=if alt {&pipes.option231.as_ref().unwrap().3} else {&pipes.facade};\n',
     '''            let (chosen,name,digest)=match (slot,multi) {
                (0,_)=>(&pipes.facade,"F",""),
                (n,Some(p))=>{let n=usize::from(n)-1;(&p.pipes[n],p.rules[n].name,p.rules[n].sha)},
                (_,None)=>{let o=pipes.option231.as_ref().unwrap();(&o.3,"single",o.2)},
            };
'''),
    ('            let split=false;\n', '            let split=false;\n            let (mut draws,mut indices)=(0usize,0u64);\n'),
    ('                m.draw(e,ix.clone());\n                r.draw5(&mut last_draw,alt);\n',
     '                m.draw(e,ix.clone());\n                draws+=1;indices+=ix.len() as u64;\n                r.draw5(&mut last_draw,alt);\n'),
    ('                } else {ix.end=t.far.end;}\n            }\n            emit(ix);\n',
     '''                } else {ix.end=t.far.end;}
            }
            emit(ix);
            let bind_switch=bound.replace(slot).is_some_and(|s|s!=slot);
            let draw_switch=draws>0 && drawn.replace(slot).is_some_and(|s|s!=slot);
            if measured {
                let (clean,clean_ns)=Choice::label(m.clean231);
                r.rows.push(Row{page,slot,name,digest,reason,mask,uniform:same,draws,indices,bind_switch,draw_switch,clean,clean_ns});
            }
'''),
    ('self.source=""; self.trace.clear();\n', 'self.source=""; self.trace.clear();\n        self.plan=""; self.rows.clear();\n'),
    ('fn route_mac(mask:u128,same:bool,n37:usize,glass:usize,nv:usize)->bool {',
     'fn route_mac(mask:u128,same:bool,n37:usize,glass:usize,nv:usize,clean:bool)->bool {'),
    ('"noglass"=>glass==0,\n', '"noglass"=>glass==0,"cleanfb"=>clean,\n'),
]

REVIEW = [
    ('control,facade_binds").unwrap();\n',
     '''control,facade_binds").unwrap();
    let mut multi=std::io::BufWriter::new(fs::File::create(dir.join("multi.csv")).unwrap());
    writeln!(multi,"serial,rep,page,slot,name,digest,mask,draws,indices,role,reason,uniform,bind_switch,draw_switch,clean,clean_ns").unwrap();
'''),
    ('                    for (page,lo,hi,bytes,alt) in state.trace{\n',
     '''                    // Per page: the bound library agrees with every recorded draw.
                    assert_eq!(state.rows.len(),22);
                    for r in &state.rows {
                        let mine=state.trace.iter().filter(|t|t.0==r.page);
                        assert!(mine.clone().all(|t|t.4==(r.slot!=0)));
                        assert_eq!(mine.count(),r.draws);
                    }
                    if state.plan.is_empty() {
                        assert_eq!(state.rows.iter().filter(|r|r.bind_switch).count(),state.switches);
                        assert_eq!(state.rows.iter().filter(|r|r.draw_switch).count(),state.drawn_switches);
                    } else if !dir.join("multi-plan.tsv").exists() {
                        fs::write(dir.join("multi-plan.tsv"),state.plan).unwrap();
                    }
                    for r in &state.rows {
                        let digest=if r.slot==0 {lab::lib_sha(id)} else {r.digest};
                        writeln!(multi,"{serial},{rep},{},{},{},{digest},{:x},{},{},{role},{},{},{},{},{},{}",r.page,r.slot,r.name,r.mask,r.draws,r.indices,
                            r.reason,u8::from(r.uniform),u8::from(r.bind_switch),u8::from(r.draw_switch),r.clean,r.clean_ns).unwrap();
                    }
                    for (page,lo,hi,bytes,alt) in state.trace{
'''),
]


def main():
    args = sys.argv[1:]
    check = args[1:] == ['--check']
    if not args or len(args) > 1 and not check:
        raise SystemExit(__doc__)
    root = Path(args[0]).absolute()
    if root.resolve() == (M / 'work/host').resolve() and not check:
        raise SystemExit('refusing to edit M/work/host, copy it first')
    dest = root / SUB
    before, after = {}, {}
    for name, want in INPUT.items():
        p = dest / name
        if p.resolve() != p or not p.is_file() or p.stat().st_nlink != 1:
            raise SystemExit(f'{p}: not a private regular file')
        raw = p.read_bytes()
        if sha(raw) != want:
            raise SystemExit(f'{name}: sha256 {sha(raw)}, expected {want}. Use a fresh copy of work/host')
        before[name] = raw.decode()
    for name, pairs in [('geometry.rs', GEOMETRY), ('pipeline.rs', PIPELINE), ('scene.rs', SCENE), ('review.rs', REVIEW)]:
        after[name] = edit(name, before[name], pairs)
    selector = SELECT[0].read_bytes()
    if sha(selector) != SELECT[1]:
        raise SystemExit('jobs/B/r1/route.rs changed')
    after['mac_b_route.rs'] = selector.decode()
    for name in ('mac_multi.rs', 'mac_clean.rs'):
        after[name] = (HERE / 'src' / name).read_text()
    for name in after:
        if name not in before and ((dest / name).exists() or (dest / name).is_symlink()):
            raise SystemExit(f'{name} already exists')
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
