from pathlib import Path
import difflib,hashlib
if not __debug__: raise RuntimeError
P=Path(__file__).resolve().parent
D=P.parents[1]
L=D/'work/labtap/graphics/src/apple'
T=D/'work/labfull/graphics/src/apple'
assert T.resolve()==T and L.resolve()==L and L!=T
diff=''
def one(s,old,new):
    assert old in s and s.count(old)==1,old
    return s.replace(old,new)
def write(f,s):
    global diff
    old=(L/f).read_text() if (L/f).is_file() else ''
    p=T/f
    assert p.resolve()==p and (not p.exists() or p.stat().st_nlink==1 and (not old or not p.samefile(L/f)))
    diff+=''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),fromfile='a/graphics/src/apple/'+f,tofile='b/graphics/src/apple/'+f))
    p.write_text(s)
ms=(D/'jobs/X2/out/x2_daylight.metal').read_text()
assert hashlib.sha256(ms.encode()).hexdigest()=='67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7'
assert ms.startswith((L/'bench219/F/daylight.metal').read_text())
write('pilot231.metal',ms)
write('pipeline.rs',(L/'pipeline.rs').read_text()+'\n'+(P/'program.rs').read_text())
s=(L/'scene.rs').read_text()
cfg='#[cfg(all(test,target_os="macos"))]'
s=one(s,'pub(super) struct Targets {','pub(super) struct Targets {\n    '+cfg+'\n    xfull: Option<XFull231>,')
s=one(s,'            gp219: super::gp219::Targets::new(d, size)?,','            '+cfg+'\n            xfull:None,\n            gp219: super::gp219::Targets::new(d, size)?,')
s=one(s,'        let e = pass("Survey and flight", Some(&t.image), Some(&t.depth));','''        let ordinary_pipes=pipes;
        let x=t.xfull.as_ref().filter(|_|measured);
        if let Some(x)=x{
            assert!(self.daylight.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)));
            assert!(!map && !v.map && !v.preview && !quad && !arc49 && v.camera==0 && v.period==0 && v.quality==1 && v.rays && !night && !cabin && hardware.is_some());
            assert!(!self.v3_active && t.gp219.is_none() && self.rt.is_some());
            assert_eq!(super::lab218::arm(),super::lab218::Arm::F);
            x.count.set(x.count.get()+1);
        }
        let pipes=x.map_or(pipes,|x|&x.programs);
        let aux=x.filter(|x|x.aux.is_some());
        let e = if let Some(a)=aux {a.encoder(cmd,t)}else{pass("Survey and flight", Some(&t.image), Some(&t.depth))};''')
s=one(s,'        e.set_depth_stencil_state(&self.opaque);\n        let aircraft','''        if let Some(a)=aux{
            e.set_depth_stencil_state(&a.write);e.set_stencil_reference_value(0);
        }else{e.set_depth_stencil_state(&self.opaque);}
        let aircraft''')
s=one(s,'            let routed=lab231(&self.city, e, pipes, town,','            let routed=lab231(&self.city, e, pipes, town, aux.map(|a|u32::from(a.state!="N")),')
s=one(s,'fn lab231(city:&[Geometry], e:&Encoder, pipes:&Programs, town:&RenderPipelineStateRef,','fn lab231(city:&[Geometry], e:&Encoder, pipes:&Programs, town:&RenderPipelineStateRef, mark:Option<u32>,')
s=one(s,'            let alt=match r.mode.as_str() {','            if page==1 {if let Some(m)=mark {e.set_stencil_reference_value(m);}}\n            let alt=match r.mode.as_str() {')
s=one(s,'        // V219 city end\n        let traffic = if map {','''        // V219 city end
        if aux.is_some(){e.set_stencil_reference_value(0);}
        let traffic = if map {''')
s=one(s,'        e.set_depth_stencil_state(&self.alpha);\n        triangle(e, &pipes.sky, 3);','''        if let Some(a)=aux{
            if let Some(resolve)=&a.resolve {
                e.set_depth_stencil_state(&a.read);
                e.set_stencil_reference_value(1);
                triangle(e,resolve,3);
            }
            e.set_stencil_reference_value(0);
        }
        e.set_depth_stencil_state(&self.alpha);
        triangle(e, &pipes.sky, 3);''')
s=one(s,'        let e = pass("Edge AA and grade", Some(&t.color), None);','        let pipes=ordinary_pipes;\n        let e = pass("Edge AA and grade", Some(&t.color), None);')
s+='\n'+(P/'main.rs').read_text()
write('scene.rs',s)
r=(L/'review.rs').read_text()
r=one(r,'    assert!(period==0 && capture && reps==1 && warm==0);','''    assert!(period==0 && capture && reps==1 && warm==0 && taps);
    let kind=env::var("SKYARC_XFULL").expect("explicit diagnostic required");
    assert!(matches!(kind.as_str(),"F"|"B"|"C"|"D"|"N"));
    assert_eq!(env::var("SKYARC_MOBILE_BUDGET").as_deref(),Ok("1"));
    let mut actual=fs::File::create(dir.join("switch.csv")).unwrap();
    writeln!(actual,"serial,variant,aux,resolve,mask,applied,src").unwrap();''')
r=one(r,'let mode=env::var("SKYARC_LAB_GATE").unwrap_or_else(|_|String::from("F"));','let mode=env::var("SKYARC_LAB_GATE").unwrap();assert_eq!(mode,"F");')
r=one(r,'        let targets=Targets::new(&d,[1536,1081]).unwrap();','''        let mut targets=Targets::new(&d,[1536,1081]).unwrap();
        targets.setup_full(&d,&s,&kind);
        let mut count=0u32;''')
r=one(r,'                    let state=super::scene::retire231();','''                    let state=super::scene::retire231();
                    let applied=targets.full_evidence(&kind);
                    if kind!="F"{count+=1;} assert_eq!(applied,count);
                    let source=if kind=="F"{lab::lib_sha(id)}else{"67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7"};
                    writeln!(actual,"{serial},{kind},{},{},{},{applied},{source}",matches!(kind.as_str(),"C"|"D"|"N"),matches!(kind.as_str(),"D"|"N"),matches!(kind.as_str(),"C"|"D")).unwrap();''')
write('review.rs',r)
(P/'patch.diff').write_text(diff)
print(hashlib.sha256(diff.encode()).hexdigest())
