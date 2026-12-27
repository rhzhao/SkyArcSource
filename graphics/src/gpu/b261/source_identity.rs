#[cfg(target_vendor="apple")]
extern "C" {
    fn CC_SHA256(data:*const u8,n:u32,out:*mut u8)->*mut u8;
}
#[cfg(target_vendor="apple")]
pub(super) fn digest(s:&[u8])->Checked<Digest>{
    let mut out=[0u8;32];
    let n=u32::try_from(s.len()).map_err(|_|"source exceeds SHA-256 buffer")?;
    // One-shot CommonCrypto reads n bytes and writes exactly 32.
    let p=unsafe{CC_SHA256(s.as_ptr(),n,out.as_mut_ptr())};
    if p.is_null(){return Err("SHA-256 unavailable".into())}
    Ok(out)
}
#[cfg(not(target_vendor="apple"))]
pub(super) fn digest(_: &[u8])->Checked<Digest>{Err("Arc07 clusters require macOS".into())}

// No Rust object layout, private pointer, allocator capacity, or frame state.
// F32 data use original IEEE-754 words. Ground::new consumes XYZ and topology
// only, not the season's baked normals and paint. Cities use all 44 bytes.
pub(super) fn source(id:usize,m:&Mesh)->Checked<Digest>{
    if !cfg!(target_endian="little") || !(id<NPAGES || id==99) || size_of::<crate::world::Vertex>()!=44 {
        return Err("unsupported source layout".into())
    }
    let n=|v:usize|u32::try_from(v).map_err(|_|"mesh count overflow");
    let mut words=vec![id as u32,n(m.vertices.len())?,n(m.indices.len())?,
        n(m.tiles.len())?,n(m.scenery.len())?,m.cut,m.glass_start,m.casters.start,m.casters.end,
        m.atlas.map_or(u32::MAX,u32::from),n(m.vessels.len())?,n(m.street_trees.len())?,n(m.lights.len())?];
    for t in m.tiles.iter().chain(&m.scenery) {
        words.extend(t.center.to_array().map(f32::to_bits));
        words.extend([t.radius.to_bits(),t.reach.to_bits(),n(t.id)?,t.far.start,t.far.end]);
    }
    for v in &m.vessels {words.extend([v.indices.start,v.indices.end]);}
    let mut bytes=b"SkyArc/Arc07/Dev/Kovik/source-v4\0".to_vec();
    bytes.extend_from_slice(bytemuck::cast_slice(&words));
    // kovik::tree stores Bake::mask(day,dusk) in paint.w for instanced
    // part-2 trees. These are never part of the DAG. Keep the live instance
    // untouched, and canonicalize only this lighting channel to Bake::Night.
    let mut trees=m.street_trees.clone();
    for tree in &mut trees{
        if tree.part==2.{
            if !tree.paint[3].is_finite(){return Err("invalid tree lighting".into())}
            tree.paint[3]=0.;
        }
    }
    for block in [bytemuck::cast_slice(&m.indices),bytemuck::cast_slice(&trees),bytemuck::cast_slice(&m.lights)]{
        bytes.extend_from_slice(&digest(block)?);
    }
    if id==99 {
        let mut xyz=Vec::<[f32;3]>::with_capacity(8192);
        for c in m.vertices.chunks(8192) {
            xyz.clear();
            xyz.extend(c.iter().map(|v|v.p));
            bytes.extend_from_slice(&digest(bytemuck::cast_slice(&xyz))?);
        }
    }else{
        bytes.extend_from_slice(&digest(bytemuck::cast_slice(&m.vertices))?);
    }
    digest(&bytes)
}
