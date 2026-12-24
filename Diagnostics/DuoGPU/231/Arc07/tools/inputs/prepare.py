from pathlib import Path
import difflib
if not __debug__:raise RuntimeError
D=Path(__file__).resolve().parents[2];S=Path('graphics/src/apple')
L=D/'work/labtap';T=D/'work/labinputs';diff=''
assert T.resolve()==T and L.resolve()==L and T!=L
def once(t,a,b):
 assert t.count(a)==1,(a,t.count(a))
 return t.replace(a,b,1)
def put(f,data):
 global diff
 p=T/S/f;old=(L/S/f).read_text()
 assert p.resolve()==p and p.stat().st_nlink==1 and not p.samefile(L/S/f)and p.read_text()in [old,data],p
 diff+=''.join(difflib.unified_diff(old.splitlines(True),data.splitlines(True),fromfile=str('a/'+str(S/f)),tofile=str('b/'+str(S/f))))
 p.write_text(data)
def edit(f,ops,add=''):
 a=(L/S/f).read_text()
 for i,j in ops:a=once(a,i,j)
 put(f,a+add)
edit('ray.rs',[
 ('    structure: AccelerationStructure,','    structure: AccelerationStructure,\n    pub(super) inputs231: String,'),
 ('    // Drain descriptor','''    let inputs231=format!("{triangles},{};{}",super::review::content231(&vertices),
        indices.as_ref().map(|i|super::review::content231(i)).unwrap_or_default());
    // Drain descriptor'''),
 ('structure: full,\n            triangles,','structure: full,\n            inputs231,triangles,'),
 ('Ok(Rays {\n        structure,','Ok(Rays {\n        inputs231,structure,')])
edit('trace.rs',[],'''
impl Trace {
    pub(super) fn inputs231(&self)->String {
        let air=self.vehicle(false,false);
        format!("city={}\\nterrain={}\\njet={}\\nsurfaces={}\\npaint={}\\n",
            self.rays.inputs231,self.terrain.inputs231,air.rays.inputs231,
            super::review::content231(&self.surfaces),super::review::content231(&air.paint))
    }
}
''')
edit('geometry.rs',[
 ('pub(super) struct Geometry {','pub(super) struct Geometry {\\n    pub(super) inputs231:String,'.replace(r'\n','\n')),
 ('            gp219_input,\n            gp219_packed:', '''            inputs231:format!("{}:{}:{}:{}:{}:{}:{}:{}",super::review::content231(&v),super::review::content231(&i),m.indices.len(),m.cut,m.glass_start,count,facade,index_type as u64),
            gp219_input,
            gp219_packed:''')])
edit('scene.rs',[
 ('z.set_store_action(if color.is_some() {','z.set_store_action(if color.is_some() && !(measured && matches!(name,"Survey and flight" | "Planar reflection") && super::review::store231()) {'),
 ('    pub profile: u8,','''    pub profile: u8,
    pub main: Vec<u8>, pub mirror:Vec<u8>, pub extra:Vec<u8>, pub shock:bool, pub drew_leaves:bool,'''),
 ('source:"",profile:0','source:"",profile:0,main:vec![],mirror:vec![],extra:vec![],shock:false,drew_leaves:false'),
 ('            self.bind(e, &rev, t);','''            self.bind(e, &rev, t);
            if measured { LAB.with(|a|{let mut b=a.borrow_mut();let lab=b.as_mut().unwrap();assert!(lab.mirror.is_empty()); lab.mirror.extend_from_slice(bytemuck::bytes_of(&rev));}); }'''),
 ('        self.bind(e, &u, t);\n        e.set_fragment_texture(8, Some(&t.mirror));\n        if let Some(gp)=&t.gp219', '''        self.bind(e, &u, t);
        if measured {
            assert!(std::ptr::eq(self.jet_depth(&u),&self.shadow) && !map && direct && quality==1 && self.leaves.is_some() && !arc49 && !quad);
            LAB.with(|a|{let mut b=a.borrow_mut();let lab=b.as_mut().unwrap();
                assert!(lab.main.is_empty());lab.main.extend_from_slice(bytemuck::bytes_of(&u));
                lab.shock=shock.is_some();
            });
        }
        e.set_fragment_texture(8, Some(&t.mirror));
        if let Some(gp)=&t.gp219'''),
 ('                let e = pass("Foliage sunlight",','''                if measured {LAB.with(|a|a.borrow_mut().as_mut().unwrap().drew_leaves=true);}
                let e = pass("Foliage sunlight",'''),
 ('        for (_, m) in &fine {\n            m.draw(e, 0..m.cut);','''        if measured {LAB.with(|a|{let mut b=a.borrow_mut();let lab=b.as_mut().unwrap();
            lab.extra=format!("{:?}",fine.iter().map(|(tile,_)|tile.id).collect::<Vec<_>>()).into_bytes();});}
        for (_, m) in &fine {\n            m.draw(e, 0..m.cut);''')],'''
impl Scene {
    pub(super) fn fixed231(&self)->String {
        let mut s=self.rt.as_ref().unwrap().1.inputs231();
        for (i,m) in self.city.iter().enumerate(){s+=&format!("page{i}={}\\n",m.inputs231);}
        let a=&self.fleet[0];
        for (name,m) in [("land",&self.land),("jet0",&a.jet),("mid",&a.mid),("proxy",&a.proxy),("outfit",&a.outfit),("deck",&a.deck)]{
            s+=&format!("{name}={}\\n",m.inputs231);
        }
        s+=&format!("grid={}\\n",super::review::content231(&self.grid));
        s
    }
    pub(super) fn varying231(&self)->(String,&[u8]) {
        let mut s=String::new();
        for i in self.photo_tiles225(){s+=&format!("{i}={}\\n",self.stream.active[&i].inputs231);}
        (s,bytemuck::cast_slice(&self.poses))
    }
    pub(super) fn planes231<'a>(&'a self,t:&'a Targets,shock:bool)->Vec<(&'static str,&'a TextureRef)>{
        let mut rows:Vec<(&str,&TextureRef)>=vec![("cloud",&t.cloud),("shadow",&self.shadow),("leaves",&self.foliage)];
        if shock{rows.push(("shock",t.shock.as_ref().unwrap()));}
        if super::review::store231(){rows.push(("mainZ",&t.depth));rows.push(("planarZ",&t.mirror_depth));}
        rows
    }
}
''')
edit('review.rs',[
 ('period==0 && capture && reps==1 && warm==0','period==0 && capture && reps<=4 && warm==0 && taps'),
 ('    if taps {for name in ["main","planar"]','''    assert_eq!(bytes231(b"abc"),"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    let mut inputs=fs::File::create(dir.join("inputs.csv")).unwrap();
    writeln!(inputs,"serial,rep,stored,shadow_refresh,tag,rowbytes,rows,sha").unwrap();
    if taps {for name in ["main","planar","data"]'''),
 ('        for serial in pts {','''        fs::write(dir.join("fixed.txt"),s.fixed231()).unwrap();
        for serial in pts {'''),
 ('                    let role=if rep<warm','''                    let state=super::scene::retire231();
                    let planes=s.planes231(&targets,state.shock).into_iter().map(|(tag,t)|Plane231::take(&d,cmd,t,tag)).collect::<Vec<_>>();
                    let role=if rep<warm'''),
 ('                    let state=super::scene::retire231();\n                    assert_eq!(state.frames,1);','''                    let prefix=format!("{serial},{rep},{},{}",u8::from(store231()),u8::from(state.drew_leaves));
                    let stamp=format!("{serial:02}-{rep:04}");
                    let (tiles,car)=s.varying231();
                    assert!(!state.main.is_empty() && state.main.len()==state.mirror.len() && !state.extra.is_empty() && !tiles.is_empty());
                    for (tag,data) in [("globals",state.main.as_slice()),("rev",state.mirror.as_slice()),("tiles",tiles.as_bytes()),("traffic",car),("fine",state.extra.as_slice())]{
                        fs::write(dir.join("data").join(format!("{stamp}-{tag}.bin")),data).unwrap();
                        writeln!(inputs,"{prefix},{tag},{},1,{}",data.len(),bytes231(data)).unwrap();
                    }
                    for pl in planes{writeln!(inputs,"{prefix},{}",pl.save(&dir,&stamp)).unwrap();}
                    assert_eq!(state.frames,1);''')],'\n'+(D/'tools/inputs/inputs.rs').read_text())
(D/'tools/inputs/inputs.patch').write_text(diff)
