//! Only the verified contiguous, opaque static facade run replaces page 00.
//! Dynamic ranges and every non-selected tile retain their original draws.
use super::{loader::Archive, Data, Mesh};
pub(super) fn load_base(a:&Archive,mesh:&Mesh,share:bool,max:u64)->Result<(Data,Box<[bool]>,Option<Vec<u32>>),String>{
    if !matches!(std::env::var("SKY261_B_GUARD").as_deref(),Ok("1")){
        return Err("packaged mixed page requires SKY261_B_GUARD=1".into())
    }
    let (data,original)=a.load(0,mesh,share,max)?;
    let span=224..539;
    // The pinned source covers every field below. checked_span also checks
    // ownership against the final leaf stream before the draw is published.
    if mesh.scenery.len()!=628 || !mesh.tiles.is_empty() ||
        mesh.scenery[span.start].far.start<mesh.casters.start ||
        mesh.scenery[span.end-1].far.end>mesh.casters.end ||
        mesh.scenery[span.end-1].far.end.checked_sub(mesh.scenery[span.start].far.start)!=Some(3_322_078*3){
        return Err("mixed geometry run changed".into())
    }
    let mask=(0..mesh.scenery.len()).map(|i|span.contains(&i)).collect();
    Ok((data,mask,original))
}
