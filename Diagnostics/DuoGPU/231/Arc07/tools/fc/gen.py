from pathlib import Path
import hashlib,difflib
D=Path(__file__).resolve().parents[2]
assert __debug__
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
root='graphics/src/apple'
L=D/'work/labmac'/root
T=D/'work/labfc'/root
m={'COPY':'c7936985311d93a2e7b0225182dc19ceb8e8a92fd40e2dd53787f05858368120','TRUE':'cf33e9040ab6cea00651b1dd6be87f52008e363b8b34e84679cd2173ce4543ac','FC':'914437cd3538e7bb5aee2cc26c630b0fbe52f625ae43b7a99eaebb14aa9f671b'}
base=L/'bench219/F/daylight.metal'
assert h(base)=='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
opts=''
for tag,dig in m.items():
 p=D/f'jobs/B2/constants/out/daylight-{tag}.metal'
 assert h(p)==dig
 opts+=f'        "{tag}"=>(include_str!("{p}"),"{dig}"),\n'
def change(t,a,b):
 assert t.count(a)==1,a
 return t.replace(a,b)
dif=[]
def save(f,t):
 old=(L/f).read_text()
 assert old==(T/f).read_text()
 (T/f).write_text(t)
 dif.extend(difflib.unified_diff(old.splitlines(True),t.splitlines(True),'a/'+root+'/'+f,'b/'+root+'/'+f))
f='pipeline.rs'
t=(L/f).read_text()
t=t[:t.index('    if !rt {return Ok(None)}',t.index('fn extra231('))]+'''    let mode=std::env::var("SKYARC_LAB_GATE").unwrap_or_default();
    if !rt || src!=include_str!("bench219/F/daylight.metal") || mode=="F" {return Ok(None)}
    assert_eq!(mode,"P1B");
    let choice=std::env::var("SKYARC_CONTROL").unwrap();
    let (text,hex)=match choice.as_str(){
'''+opts+'''        _=>panic!("unexpected route")
    };
    let fc=choice=="FC";
    let keeper=fc.then(||{
        let values=FunctionConstantValues::new();
        let keep=true;
        values.set_constant_value_at_index((&keep as *const bool).cast(), MTLDataType::Bool,231);
        values
    });
    let name="n01_facade_fs";
    let ps=make231(&lib_new231(d,text)?,keeper,d,base,"facade_vs",name,false,false)?;
    eprintln!("LAB_LINK,{mode},2,{hex},{name},{choice},{}",if fc {"231:bool:true"}else{"none"});
    Ok(Some(("NEUTRAL",2,hex,ps)))
}
'''.replace('    let ps=make231(&lib_new231(d,text)?,','    let lib=d.new_library_with_source(text,&CompileOptions::new())?;\n    let ps=make231(&lib,')
save(f,t)
f='geometry.rs';t=(L/f).read_text()
t=change(t,'    pub facade: bool,','    pub facade: bool,\n    #[cfg(all(test,target_os="macos"))]\n    pub(super) packed231: (usize,usize,u32,u32),')
t=change(t,'            gp219_input,\n            gp219_packed:', '''            #[cfg(all(test,target_os="macos"))]
            packed231: if facade {
                // Read the immutable initialized upload, including its actual packed index width.
                let nb=if index_type==MTLIndexType::UInt16 {2}else{4};
                assert_eq!(v.length() as usize,24*count);
                assert!(count>0 && !m.indices.is_empty());
                assert_eq!(i.length() as usize,nb*m.indices.len());
                assert!(!v.contents().is_null() && !i.contents().is_null());
                let vert=unsafe { std::slice::from_raw_parts(v.contents().cast::<u8>(),count*24) };
                let idx=unsafe {std::slice::from_raw_parts(i.contents().cast::<u8>(),nb*m.indices.len())};
                (count,vert.chunks_exact(24).filter(|row|row[15]==31).count(),
                    super::gp219::crc(vert),super::gp219::crc(idx))
            }else{(0,0,0,0)},
            gp219_input,
            gp219_packed:''')
save(f,t)
f='scene.rs';t=(L/f).read_text()
t=change(t,'matches!(mode,"F"|"TILE"|"HLP"|"P1A"|"P1B")','matches!(mode,"F"|"P1B")')
t=change(t,'matches!(r.mode.as_str(),"HLP"|"P1A"|"P1B")','r.mode=="P1B"')
t=change(t,'if r.mode=="HLP" {"HLP"} else {"FC"}','"NEUTRAL"')
a=t.index('            let alt=match r.mode.as_str()'); b=t.index('            r.pages+=',a)
t=t[:a]+'''            let (nv,n31,vc,ic)=m.packed231;
            assert!(nv>0);
            let alt=extra && n31==0;
            if measured && r.capture {
                eprintln!("LAB_ROUTE,{page},{nv},{n31},{vc},{ic},{},{},{}",m.len,m.main_index_bytes219(),u8::from(alt));
            }
'''+t[b:]
t=change(t,'let split=r.mode=="TILE";','let split=false;')
save(f,t)
(D/'tools/fc/route.diff').write_text(''.join(dif))
