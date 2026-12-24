from pathlib import Path as P
r=P('graphics/src')
a=r/'apple/geometry.rs'
s=a.read_text()
def extracted(src,start,end): return src[src.index(start):src.index(end,src.index(start))]
vert=extracted(s,"// Static world positions","// An empty page")
facade=extracted(s,'// Standalone Kovik','pub(super) struct Geometry')
tests=extracted(s,'    #[test]\n    fn packed_vertices_preserve','    #[test]\n    fn known_costs')
s=s.replace(vert,'''use crate::world::survey::{FacadeVertex, MirrorFlags, SurveyVertex};
pub(super) use crate::world::survey::{FACADE_STRIDE, SURVEY_STRIDE};
''').replace(facade,'').replace(tests,'').replace('use bytemuck::{Pod, Zeroable};','use bytemuck::Pod;')
s=s.replace('pub above_water: HashSet<u32>,','pub above_water: MirrorFlags,')
s=s.replace(extracted(s,'        let compact =','        Self::page(d, m, compact)'),'        let compact = FacadeVertex::supports(&m);\n')
s=s.replace(extracted(s,'        // Evaluate before packing.', '        let v = if facade {'),'        let above_water = MirrorFlags::new(&m, facade);\n')
a.write_text(s)
vert=vert.replace(' && STRIDE == 44',' && std::mem::size_of::<Vertex>() == 44')
both=(vert+facade).replace('pub(super)','pub(crate)').replace('struct SurveyVertex {','pub(crate) struct SurveyVertex {').replace('struct FacadeVertex {','pub(crate) struct FacadeVertex {')
both=both.replace('    fn quantize','    pub(crate) fn quantize').replace('    fn encode','    pub(crate) fn encode')
both=both.replace('    fn eligible(','''    pub(crate) fn supports(m: &Mesh) -> bool {
        !m.scenery.is_empty() && m.tiles.is_empty() && !m.vertices.is_empty()
            && m.vertices.iter().all(Self::eligible)
    }
    fn eligible(''')
for f in ['xyz','normal_class','u','vw','info','normal_material']:
 both=both.replace('\n    '+f+':','\n    pub(crate) '+f+':')
t='''//! Static geometry shared by wgpu and the native Metal renderer.
//! No backend handles here. The same layout, material eligibility and
//! ordering must apply to the main image, sun map and planar reflection.
use super::{Mesh, Tile, Vertex};
use bytemuck::{Pod, Zeroable};
use std::ops::Range;

'''+both+'''
/// Store a flag per source range. Terrain and scenery can have the same
/// first index, so the first index alone is not a safe identifier.
pub(crate) struct MirrorFlags {
    pub(crate) tiles: Box<[bool]>,
    pub(crate) scenery: Box<[bool]>,
}
impl MirrorFlags {
    pub(crate) fn new(m: &Mesh, facade: bool) -> Self {
        // Check source positions before packing. Moving models, lamps and
        // ray-only exclusions keep the original clip. A one-metre margin
        // avoids roundoff where interpolated positions meet sea level.
        let classify = |t: &Tile| {
            // Preserve early-depth behaviour for distance-limited coplanar
            // details on mixed pages. These can flicker in moving mirrors.
            (facade || !m.tiles.is_empty() || t.reach == f32::INFINITY)
                && !t.far.is_empty()
                && m.indices[t.far.start as usize..t.far.end as usize].iter()
                    .all(|&i| static_dry(&m.vertices[i as usize]))
        };
        Self {
            tiles: m.tiles.iter().map(classify).collect(),
            scenery: m.scenery.iter().map(classify).collect(),
        }
    }
}

/// Coalesce only adjacent ranges with the same clip state. Changing their
/// order changes which fragment wins an equal depth test.
pub(crate) fn mirror_runs(
    tiles: &[Tile],
    flags: &[bool],
    mut visible: impl FnMut(&Tile)->bool,
    mut draw: impl FnMut(bool, Range<u32>),
) {
    assert_eq!(tiles.len(),flags.len());
    let mut pending: Option<(bool, Range<u32>)> = None;
    for (tile,&dry) in tiles.iter().zip(flags) {
        if tile.far.is_empty() || !visible(tile){continue;}
        if let Some((mode,ix))=&mut pending {
            if *mode == dry && ix.end == tile.far.start {
                ix.end=tile.far.end;
                continue;
            }
        }
        if let Some((prev,ix))=pending.replace((dry,tile.far.clone())) {draw(prev,ix);}
    }
    if let Some((mode,ix))=pending {draw(mode,ix);}
}

#[cfg(test)]
mod tests {
    use super::*;
'''+tests+'''
    fn tile(id:usize)->Tile {
        let start=3*id as u32;
        Tile{id,center:glam::Vec3::ZERO,radius:1.,reach:100.,far:start..start+3}
    }

    #[test]
    fn reflection_keeps_gaps_order_and_state_changes(){
        let tiles=(0..7).map(tile).collect::<Vec<_>>();
        let mut draws=vec![];
        mirror_runs(&tiles,&[true,true,true,true,false,false,true],|t| t.id!=2, |mode,r|draws.push((mode,r)));
        assert_eq!(draws,[(true,0..6),(true,9..12),(false,12..18),(true,18..21)]);
    }
    #[test]
    fn mixed_detail_and_partial_submersion_keep_original_clip(){
        let mut m=Mesh::default();
        m.vertices=vec![Vertex{p:[0.,2.,0.],n:[0.;3],part:3.5,paint:[0.;4]};6];
        m.indices=(0..6).collect();
        m.scenery=vec![tile(0),tile(1)];
        m.vertices[4].p[1]=0.;
        assert!(FacadeVertex::supports(&m));
        assert_eq!(&*MirrorFlags::new(&m,true).scenery,[true,false]);
        m.vertices[4].part=4.;
        assert!(!FacadeVertex::supports(&m));
        assert_eq!(&*MirrorFlags::new(&m,false).scenery,[false,false]);
        m.scenery[0].reach=f32::INFINITY;
        assert_eq!(&*MirrorFlags::new(&m,false).scenery,[true,false]);
        m.tiles.push(tile(0));
        m.scenery[0].far=0..6;
        let flags=MirrorFlags::new(&m,false);
        assert_eq!(&*flags.tiles,[true]);
        assert_eq!(&*flags.scenery,[false,false]);
    }
}
'''
(r/'world/survey.rs').write_text(t)
w=r/'world.rs'
w.write_text('pub(crate) mod survey;\n'+w.read_text())
a=r/'apple/scene.rs'
s=a.read_text().replace('    tiles: &[Tile],\n    opaque:', '    tiles: &[Tile],\n    flags: &[bool],\n    opaque:')
start=s.index('    let mut ix = 0..0;',s.index('fn reflected_runs('))
end=s.index('\n}',start)
s=s[:start]+'''    let mut mode = None;
    crate::world::survey::mirror_runs(tiles, flags, visible, |dry, ix| {
        if mode != Some(dry) {
            e.set_render_pipeline_state(if dry { opaque } else { clipped });
            mode = Some(dry);
        }
        m.draw(e, ix);
    });'''+s[end:]
s=s.replace('    mut visible: impl FnMut(&Tile)', '    visible: impl FnMut(&Tile)')
s=s.replace('reflected_runs(m, e, &m.scenery, opaque, clipped,', 'reflected_runs(m, e, &m.scenery, &m.above_water.scenery, opaque, clipped,')
s=s.replace('for tiles in [&self.land.scenery, &self.land.tiles] {','for (tiles, flags) in [(&self.land.scenery, &self.land.above_water.scenery), (&self.land.tiles, &self.land.above_water.tiles)] {').replace('                    tiles,\n                    &pipes.ridge,','                    tiles,\n                    flags,\n                    &pipes.ridge,')
a.write_text(s)
a=P('graphics/native_shaders.rs')
s=a.read_text()
f=extracted(s,'    // Kovik pages have a fixed','    // All three fixed sun')
P('graphics/shaders/facade.wgsl').write_text('// Fixed part=3.5 pages store the integer material in the class byte.\n'+f.split('r#"')[1].split('"#')[0])
a.write_text(s.replace(f,'    source.push_str(&shader("facade"));\n'))
