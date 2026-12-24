from pathlib import Path
p=Path('v3_core.rs')
s=p.read_text().replace('    ) -> Result<(), String> {\n        if self.pages','    ) -> Result<Vec<Range<u32>>, String> {\n        if self.pages').replace('        for r in runs {','        for r in &runs {').replace('        Ok(())\n    }\n}\n\npub fn inventory','        Ok(runs)\n    }\n}\n\npub fn inventory')
s=s.replace('pub fn inventory(','''#[derive(Debug,PartialEq,Eq,Clone)]
pub struct Draw {
    pub object:usize, pub generation:u64, pub width:u64, pub range:Range<u32>,
}
pub fn actual(planned:&[Draw],observed:Option<&[Draw]>)->Result<(),String>{
    let seen=observed.ok_or("no draw tap")?;
    if !planned.is_empty() && seen==planned {return Ok(());}
    let ix=planned.iter().zip(seen).take_while(|(a,b)|a==b).count();
    Err(format!("A draw mismatch at {ix}, planned {} actual {}",planned.len(),seen.len()))
}

pub fn inventory(''')
s=s.replace('    #[test]\n    fn parent_lod_and_draw_identity', '''    #[test]
    fn physical_split_rejected_even_with_identical_elements(){
        let d=Draw{object:1,generation:3,width:2,range:0..9};
        let plan=std::slice::from_ref(&d);
        let split=[Draw{range:0..3,..d.clone()},Draw{range:3..9,..d.clone()}];
        assert!(actual(plan,Some(plan)).is_ok());
        assert!(actual(plan,None).is_err());
        assert!(actual(plan,Some(&split)).is_err());
        for wrong in [Draw{width:4,..d.clone()},Draw{object:8,..d.clone()},Draw{generation:4,..d.clone()}]{
            assert!(actual(plan,Some(&[wrong])).is_err());
        }
    }
    #[test]
    fn parent_lod_and_draw_identity''')
p.write_text(s)
p=Path('v3.rs')
s=p.read_text().replace('pub(super) use audit::{Slot, Summary};', 'pub(super) use audit::{Draw,Slot, Summary};')
s=s.replace('pub(super) struct Pending {','''// Object addresses only disambiguate owners during a synchronous city
// loop. No address is persisted, dereferenced, or reused as a generation.
std::thread_local!{
    static CALLS:std::cell::RefCell<Option<Vec<Draw>>>=const{std::cell::RefCell::new(None)};
}
pub(super) fn begin_calls(){CALLS.with(|r|*r.borrow_mut()=Some(Vec::new()));}
pub(super) fn end_calls()->Option<Vec<Draw>>{CALLS.with(|r|r.borrow_mut().take())}
#[inline]
pub(super) fn observe_draw(m:&Geometry,width:u64,ix:&std::ops::Range<u32>){
    if !requested(){return;}
    CALLS.with(|r|{
        if let Some(out)=r.borrow_mut().as_mut(){
            out.push(Draw{object:m as *const Geometry as usize,generation:m.generation219(),width,range:ix.clone()});
        }
    });
}

pub(super) struct Pending {''')
s=s.replace('    summary: Summary,\n    pages:','    summary: Summary,\n    expected:Vec<Draw>,\n    pages:').replace('        summary: Summary,\n        parents:','        summary: Summary,\n        expected:Vec<Draw>,\n        parents:').replace('            summary,\n            pages,','            summary,expected,\n            pages,')
s=s.replace('observed: Option<&[super::geometry::v219::Record]>)','observed: Option<&[super::geometry::v219::Record]>,calls:Option<&[Draw]>)')
s=s.replace('        if !observed.is_some_and(|rows| {','''        if let Err(why)=audit::actual(&p.expected,calls){
            self.pending=Some(Err(why));
            return;
        }
        if !observed.is_some_and(|rows| {''')
p.write_text(s)
p=Path('patch.py')
s=p.read_text().replace('                    let mut summary=','                    let mut expected=Vec::new();\n                    let mut summary=')
s=s.replace('                        summary.page(', '                        let runs=summary.page(').replace('                        if page==0 && !m.facade {continue;}', '''                        expected.extend(runs.into_iter().map(|ix|super::v3::Draw {
                            object:m as *const Geometry as usize, generation:m.generation219(),
                            width:u64::from(m.main_index_bytes219()), range:ix,
                        }));
                        if page==0 && !m.facade {continue;}''').replace('slots, summary, &parents','slots, summary, expected, &parents')
s=s.replace('if v3_tap { geometry::v219::v3_begin(); }','if v3_tap { geometry::v219::v3_begin(); super::v3::begin_calls(); }').replace('            let observed = geometry::v219::v3_end();','            let observed = geometry::v219::v3_end();\n            let calls=super::v3::end_calls();').replace('probe.check_visit(observed.as_deref());','probe.check_visit(observed.as_deref(),calls.as_deref());')
s=s.replace("    changed['pipeline.rs']=pipeline(read('pipeline.rs'))","    changed['pipeline.rs']=pipeline(read('pipeline.rs'))\n    changed['geometry.rs']=draw_tap(geometry)")
s=s.replace("changed['geometry.rs'], additions = vb_sources(geometry, additions)","changed['geometry.rs'], additions = vb_sources(changed['geometry.rs'], additions)")
s=s.replace('def vb_sources(geometry, additions):','''def draw_tap(geometry):
    # Capture exactly the nonempty calls that reach the original indexed draw.
    # The V1 witness has a different function and never enters this hook.
    call="""        enc.draw_indexed_primitives(
            MTLPrimitiveType::Triangle,
            ix.len() as u64,
            self.index_type,
            &self.i,
            u64::from(ix.start) * width,
        );"""
    return one(geometry,call,call+'\\n        super::v3::observe_draw(self,width,&ix);')


def vb_sources(geometry, additions):''')
p.write_text(s)
p=Path("static_check.py")
s=p.read_text().replace("    original=files['scene.rs']", """    geom=files['geometry.rs']
    files['geometry.rs']=patch.draw_tap(geom)
    assert files['geometry.rs'].replace('\\n        super::v3::observe_draw(self,width,&ix);','')==geom
    original=files['scene.rs']""")
p.write_text(s)
