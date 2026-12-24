"""Apply exactly one scoped harness to the dedicated clone. Keep the engine and f231 sealed."""
from pathlib import Path
import hashlib,json,os,sys,difflib,csv
D=Path(__file__).resolve().parents[2];R=D/'tools/metalhost'
B=D.parents[1]/'228/F406/work/f230';L=D/'work/labmac';A=Path('graphics/src/apple')
if not __debug__: raise RuntimeError('no optimized mode')
assert L.resolve()==L and L.is_dir() and not (L/'.git').exists()
def sha(b):return hashlib.sha256(b).hexdigest()
def once(s,a,b):
    assert s.count(a)==1,(s.count(a),a)
    return s.replace(a,b,1)
def source(name):return (B/A/name).read_text()
def put(label,data):
    out=L/A/label
    assert out.resolve()==out and out.stat().st_nlink==1
    orig=source(label)
    prev=orig if label!='review.rs' else orig+'\n'+(R/'test.rs').read_text()
    if out.read_text()!=prev and out.read_text()!=data:
        if label!='scene.rs' or sha(out.read_bytes())!='722d08969a03b843a00264d83d2cb7fe93139050ea6c6f2d7b7cb0e3e75e3e98':raise ValueError(out)
    return out,data,''.join(difflib.unified_diff(orig.splitlines(True),data.splitlines(True),fromfile='a/'+str(A/label),tofile='b/'+str(A/label)))
def pipeline():
    s=source('pipeline.rs')
    helper=s[s.index('fn make219('):s.index('pub(super) fn compose(')]
    helper=once(helper,'fn make219(','#[cfg(all(test,target_os="macos"))]\nfn make231(other:&LibraryRef, fc:Option<FunctionConstantValues>, ')
    helper=once(helper,'lib.get_function(fs, None)?','other.get_function(fs, fc)?')
    bind='''#[cfg(all(test,target_os="macos"))]
type Extra231=(&'static str,u8,&'static str,Pipe);
#[cfg(all(test,target_os="macos"))]
fn extra231(d:&DeviceRef,base:&LibraryRef,src:&str,rt:bool)->Result<Option<Extra231>,String>{
    if !rt {return Ok(None)}
    let mode = std::env::var("SKYARC_LAB_GATE").unwrap_or_default();
    if !matches!(mode.as_str(),"HLP"|"P1A"|"P1B"){return Ok(None)}
    let hlp=mode=="HLP";
    let (text,hex,profile) = match (src,hlp) {
'''
    for i,lib in enumerate(['daylight','clear_dusk']):
        for h in [True,False]:
            p=D/(f'tools/hlp/r1/{lib}-HLP.metal' if h else f'jobs/B2/constants/out/{lib}-FC.metal')
            orig=(B/A/f'bench219/F/{lib}.metal').read_bytes()
            assert orig==(L/A/f'bench219/F/{lib}.metal').read_bytes()==(D/f'tools/hlp/r1/{lib}-F.metal').read_bytes()
            z=p.read_bytes()
            if h: assert z.count(b'simd_is_helper_thread')==1
            else:assert z.startswith(orig.rstrip()) and z.count(b'function_constant(231)')==1
            bind+=f'        (include_str!("bench219/F/{lib}.metal"),{str(h).lower()})=>(include_str!("{p}"),"{sha(z)}",{2+i}),\n'
    bind+='''
        _=>return Ok(None)
    };
    let now=std::time::Instant::now();
    let lib=d.new_library_with_source(text,&CompileOptions::new())?;
    let keeper=(!hlp).then(||{
        let values=FunctionConstantValues::new();
        let keep=true;
        values.set_constant_value_at_index((&keep as *const bool).cast(), MTLDataType::Bool,231);
        values
    });
    let name=if hlp{"facade_fs"}else{"n01_facade_fs"};
    let ps=make231(&lib,keeper,d,base,"facade_vs",name,false,false)?;
    let tag=if hlp{"HLP"}else{"FC"};
    eprintln!("LAB_LINK,{mode},{profile},{hex},{name},{}",now.elapsed().as_micros());
    Ok(Some((tag,profile,hex,ps)))
}
'''
    s=once(s,'    pub gp219: Option<Box<Programs>>,' if '    pub gp219: Option<Box<Programs>>,'in s else '    pub(super) gp219: Option<Box<Programs>>,','    pub(super) gp219: Option<Box<Programs>>,\n    #[cfg(all(test,target_os="macos"))]\n    pub(super) option231: Option<Extra231>,')
    s=once(s,'            gp219: None,','            gp219: None,\n            #[cfg(all(test,target_os="macos"))]\n            option231: extra231(d,&shader,src,rt)?,')
    return put('pipeline.rs',s+'\n'+helper+bind)
def scene():
    s=source('scene.rs')
    key='''        } else {
            for m in &self.city {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
            }
        }
        if v3_tap {'''
    s=once(s,key,'''        } else {
            #[cfg(all(test,target_os="macos"))]
            let routed=lab231(&self.city, e, pipes, town, |t|visible(&clip,t) && range(t,detail),
                !map && !v.map && !v.preview && v.quality==1 && v.rays && !v3_tap && hardware.is_some(), measured);
            #[cfg(not(all(test,target_os="macos")))]
            let routed=false;
            if !routed {
                for m in &self.city {
                    e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                    subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
                }
            }
        }
        if v3_tap {''')
    return put('scene.rs',s+'\n'+(R/'branch.rs').read_text())
def review():
    h=(R/'test.rs').read_text()
    h=once(h,'    let args=vec!', '''    let mode=env::var("SKYARC_LAB_GATE").unwrap_or_else(|_|String::from("F"));
    let mut enc=std::io::BufWriter::new(fs::File::create(dir.join("draws.csv")).unwrap());
    writeln!(enc,"serial,rep,page,first_index,end_index,index_bytes,alternate").unwrap();
    let mut active=fs::File::create(dir.join("routes.csv")).unwrap();
    writeln!(active,"serial,rep,role,mode,library,shader,pages,active_draws,switches").unwrap();
    let args=vec!''')
    h=once(h,'                    let begin=Instant::now();','''                    super::scene::arm231(&mode,capture && rep>=warm);
                    let begin=Instant::now();''')
    h=once(h,'                    let id=s.experiment218.library;','''                    let id=s.experiment218.library;
                    let state=super::scene::retire231();
                    assert_eq!(state.frames,1);
                    if state.profile!=0 {assert_eq!(state.profile,id);}
                    let key=if state.profile==0 {lab::lib_sha(id)} else {state.source};
                    writeln!(active,"{serial},{rep},{role},{mode},{id},{key},{},{},{}",state.pages,state.uses,state.switches).unwrap();
                    for (page,lo,hi,bytes,alt) in state.trace{
                        writeln!(enc,"{serial},{rep},{page},{lo},{hi},{bytes},{}",u8::from(alt)).unwrap();
                    }''')
    return put('review.rs',source('review.rs')+'\n'+h)
out=[pipeline(),scene(),review()]
for path,text,_ in out:
    if path.read_text()!=text:path.write_text(text)
    print(path.name,sha(path.read_bytes()))
p=R/'patch2.diff'
if not p.exists():p.write_text(''.join(x[-1] for x in out))
assert p.read_text()==''.join(x[-1] for x in out)
