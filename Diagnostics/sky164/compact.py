from pathlib import Path
root=Path('graphics/src/apple')
p=root/'geometry.rs'
s=p.read_text()
s=s.replace('pub(super) struct Geometry {','''// Match all seven packed words. The small direct-mapped table only
// affects the reuse rate: a collision always creates a distinct vertex.
// Index and primitive order are unchanged, including on coplanar faces.
fn compact_faces(vertices:&mut Vec<SurveyVertex>,indices:&mut [u32]){
    const SLOTS:usize=8192;
    let mut slots=vec![u32::MAX;SLOTS];
    let mut remap=Vec::with_capacity(vertices.len());
    let mut used=0;
    for i in 0..vertices.len() {
        let v=vertices[i];
        let [x,y,z]=v.xyz.map(f32::to_bits);
        let key=x.wrapping_mul(0x9e3779b1)^y.wrapping_mul(0x85ebca77)^z.wrapping_mul(0xc2b2ae3d);
        let slot=&mut slots[(key >> (32-SLOTS.ilog2())) as usize];
        if *slot==u32::MAX || bytemuck::bytes_of(&vertices[*slot as usize])!=bytemuck::bytes_of(&v) {
            vertices[used]=v;
            *slot=used as u32;
            used+=1;
        }
        remap.push(*slot);
    }
    for index in indices {
        *index=remap[*index as usize];
    }
    vertices.truncate(used);
}

pub(super) struct Geometry {''')
s=s.replace('    /// Meshes with survey tiles or scenery use the 28 B `SurveyVertex`.\n    /// Aircraft, city pages and streamed tiles keep the 44 B `Vertex`.\n    pub fn upload(d: &DeviceRef, m: Mesh) -> Result<Self, String> {\n        let count = m.vertices.len();','''    pub fn upload(d:&DeviceRef,m:Mesh)->Result<Self,String>{ Self::page(d,m,false) }
    /// Only standalone indexed district pages. The ray builder has already
    /// read the original mesh; no non-indexed draws use these vertices.
    pub fn district(d:&DeviceRef,m:Mesh)->Result<Self,String>{ Self::page(d,m,true) }
    fn page(d:&DeviceRef,mut m:Mesh,district:bool)->Result<Self,String>{
        let mut count=m.vertices.len();''')
s=s.replace('let v = if !m.tiles.is_empty() || !m.scenery.is_empty() {','''let v = if district {
            debug_assert!(!m.scenery.is_empty() && m.tiles.is_empty());
            let mut packed:Vec<_>=std::mem::take(&mut m.vertices).into_iter().map(|v|SurveyVertex::quantize(&v)).collect();
            compact_faces(&mut packed,&mut m.indices);
            count=packed.len();
            store(d,&packed)?
        }else if !m.tiles.is_empty() || !m.scenery.is_empty() {''')
p.write_text(s)
p=root/'scene.rs'
s=p.read_text().replace('pages.push(Geometry::upload(d, m));','pages.push(Geometry::district(d, m));')
p.write_text(s)
