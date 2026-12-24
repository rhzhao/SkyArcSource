from pathlib import Path
import hashlib,difflib
if not __debug__:raise RuntimeError
P=Path(__file__).resolve().parent;D=P.parents[1]
A=D/'work/labinputs/graphics/src/apple';B=D/'work/labw2/graphics/src/apple'
assert A.resolve()==A and B.resolve()==B
patch=[]
def one(t,x,y):
 assert t.count(x)==1,(x,t.count(x))
 return t.replace(x,y,1)
def write(f,t):
 a=A/f;p=B/f
 b=a.read_text()if a.is_file()else''
 assert p.resolve()==p and (not p.exists()or(p.stat().st_nlink==1 and (not a.exists() or not p.samefile(a))and p.read_text()in(b,t)))
 patch.extend(difflib.unified_diff(b.splitlines(True),t.splitlines(True),fromfile=('a/graphics/src/apple/'+f if b else'/dev/null'),tofile='b/graphics/src/apple/'+f))
 p.write_text(t)
ms=(P/'witness.metal').read_bytes()
h=hashlib.sha256(ms).hexdigest()
assert h=='416d9094273ccb24aaeee73feb69a2784395daf49591ce83b0a522adc4239cd7'
write('witness.metal',ms.decode())
prog=(D/'tools/xfull/program.rs').read_text()
assert hashlib.sha256(prog.encode()).hexdigest()=='1cc7ce9d39e0132fe1d216ecadf5b317ee021deab9401b527fc8dbed8c3f6d9f'
prog=prog[:prog.index('    pub(super) fn xfull231')]+r'''    pub(super) fn witness(&self,d:&DeviceRef,kind:&str)->Result<Self,String>{
        assert!(matches!(kind,"C"|"W"));
        assert!(self.option231.is_none() && self.gp219.is_none());
        let src=include_str!("witness.metal");
        assert!(src.starts_with(include_str!("bench219/F/daylight.metal")));
        let shader=d.new_library_with_source(src,&CompileOptions::new())?;
        let makep=|vs:&str,base:&str,alpha:bool,opaque:bool|->Result<Pipe,String>{
            let name=if opaque{
                if base=="facade_fs"{format!("w_facade_{kind}")}else{format!("w_{base}")}
            }else{base.to_string()};
''' +prog[prog.index('            let fs=name.as_str();'):]
prog=prog[:prog.index('            if decorate {')]+'''            let large=MTLPixelFormat::RGBA32Uint;
            for (i,fmt) in [large,large,large,MTLPixelFormat::RG32Uint,MTLPixelFormat::R32Uint].into_iter().enumerate(){
                let slot=desc.color_attachments().object_at(1+i as u64).unwrap();
                slot.set_pixel_format(fmt);
                if !opaque {slot.set_write_mask(MTLColorWriteMask::None);}
            }
            desc.set_depth_attachment_pixel_format(DEPTH);
''' +prog[prog.index('            d.new_render_pipeline_state(&desc)'):]
prog=prog.split('        let extra=if resolve')[0]+'        Ok(p)\n    }\n}\n'
prog=prog.replace('xfull-{kind}','probe-{kind}').replace('if vs!="x2_screen"{desc.set_vertex_descriptor(descriptors(vs));}','desc.set_vertex_descriptor(descriptors(vs));')
write('pipeline.rs',(A/'pipeline.rs').read_text()+'\n'+prog)
s=(A/'scene.rs').read_text()
s=one(s,'pub(super) struct Targets {','pub(super) struct Targets {\n    witness:Option<Witness231>,')
s=one(s,'            gp219: super::gp219::Targets::new(d, size)?,','            witness:None,\n            gp219: super::gp219::Targets::new(d, size)?,')
s=one(s,'        let e = pass("Survey and flight", Some(&t.image), Some(&t.depth));','''        let base231=pipes;
        let witness=t.witness.as_ref().filter(|_|measured);
        if let Some(w)=witness{
            assert!(self.daylight.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)));
            assert!(!map && !v.map && !v.preview && !quad && !arc49 && v.camera==0 && v.period==0 && v.quality==1 && v.rays && !night && !clear);
            assert!(!self.v3_active && t.gp219.is_none() && self.rt.is_some() && super::review::store231());
            assert_eq!(super::lab218::arm(),super::lab218::Arm::F);
            w.count.set(w.count.get()+1);
        }
        let pipes=witness.map_or(pipes,|x|&x.pipes);
        let e=if let Some(a)=witness{a.encoder(cmd,t)}else{pass("Survey and flight",Some(&t.image),Some(&t.depth))};''')
s=one(s,'        let e = pass("Edge AA and grade", Some(&t.color), None);','        let pipes=base231;\n        let e = pass("Edge AA and grade", Some(&t.color), None);')
s=one(s,'            let routed=lab231(&self.city, e, pipes, town,','            let routed=lab231(&self.city, e, pipes, town,witness.is_some(),')
s=one(s,'fn lab231(city:&[Geometry], e:&Encoder, pipes:&Programs, town:&RenderPipelineStateRef,','fn lab231(city:&[Geometry], e:&Encoder, pipes:&Programs, town:&RenderPipelineStateRef,witness:bool,')
s=one(s,'                m.draw(e,ix.clone());','''                if witness {
                    assert!(measured && !alt && page>0 && page<=22 && ix.start%3==0 && ix.end%3==0 && ix.start<ix.end && ix.end/3 <= (1<<19));
                    let base=[page as u32,ix.start/3];
                    e.set_fragment_bytes(13,8,base.as_ptr().cast());
                }
                m.draw(e,ix.clone());''')
s=one(s,'        if shock{rows.push(("shock",t.shock.as_ref().unwrap()));}', '''        assert!(!shock);
        if let Some(w)=&t.witness{
            for (name,texture) in ["a","b","c","d","e"].into_iter().zip(w.aux.iter()){rows.push((name,texture));}
        }''')
write('scene.rs',s+'\n'+(P/'main.rs').read_text())
r=(A/'review.rs').read_text()
r=one(r,'    assert!(period==0 && capture && reps<=4 && warm==0 && taps);',r'''    assert!(period==0 && capture && reps<=4 && warm==0 && taps && store231());
    let kind=env::var("SKYARC_WITNESS").expect("explicit control");
    assert!(matches!(kind.as_str(),"F"|"C"|"W"));
    assert_eq!(env::var("SKYARC_MOBILE_BUDGET").as_deref(),Ok("1"));
    let mut wit=fs::File::create(dir.join("witness.csv")).unwrap();
    writeln!(wit,"serial,rep,kind,applied,source,fragment").unwrap();''')
r=one(r,'let mode=env::var("SKYARC_LAB_GATE").unwrap_or_else(|_|String::from("F"));','let mode=env::var("SKYARC_LAB_GATE").unwrap();assert_eq!(mode,"F");')
r=one(r,'        let targets=Targets::new(&d,[1536,1081]).unwrap();','''        let mut targets=Targets::new(&d,[1536,1081]).unwrap();
        targets.open_witness(&d,&s,&kind);
        let mut count=0u32;''')
r=one(r,'                    let id=s.experiment218.library;','''                    let id=s.experiment218.library;
                    if kind!="F"{count+=1;}
                    let num=targets.witness_index(&kind);
                    let source=if kind=="F"{lab::lib_sha(id).to_owned()}else{bytes231(include_bytes!("witness.metal"))};
                    let name=if kind=="F"{"facade_fs".to_string()}else{format!("w_facade_{kind}")};
                    assert_eq!(num,count);
                    writeln!(wit,"{serial},{rep},{kind},{num},{source},{name}").unwrap();''')
r=one(r,'            MTLPixelFormat::RGBA16Float=>8,','''            MTLPixelFormat::RGBA16Float|MTLPixelFormat::RG32Uint=>8,
            MTLPixelFormat::RGBA32Uint=>16,
            MTLPixelFormat::R32Uint=>4,''')
write('review.rs',r)
(P/'patch.diff').write_text(''.join(patch))
print(h)
