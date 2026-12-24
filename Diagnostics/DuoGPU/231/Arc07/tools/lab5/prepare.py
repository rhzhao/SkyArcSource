"""T2. Replayable only against fresh lab4 clones. Native tests exercise the same counters as the encoder."""
from pathlib import Path
import hashlib,difflib,subprocess
if not __debug__: raise RuntimeError('assertions required')
D=Path(__file__).resolve().parents[2]
lock=(D/'analysis/review4.sha256').read_bytes()
assert hashlib.sha256(lock).hexdigest()=='520db97bb0f16016beb56141ff48a706cdb801dab697ada818a4c3a79fceccd4'
pins={s:h for h,s in (l.split('  ',1)for l in lock.decode().splitlines())}
def once(text,a,b):
 assert text.count(a)==1,a
 return text.replace(a,b)
for suffix,gate,sample in [('fc','P1B','r3a-fc'),('glass','GLASS','gl3a-hlp')]:
 orig=D/f'work/lab4-{suffix}';clone=D/f'work/lab5-{suffix}'
 if not clone.exists():subprocess.run(['cp','-cR',str(orig),str(clone)],check=True)
 assert clone.is_dir()and clone.resolve()==clone
 out=[]
 for f in ['pipeline','scene','review']:
  path=f'graphics/src/apple/{f}.rs'; p=orig/path;new=clone/path
  b=p.read_bytes();txt=b.decode()
  assert new.resolve()==new and new.stat().st_nlink==1 and b==new.read_bytes() and hashlib.sha256(b).hexdigest()==pins[str(p.relative_to(D))]
  if f=='pipeline':
   old=txt[txt.index('    let mode=std::env::var("SKYARC_LAB_GATE")'):txt.index('    let (text,hex)=match choice.as_str()')]
   txt=once(txt,old,r'''    use std::env::var_os;
    let Some((mode,choice))=request5(var_os("SKYARC_LAB_GATE"), var_os("SKYARC_CONTROL"))? else{return Ok(None)};
    if !rt || src!=include_str!("bench219/F/daylight.metal") || mode=="F" {return Ok(None)}
''')
   txt+=r'''
#[cfg(all(test,target_os="macos"))]
pub(super) fn request5(m:Option<std::ffi::OsString>,c:Option<std::ffi::OsString>)
    ->Result<Option<(String,String)>,String>{
    if m.is_none() && c.is_none(){return Ok(None)}
    let decode=|s:Option<std::ffi::OsString>|s.and_then(|v|v.into_string().ok()).ok_or("invalid label");
    let mode=decode(m)?; let ctl=decode(c)?;
    if !super::review::valid_pair4(&mode,&ctl){return Err("mismatched control".into())}
    Ok(Some((mode,ctl)))
}
'''
  elif f=='scene':
   txt=once(txt,'    pub pages: usize,','    pub bindings: usize,\n    pub pages: usize,')
   txt=once(txt,'uses:0,switches:0,','uses:0,bindings:0,switches:0,')
   txt=once(txt,'            if prev.is_some_and(|v|v!=alt){r.switches+=1;}\n            prev=Some(alt);\n','')
   txt=once(txt,'            e.set_render_pipeline_state(chosen);','            e.set_render_pipeline_state(chosen);\n            r.binding5(&mut prev,alt);')
   txt=once(txt,'''                if last_draw.is_some_and(|v|v!=alt){r.drawn_switches+=1;}
                last_draw=Some(alt);
                if alt {r.uses+=1}''','''                r.draw5(&mut last_draw,alt);''')
   txt+=r'''
#[cfg(all(test,target_os="macos"))]
impl Lab231 {
    pub(super) fn binding5(&mut self,prev:&mut Option<bool>,alt:bool){
        self.bindings+=1;
        if prev.replace(alt).is_some_and(|p| p!=alt){self.switches+=1;}
    }
    pub(super) fn draw5(&mut self,prev:&mut Option<bool>,alt:bool){
        if prev.replace(alt).is_some_and(|p| p!=alt){self.drawn_switches+=1;}
        self.uses+=usize::from(alt);
    }
}
'''
  else:
   txt=once(txt,'fn valid_pair4(','pub(super) fn valid_pair4(')
   txt=once(txt,'fn strict_labels_4(){','fn strict_labels_5(){')
   txt=once(txt,'page_switches,drawn_switches,control"','page_switches,drawn_switches,control,facade_binds"')
   txt=once(txt,'{},{control}",state.pages,state.uses,state.switches,state.drawn_switches)','{},{control},{}",state.pages,state.uses,state.switches,state.drawn_switches,state.bindings)')
   txt=once(txt,'                    assert_eq!(state.frames,1);','                    assert_eq!(state.frames,1);\n                    assert_eq!((state.pages,state.bindings),(22,22));')
   txt=once(txt,'            assert_eq!(valid_pair4(p,c),expected);','''            assert_eq!(valid_pair4(p,c),expected);
            let req=super::pipeline::request5(Some(p.into()),Some(c.into()));
            if expected {assert_eq!(req.unwrap().unwrap(),(p.to_owned(),c.to_owned()));}else{assert!(req.is_err());}''')
   txt=txt.rstrip()[:-1]+r'''
    use super::{pipeline::request5,scene::{arm231,retire231}};
    assert_eq!(request5(None,None).unwrap(),None);
    assert!(request5(None,Some("F".into())).is_err());
    assert!(request5(Some("F".into()),None).is_err());
    use std::os::unix::ffi::OsStringExt;
    assert!(request5(Some("F".into()),Some(std::ffi::OsString::from_vec(vec![255]))).is_err());
    let csv=include_str!("_FIXTURE");
    for (s,n)in [(211,51),(325,36),(490,21),(565,21),(610,24)] {
        for extra in [false,true]{
            arm231(if extra{"_GATE"}else{"F"},true);
            let mut state=retire231();
            let mut binds=None;let mut draws=None;let mut total=0;let mut hits19=0;
            for page in 1..=22 {
                let route=extra && ("_GATE"=="GLASS" || page!=19);
                state.binding5(&mut binds,route);
                for line in csv.lines().skip(1){
                    let cols:Vec<_>=line.split(',').collect();
                    if cols[0].parse::<i32>().unwrap()!=s || cols[2].parse::<i32>().unwrap()!=page{continue}
                    if extra{assert_eq!(cols[6],if route{"1"}else{"0"})}
                    if page==19{hits19+=1;}
                    state.draw5(&mut draws,route);total+=1;
                }
            }
            assert_eq!(total,n);
            assert_eq!(hits19,if s==211{7}else{0});
            let mixed=extra && "_GATE"=="P1B";
            assert_eq!(state.bindings,22);
            assert_eq!(state.switches,if mixed{2}else{0});
            assert_eq!(state.drawn_switches,if mixed&&s==211{2}else{0});
            assert_eq!(state.uses,if mixed{n-hits19}else if extra{n}else{0});
        }
    }
}
'''.replace('_GATE',gate).replace('_FIXTURE',str(D/'maclab'/sample/'draws.csv'))
  new.write_text(txt)
  out.extend(difflib.unified_diff(b.decode().splitlines(True),txt.splitlines(True),fromfile='a/'+path,tofile='b/'+path))
 with (D/f'tools/lab5/{suffix}.diff').open('x') as note:note.writelines(out)
