from pathlib import Path
root=Path('graphics/src/apple')
p=root/'geometry.rs';s=p.read_text()
s=s.replace('pub(super) struct Geometry {','''// Standalone Kovik faces all have part=3.5 and an integer material.
// Use the former class byte for that material. Keep every other bit and
// index in place; no vertex merging, welding or triangle reordering.
#[repr(C)]
#[derive(Clone,Copy,Pod,Zeroable)]
struct FacadeVertex {
    xyz:[f32;3],
    normal_material:[i8;4],
    u:f32,
    vw:[i16;2],
}
pub(super) const FACADE_STRIDE:u64=std::mem::size_of::<FacadeVertex>() as u64;
const _:()=assert!(FACADE_STRIDE==24);
impl FacadeVertex {
    fn eligible(v:&Vertex)->bool{
        let k=v.paint[3];
        v.part==3.5 && (k as i8 as f32).to_bits()==k.to_bits()
    }
    fn encode(v:&Vertex)->Self{
        let mut packed=SurveyVertex::quantize(v);
        packed.normal_class[3]=packed.info as i8;
        Self{xyz:packed.xyz,normal_material:packed.normal_class,u:packed.u,vw:packed.vw}
    }
}

pub(super) struct Geometry {''').replace('    pub above_water: HashSet<u32>,','    pub above_water: HashSet<u32>,\n    pub facade:bool,')
s=s.replace('    /// Meshes with survey tiles or scenery use the 28 B `SurveyVertex`.\n    /// Aircraft, city pages and streamed tiles keep the 44 B `Vertex`.\n    pub fn upload(d: &DeviceRef, m: Mesh) -> Result<Self, String> {','''    pub fn upload(d:&DeviceRef,m:Mesh)->Result<Self,String>{Self::page(d,m,false)}
    pub fn district(d:&DeviceRef,m:Mesh)->Result<Self,String>{
        let compact=!m.scenery.is_empty() && m.tiles.is_empty() && m.vertices.iter().all(FacadeVertex::eligible);
        Self::page(d,m,compact)
    }
    fn page(d:&DeviceRef,m:Mesh,facade:bool)->Result<Self,String>{''')
s=s.replace('let v = if !m.tiles.is_empty() || !m.scenery.is_empty() {','let v = if facade {pack(d,&m.vertices,FacadeVertex::encode)?} else if !m.tiles.is_empty() || !m.scenery.is_empty() {')
s=s.replace('            above_water,','            above_water,facade,')
p.write_text(s)
p=Path('graphics/native_shaders.rs');s=p.read_text().replace('    // All three fixed','''    // Kovik pages have a fixed part code and an exact signed-byte material.
    // Decode into the same survey input as other settlements.
    source.push_str(r#"
struct Facade {
 @location(0) p:vec3f, @location(1) normal_material:vec4i,
 @location(2) u:f32, @location(3) vw:vec2i,
}
@vertex fn facade_vs(a:Facade)->Surface{
 let packed=Survey(a.p,vec4i(a.normal_material.xyz,127),a.u,a.vw,f32(a.normal_material.w));
 return place(unpack_survey(packed));
}
@vertex fn facade_depth_vs(a:Facade)->@builtin(position) vec4f{
 return g.district*vec4f(a.p-g.origin.xyz,1.);
}
"#);
    // All three fixed''')
p.write_text(s)
p=root/'pipeline.rs';s=p.read_text().replace('        "settlement_vs" |','''        "facade_vs"|"facade_depth_vs"=>stream(0,false,super::geometry::FACADE_STRIDE,&[(Float3,0),(Char4,12),(Float,16),(Short2,20)]),
        "settlement_vs" |''').replace('    pub town: Pipe,','''    pub town: Pipe,
    pub facade:Pipe,
    pub facade_depth:Pipe,
    pub facade_mirror:Pipe,''').replace('            town: pipe','''            facade:pipe("facade_vs","land_fs")?,
            facade_depth:pipe("facade_depth_vs","")?,
            facade_mirror:pipe("facade_vs","mirror_land_fs")?,
            town: pipe''')
p.write_text(s)
p=root/'scene.rs';s=p.read_text().replace('pages.push(Geometry::upload(d, m));','pages.push(Geometry::district(d, m));')
s=s.replace('            e.set_render_pipeline_state(&pipes.district);','').replace('                subset(m, e, &m.scenery, |t| {','                e.set_render_pipeline_state(if m.facade{&pipes.facade_depth}else{&pipes.district});\n                subset(m, e, &m.scenery, |t| {')
s=s.replace('                reflected_runs(m, e, &m.scenery, &pipes.town, &pipes.mirror_land, |t| {','''                let (opaque,clipped)=if m.facade{(&pipes.facade,&pipes.facade_mirror)}else{(&pipes.town,&pipes.mirror_land)};
                reflected_runs(m, e, &m.scenery, opaque, clipped, |t| {''')
s=s.replace('        e.set_render_pipeline_state(&pipes.town);','').replace('            subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));','            e.set_render_pipeline_state(if m.facade{&pipes.facade}else{&pipes.town});\n            subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));')
p.write_text(s)
