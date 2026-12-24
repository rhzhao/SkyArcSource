from pathlib import Path
def apple(file):return Path('graphics/src/apple/'+file+'.rs')
def at(s,a,b,r):return s[:s.index(a)]+r+s[s.index(b,s.index(a)+1):]
p=apple("trace")
s=p.read_text()
shared=s[s.index('fn shared('):s.index('/// Triangle budget')].replace('fn shared','pub(super) fn shared').replace('trace: allocation','Metal shared allocation')
s=s.replace('use foreign_types::ForeignType;','use super::render::shared;').replace('DeviceRef, MTLResourceOptions, Render','DeviceRef, Render')
p.write_text(at(s,'fn shared(', '/// Triangle budget',''))
p=apple('render');s=p.read_text().replace('pub(super) fn buffer(',shared+'pub(super) fn buffer(')
p.write_text(s)
p=apple("geometry");s=p.read_text().replace("use glam::Vec3;","use glam::{Vec3,Vec4};")
s=s.replace("pub(super) struct Geometry {",'''// Write the final representation directly into a fresh shared Metal
// allocation. The GPU cannot observe it until upload has returned.
fn pack<S, T: Pod>(d:&DeviceRef, input:&[S], convert:impl Fn(&S)->T) -> Result<Buffer,String> {
    let bytes=input.len().checked_mul(std::mem::size_of::<T>())
        .filter(|&n| n<=isize::MAX as usize).ok_or("survey size overflow")?;
    if bytes==0 { return store(d,&[0_u32]); }
    let dst=super::render::shared(d,bytes as u64)?;
    let ptr=dst.contents().cast::<T>();
    if ptr.is_null() { return Err("unmapped Metal buffer".into()); }
    // SAFETY: one private-to-the-CPU writer, exactly input.len() elements.
    // write_unaligned does not read uninitialized memory or assume alignment.
    for (i,v) in input.iter().enumerate() {
        unsafe { ptr.add(i).write_unaligned(convert(v)); }
    }
    Ok(dst)
}

const GROUP_INDICES:usize = 512 * 3;

struct Group {
    center:Vec3,
    half:Vec3,
    indices:Range<u32>
}
impl Group {
    fn visible(&self,origin:Vec3,sides:&[Vec4;4])->bool{
        let c=(self.center-origin).extend(1.);
        sides.iter().all(|p| p.dot(c) >= -self.half.dot(p.truncate().abs()))
    }
}

/// Auxiliary visibility for a city tile. Authoring order, parent distance
/// tests and the independent RT detail classes remain unchanged.
pub(super) struct DrawTile {
    pub above_water:bool,
    groups:Vec<Group>,
}
impl DrawTile {
    fn new(m:&Mesh,t:&Tile)->Self {
        let ix=&m.indices[t.far.start as usize..t.far.end as usize];
        let fallback=Self{above_water:false,groups:Vec::new()};
        if ix.is_empty() || ix.len()%3!=0 {return fallback;}
        let mut groups=Vec::new();
        let mut above_water=true;
        for (j,chunk) in ix.chunks(GROUP_INDICES).enumerate(){
            let mut lo=Vec3::splat(f32::INFINITY);
            let mut hi=Vec3::splat(f32::NEG_INFINITY);
            for &i in chunk {
                let v=&m.vertices[i as usize];
                // Matches the non-displacing cases of place() and the
                // part < 91 mirror requirement. Never bound animated props.
                if !matches!(v.part,0. | 1. | 3. | 3.5 | 7. | 8. | 9. | 85. | 86. | 89. | 90.) {
                    return fallback;
                }
                let p=Vec3::from(v.p);
                if !p.is_finite() {return fallback;}
                lo=lo.min(p);hi=hi.max(p);
            }
            above_water &= lo.y>1.;
            let start=t.far.start+(j*GROUP_INDICES) as u32;
            groups.push(Group{center:(lo+hi)*0.5,half:(hi-lo)*0.5+Vec3::splat(0.5),indices:start..start+chunk.len() as u32});
        }
        Self{ above_water,groups }
    }
    pub fn visit(&self,parent:&Tile,origin:Vec3,sides:&[Vec4;4],mut emit:impl FnMut(Range<u32>)) {
        if self.groups.is_empty(){
            emit(parent.far.clone());
        } else {
            for g in &self.groups {
                if g.visible(origin,sides) {emit(g.indices.clone());}
            }
        }
    }
}

pub(super) struct Geometry {''').replace('pub above_water: HashSet<u32>,','pub draw_tiles: Vec<DrawTile>,')
s=at(s,'        // Evaluate before packing.','        let v = if !m.tiles','''        let draw_tiles=m.scenery.iter().map(|t|DrawTile::new(&m,t)).collect();
''')
s=at(s,'            let packed: Vec<_>','        } else {','''            pack(d,&m.vertices, SurveyVertex::quantize)?
''')
s=s.replace('        let (i, index_type) = if count <= 65536 {','        drop(m.vertices);\n        let (i, index_type) = if count <= 65536 {')
s=at(s,'            let indices: Vec<u16>','        } else {','''            (pack(d,&m.indices,|&i|i as u16)?,MTLIndexType::UInt16)
''')
s=s.replace('            above_water,\n        })','            draw_tiles,\n        })')
p.write_text(s)
p=apple('scene')
s=p.read_text()
s=at(s,'// Same uniforms,','fn triangle(e:', '''// Only switch to the opaque pipeline for static runs proved above sea
// level. Merge adjacent surviving slices without reordering coplanar faces.
fn city_runs(
    m: &Geometry,
    e: &Encoder,
    origin:Vec3,
    sides:&[Vec4;4],
    opaque: &RenderPipelineStateRef,
    clipped: Option<&RenderPipelineStateRef>,
    mut visible: impl FnMut(&Tile) -> bool,
) {
    let mut ix = 0..0;
    let mut mode = None;
    for (t,draw) in m.scenery.iter().zip(&m.draw_tiles) {
        if !visible(t) {continue;}
        let clear=clipped.is_none() || draw.above_water;
        draw.visit(t,origin,sides,|chunk|{
            if ix.end!=chunk.start || mode!=Some(clear){
                m.draw(e,ix.clone());
                ix=chunk;
                if mode!=Some(clear){
                    e.set_render_pipeline_state(if clear {opaque}else{clipped.unwrap()});
                    mode=Some(clear);
                }
            }else { ix.end=chunk.end; }
        });
    }
    m.draw(e, ix);
}

''')
s=s.replace('reflected_runs(m, e, &m.scenery, &pipes.town, &pipes.mirror_land,','city_runs(m, e, s.p,&sides, &pipes.town, Some(&pipes.mirror_land),').replace('        e.set_render_pipeline_state(&pipes.town);\n        let detail','        let detail')
s=s.replace('subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));','city_runs(m,e,s.p,&clip,&pipes.town,None, |t|visible(&clip,t)&&range(t,detail));')
p.write_text(s)
