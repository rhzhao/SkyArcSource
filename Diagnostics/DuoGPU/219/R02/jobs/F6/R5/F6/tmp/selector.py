from pathlib import Path
p=Path('profile/selector.rs')
s=p.read_text()
i=s.index('// Validate the exact')
j=s.index('    if range.index_count',i)
s=s[:i]+'''// Storage identity includes allocation lifetime: numeric addresses alone can
// be recycled. Any in-place edit must advance the appropriate revision.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Storage {pub id:u64, pub incarnation:u64, pub revision:u64}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Slice {
    pub vertices:Storage, pub indices:Storage,
    pub layout:u64, pub vertex_base:usize, pub index_base:usize,
    pub decode:u64, pub articulate:u64,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct RangeKey {
    pub key: Key, pub lod:Lod, pub slice:Slice,
    pub index_start:usize, pub index_count:usize,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct MeshFacts {
    model:Aircraft, lod:Lod, slice:Slice, start:usize, count:usize,
}
impl RangeKey {
    fn geometry(self)->MeshFacts {
        MeshFacts{model:self.key.model,lod:self.lod,slice:self.slice,
                  start:self.index_start,count:self.index_count}
    }
}
// Call only with immutable, revisioned storage. Offsets are in elements,
// not bytes. Certification records classification only, never frame authority.
pub fn certify(range: RangeKey, indices: &[u32], vertices: &[(f32, f32)]) -> Option<MeshFacts> {
''' +s[j:]
s=s.replace('let end = range.index_start.checked_add(range.index_count)?;', '''let first=range.slice.index_base.checked_add(range.index_start)?;
    let end = first.checked_add(range.index_count)?;''').replace('indices.get(range.index_start..end)?','indices.get(first..end)?').replace('vertices.get(index as usize)?','vertices.get(range.slice.vertex_base.checked_add(index as usize)?)?').replace('Some(Proof(range))','Some(range.geometry())')
i=s.index('    fallback: bool')
j=s.index('    let lod =',i)
s=s[:i]+'''    mode: Mode,
}
impl VerifiedFrame<'_> {
    pub fn original_only(&self)->bool {self.mode==Mode::Off}
}
#[derive(Debug, PartialEq, Eq)]
pub struct HoldPrevious;

// A1 availability depends only on actual resource coherence. Do not duplicate
// F6 model, quality, LOD or camera policy here.
pub fn verify_resources(f:&FrameSnapshot)->Result<(),HoldPrevious> {
    let d=f.depth;
    if f.raster.generation != f.generation
        || [f.shadow,f.mirror,f.cabin,f.body.key].iter().any(|k| *k!=f.raster)
        || f.hardware!=f.rays.is_some()
        || f.rays.is_some_and(|r| [r.vehicle,r.paint,r.sizes].iter().any(|k| *k!=f.raster))
        || d.shadow.generation!=f.generation || d.shadow.target!=Depth::Shadow512
        || d.landing.is_some_and(|l| l.target!=Depth::Landing1536 ||
                     l.generation!=f.generation || l.resource==d.shadow.resource)
        || (d.caster!=d.shadow && Some(d.caster)!=d.landing)
        || d.main!=d.caster || d.mirror!=d.caster
    {return Err(HoldPrevious);}
    Ok(())
}

fn verify_model(f:&FrameSnapshot)->bool {
'''+s[j:]
i=s.index('        || d.shadow.generation',s.index('fn verify_model'))
j=s.index('        || f.session_quad !=',i)
s=s[:i]+'''        || d.caster!=selected
'''+s[j:]
i=s.index('        || f.raster.generation',s.index('fn verify_model'))
j=s.index('    let resolve',i)
s=s[:i]+'''    { return false; }
'''+s[j:]
i=s.index('    if f.raster.model != resolve')
j=s.index('    use Route::*;',i)
s=s[:i]+'''    f.raster.model==resolve(f.fleet_has_arc49)
        && f.rays.is_none_or(|rt| resolve(rt.has_arc49)==f.raster.model)
        && !(f.session_arc49 && !f.fleet_has_arc49)
}

pub fn verify_frame(mode:Mode,f:&FrameSnapshot)->Result<VerifiedFrame<'_>,HoldPrevious>{
    verify_resources(f)?;
    // Off must never enter the candidate policy. A policy mismatch makes all
    // draws original for this frame, without holding a valid A1 snapshot.
    let mode=if mode!=Mode::Off && verify_model(f) {mode} else {Mode::Off};
    Ok(VerifiedFrame{snapshot:f,mode})
}

// A proof borrows this exact publication plan. A late token cannot be reused
// on a second plan, even when the geometry and resource generation match.
#[derive(Clone,Copy)]
pub struct Proof<'a>{frame:&'a VerifiedFrame<'a>,actual:RangeKey}
pub fn issue<'a>(frame:&'a VerifiedFrame<'a>, actual:RangeKey, facts:Option<MeshFacts>)->Option<Proof<'a>> {
    if frame.original_only() || frame.snapshot.body!=actual || facts!=Some(actual.geometry()){
        return None;
    }
    Some(Proof{frame,actual})
}

pub fn route(frame:&VerifiedFrame<'_>,draw:Draw,actual:RangeKey,proof:Option<Proof<'_>>)->Route{
    let mode=frame.mode;
'''+s[j:]
s=s.replace('        || frame.fallback\n','').replace('proof != Some(Proof(actual))','!proof.is_some_and(|p| p.actual==actual && std::ptr::eq(p.frame,frame))')
s=s.replace('                mesh_revision: 1,','''                slice:Slice{
                    vertices:Storage{id:1,incarnation:1,revision:1},
                    indices:Storage{id:2,incarnation:1,revision:1},
                    layout:44,vertex_base:0,index_base:0,decode:218,articulate:218},''')
s=s.replace('fn valid(range: RangeKey) -> Option<Proof>', 'fn valid(range: RangeKey) -> Option<MeshFacts>')
i=s.index('    fn select(f:')
j=s.index('    #[test]',i)
s=s[:i]+'''    fn select(f:&FrameSnapshot,draw:Draw)->Route{
        choose(f,draw,Mode::On)
    }
    fn choose(f:&FrameSnapshot,draw:Draw,mode:Mode)->Route{
        let vf=verify_frame(mode,f).unwrap();
        route(&vf,draw,f.body,issue(&vf,f.body,valid(f.body)))
    }
    fn original(f:&FrameSnapshot){
        for mode in [Mode::Off,Mode::Split,Mode::On] {
            let vf=verify_frame(mode,f).unwrap();
            assert!(vf.original_only());
            assert!(issue(&vf,f.body,valid(f.body)).is_none());
            for draw in [Draw::Body,Draw::QuadBody,Draw::Gear,Draw::Outfit,Draw::Cockpit,
                        Draw::Canopy,Draw::Rotor,Draw::Mirror,Draw::Shadow,Draw::Other] {
                assert_eq!(route(&vf,draw,f.body,None),Route::Original);
            }
        }
    }
''' +s[j:]
s=s.replace('let vf = verify_frame(&f).unwrap();','let vf = verify_frame(Mode::On,&f).unwrap();')
s=s.replace('mesh_revision: 2,','slice:Slice{layout:48,..key.slice},')
s=s.replace('route(Mode::On, &vf, Draw::Body, key, p)','route(&vf, Draw::Body, key, issue(&vf,key,p))').replace('route(Mode::On, &vf, Draw::Body, offset, valid(offset))','route(&vf, Draw::Body, offset, issue(&vf,offset,valid(offset)))')
i=s.index('            FrameSnapshot {\n                flap_w: 0.50001,')
s=s[:i]+'''        ] {
            for mode in [Mode::Off,Mode::Split,Mode::On]{
                assert!(matches!(verify_frame(mode,&bad),Err(HoldPrevious)));
            }
        }
        for bad in [
''' +s[i:]
s=s.replace('assert!(matches!(verify_frame(&bad), Err(HoldPrevious)));','original(&bad);')
s=s.replace('assert_eq!(verify_frame(&f).is_ok(), model == Aircraft::Arc07);','if model!=Aircraft::Arc07 {original(&f);} else { assert!(!verify_frame(Mode::On,&f).unwrap().original_only()); }').replace('assert!(verify_frame(&f).is_err());','original(&f);')
s=s.replace('f.rays.as_mut().unwrap().paint.model = Aircraft::Arc49;\n        original(&f);','f.rays.as_mut().unwrap().paint.model = Aircraft::Arc49;\n        assert!(verify_resources(&f).is_err());')
s=s.replace('let vf = verify_frame(Mode::On,&f).unwrap();\n            let choose = |mode| route(Mode::On, &vf, draw, f.body, valid(f.body));','let choose=|mode|choose(&f,draw,mode);')
s=s.replace('let vf = verify_frame(Mode::On,&f).unwrap();\n            let choose = |mode| route(mode, &vf, draw, f.body, valid(f.body));','let choose=|mode|choose(&f,draw,mode);')
s=s.replace('assert!(verify_frame(&bad).is_err());','original(&bad);').replace('let verified = verify_frame(&mid).unwrap();','let verified = verify_frame(Mode::On,&mid).unwrap();').replace('route(Mode::On, &verified, Draw::Body, mid.body, valid(f.body))','route(&verified, Draw::Body, mid.body, issue(&verified,mid.body,valid(f.body)))')
s=s.replace('assert!(verify_frame(&q).is_ok());','assert!(!verify_frame(Mode::On,&q).unwrap().original_only());').replace('assert!(verify_frame(&q).is_err());','original(&q);')
s=s.replace('assert!(verify_frame(&landed).is_ok());','assert!(!verify_frame(Mode::On,&landed).unwrap().original_only());')
s=s.replace('verify_frame(&FrameSnapshot {','verify_frame(Mode::On,&FrameSnapshot {')
s=s.replace('assert!(verify_frame(&ordinary).is_ok());','assert!(!verify_frame(Mode::On,&ordinary).unwrap().original_only());')
s=s.replace('''assert!(verify_frame(Mode::On,&FrameSnapshot {
                depth: chosen,
                ..ordinary
            })
            .is_err());''','''original(&FrameSnapshot {depth:chosen,..ordinary});''')
s=s.rstrip()[:-1]+'''
    #[test]
    fn immutable_mesh_and_frame_authority(){
        let a=frame(Aircraft::Arc07,1);
        let mesh=valid(a.body).unwrap();
        let first=verify_frame(Mode::On,&a).unwrap();
        let old=issue(&first,a.body,Some(mesh)).unwrap();
        let v=a.body.slice.vertices;
        let i=a.body.slice.indices;
        let k=a.body.slice;
        let next=frame(Aircraft::Arc07,2);
        let current=verify_frame(Mode::On,&next).unwrap();
        let live=issue(&current,next.body,Some(mesh)).unwrap();
        assert_eq!(route(&current,Draw::Body,next.body,Some(old)),Route::Original);
        assert_eq!(route(&current,Draw::Body,next.body,Some(live)),Route::Specialize(Profile::Arc07Skin));
        let duplicate=verify_frame(Mode::On,&next).unwrap();
        assert_eq!(route(&duplicate,Draw::Body,next.body,Some(live)),Route::Original);
        for slice in [
            Slice{vertices:Storage{revision:2,..v},..k},Slice{indices:Storage{revision:2,..i},..k},
            Slice{vertices:Storage{incarnation:2,..v},..k},Slice{indices:Storage{incarnation:2,..i},..k},
            Slice{vertices:Storage{id:99,..v},..k},Slice{indices:Storage{id:98,..i},..k},
            Slice{layout:48,..k},Slice{vertex_base:1,..k},Slice{index_base:1,..k},
            Slice{decode:219,..k},Slice{articulate:219,..k},
        ]{
            let mut changed=next; changed.body.slice=slice;
            let plan=verify_frame(Mode::On,&changed).unwrap();
            assert!(issue(&plan,changed.body,Some(mesh)).is_none());
        }
        for (start,count) in [(1,3),(0,6)]{
            let mut changed=next; changed.body.index_start=start; changed.body.index_count=count;
            let plan=verify_frame(Mode::On,&changed).unwrap();
            assert!(issue(&plan,changed.body,Some(mesh)).is_none());
        }
        let mut offset=a.body;
        offset.slice.index_base=1;offset.slice.vertex_base=1;
        assert!(certify(offset,&[99,0,0,0],&[(2.,1.),(15.,1.)]).is_some());
        assert!(certify(offset,&[99,0,1,0],&[(2.,1.),(15.,1.)]).is_none());
        offset.slice.vertex_base=usize::MAX;
        assert!(certify(offset,&[99,1,1,1],&[(0.,1.)]).is_none());
    }
}
'''
p.write_text(s)
