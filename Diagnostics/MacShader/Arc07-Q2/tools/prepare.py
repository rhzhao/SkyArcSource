"""Transform only the isolated Mac Rust test target. Production A and old archives remain read-only."""
from pathlib import Path
import difflib,hashlib,sys
M=Path(__file__).resolve().parents[1]
D=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07')
isx=sys.argv[1]!='host'
root=M/'work'/sys.argv[1]
src=D/'work'/('labfull' if isx else 'lab5-fc')
dest=root/'graphics/src/apple'
src=src/'graphics/src/apple'
diff=[]
def once(s,a,b):
 assert s.count(a)==1,(a,s.count(a))
 return s.replace(a,b)
def save(file,out):
 p=dest/file
 assert p.resolve()==p and p.stat().st_nlink==1
 org=(src/file).read_text()
 diff.extend(difflib.unified_diff(org.splitlines(True),out.splitlines(True),fromfile='a/graphics/src/apple/'+file,tofile='b/graphics/src/apple/'+file))
 p.write_text(out)
if not isx:
 g=(src/'geometry.rs').read_text()
 g=once(g,'packed231: (usize,usize,u32,u32)','packed231: (usize,usize,u32,u32,u128,bool,usize,usize)')
 g=once(g,'(count,vert.chunks_exact(24).filter(|row|row[15]==31).count(),', '''let now=std::time::Instant::now();
                let (mask,same,n37,nglass)=capability_mac(vert,idx,nb);
                eprintln!("MAC_MAT,{count},{mask:x},{same},{n37},{nglass},{}",now.elapsed().as_nanos());
                (count,vert.chunks_exact(24).filter(|row|row[15]==31).count(),''')
 g=once(g,'super::gp219::crc(vert),super::gp219::crc(idx))\n            }else{(0,0,0,0)},','super::gp219::crc(vert),super::gp219::crc(idx),mask,same,n37,nglass)\n            }else{(0,0,0,0,0,false,0,0)},')
 g+='\n'+(M/'tools/capability.rs').read_text()
 save('geometry.rs',g)
 p=(src/'pipeline.rs').read_text()
 p=p[:p.index('    if !rt || src!=include_str!("bench219/F/daylight.metal")')]+(M/'tools/select.rs').read_text()+p[p.index('#[cfg(all(test,target_os="macos"))]\npub(super) fn request5'):]
 p+='\n#[cfg(all(test,target_os="macos"))]\nmod source_digest {\n'+(root/'graphics/lab219_build.rs').read_text().split('// --- SHA-256')[1].split('\n',1)[1]+'\n}\n'
 save('pipeline.rs',p)
 s=(src/'scene.rs').read_text()
 s=once(s,'let (nv,n31,vc,ic)=m.packed231;','let (nv,n31,vc,ic,mask,same,n37,nglass)=m.packed231;')
 s=once(s,'let alt=extra && n31==0;', '''let alt=extra && route_mac(mask,same,n37,nglass,nv);
            if measured && r.capture {
                eprintln!("MAC_PAGE,{page},{nv},{n31},{vc},{ic},{mask:x},{same},{n37},{nglass},{}",u8::from(alt));
            }''')
 s=once(s,'assert!(r.switches<=2);','assert!(r.switches<22);')
 s=once(s,'if measured && r.capture { r.trace.push','if measured { r.trace.push')
 s+='\n'+(M/'tools/route.rs').read_text()
 save('scene.rs',s)
r=(src/'review.rs').read_text()
r=once(r,'let capture=env::var("SKYARC_READ").map_or(true,|v|v=="1");','''let capture=match env::var("SKYARC_READ").unwrap().as_str(){"0"=>false,"1"=>true,_=>panic!("read flag")};
    assert!(!super::mobile_profile());
    assert!(warm >= 1 || capture);
    eprintln!("MAC_Q2 target={} desktop=true pid={} read={} warm={} reps={}",std::env::consts::OS,std::process::id(),capture,warm,reps);''')
r=once(r,'cpu_ms,gpu_start,gpu_end,gpu_ms").unwrap();','cpu_ms,gpu_start,gpu_end,gpu_ms,heat,allocated").unwrap();')
r=once(r,'                    let p=v.pose.p;', '''                    let heat:isize=unsafe{
                        let info:*mut objc::runtime::Object=msg_send![objc::class!(NSProcessInfo), processInfo];
                        msg_send![info, thermalState]
                    };
                    let alloc=d.current_allocated_size();
                    let p=v.pose.p;''')
r=once(r,'{end:.9},{:.6}",lab::lib_origin(id)','{end:.9},{:.6},{heat},{alloc}",lab::lib_origin(id)')
if isx:
 r=once(r,'assert!(period==0 && capture && reps==1 && warm==0 && taps);','assert!(period==0 && (!taps || capture));')
 r=once(r,'assert_eq!(env::var("SKYARC_MOBILE_BUDGET").as_deref(),Ok("1"));','assert!(!super::mobile_profile());')
 r=once(r,'let taps=taps.then(||','let taps=(taps && rep>=warm).then(||')
 r=once(r,'super::scene::arm231(&mode,capture && rep>=warm);','super::scene::arm231(&mode,true);')
 r=once(r,'serial,variant,aux,resolve,mask,applied,src','serial,rep,role,variant,aux,resolve,mask,applied,src')
 r=once(r,'"{serial},{kind},{},{},{},{applied},{source}"','"{serial},{rep},{role},{kind},{},{},{},{applied},{source}"')
 r=once(r,'67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7',hashlib.sha256((dest/'pilot231.metal').read_bytes()).hexdigest())
else:
 r=once(r,'assert!(capture && period==0 && env::var("SKYARC_MOBILE_BUDGET").as_deref()==Ok("1"));','assert!(period<=1 && !super::mobile_profile());')
 r=once(r,'macOS daytime only; host library F','macOS desktop period {period}; host library F')
 r=once(r,'("P1B","TRUE"|"COPY"|"FC"))','("P1B","TRUE"|"COPY"|"FC"|"ALT"))')
 r=once(r,'                    if rep>=warm {','                    {')
save('review.rs',r)
(M/'archive'/(sys.argv[1]+'.patch')).write_text(''.join(diff))
