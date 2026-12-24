from pathlib import Path
p=Path('check.py')
s=p.read_text().replace('jobs/01/R1','jobs/01/R2')
s=s.replace("    v1 = load",'''    print('MSL pinned graph:', patch.audit_shaders())
    hardware = (D/'baseline/A1/hardware.metal').read_text()
    reject(lambda:patch._coverage(hardware.replace('return ridge_fsOutput', 'metal::discard_fragment(); return ridge_fsOutput',1)))
    reject(lambda:patch._coverage(hardware.replace('struct facade_fsOutput {', 'struct facade_fsOutput { float z [[depth(any)]];',1)))
    v1 = load''')
s=s.replace("    src['geometry.rs'],", """    i1=load('i1_patch',D/'jobs/01/R2/I1')
    for name in ('render.rs','mod.rs'):
        src[name]=i1.transform(name,src[name])
    src['geometry.rs'],""")
s=s.replace("    src.update(edits)", """    reject(lambda: adapter({**src,'pipeline.rs':src['pipeline.rs'].replace('if !fs.is_empty() {','if true {')}))
    assert 'pipe("land_vs", "")' in edits['pipeline.rs']
    assert 'pipe("ridge_vs", "")' in edits['pipeline.rs']
    assert edits['geometry.rs'].index('let generation219') < edits['geometry.rs'].index('let hiz_solid219')
    src.update(edits)
    merged_pipeline=v3.pipeline(src['pipeline.rs'])
    assert 'hiz_depth219' in merged_pipeline and 'v3_depth' in merged_pipeline""")
s=s.replace('in-memory I2.render, V1.transform', 'in-memory I2.render, I1, V1.transform')
s=s.replace("    for name, data in {**src,**merged}.items():","    for name, data in {**src,**merged,'pipeline.rs':merged_pipeline}.items():")
s=s.replace("    print('MSL structural checks only')","""    assert 'r.w < layer.y' in shader and 'r.z < layer.x' in shader
    print('MSL structural checks only')""")
s=s.replace('mod lab218 {#[derive(PartialEq)] pub enum Arm{VO} pub fn arm()->Arm{Arm::VO}}',"""extern crate self as sky_world;
#[path="__KOVIK__"] pub mod kovik;
mod lab218 {#[derive(PartialEq)] pub enum Arm{VO} pub fn arm()->Arm{Arm::VO}
pub fn lib_origin(_:u8)->&'static str{"A"} pub fn lib_sha(_:u8)->&'static str{""}
pub fn lib_note(_:u8)->&'static str{""} pub fn partial()->&'static str{""}
pub struct Stats{pub library:u8}}""")
s=s.replace('    pub struct Programs {pub ridge:RenderPipelineState,pub land:RenderPipelineState}',"""    type Pipe=RenderPipelineState;
    pub struct Programs {pub(super) hiz_depth219:Option<Result<(Pipe,Pipe),String>>}
    pub fn build(rt:bool,pipe: impl Fn(&str,&str)->Result<Pipe,String>)->Programs {
        Programs{
''' + patch.DEPTH_PSOS + '''
        }
    }""")
s=s.replace('hiz_solid219:Vec<bool>', 'pub len:u32,hiz_solid219:super::hiz219::Targets219')
s=s.replace('        fn mask(m: &Mesh, facade: bool)->Vec<bool> {', '''        pub(super) fn generation219(&self)->u64{7}
        pub(super) fn index_bytes219(&self)->u32{4}
        pub(super) fn cuts219(&self)->Option<()>{Some(())}
        fn mask(m: &Mesh, facade: bool,generation219:u64)->super::hiz219::Targets219 {''')
s=s.replace('    struct Scene {stream:Stream,land:Geometry,opaque:DepthStencilState}', '''    struct Inputs;
    impl Inputs {fn bind(&self,e:&Encoder){}}
    fn send(e:&Encoder,u:&Uniforms){}
    struct Scene {stream:Stream,land:Geometry,opaque:DepthStencilState,city:Vec<Geometry>,
                  experiment218:lab218::Stats,inputs:Inputs}''')
s=s.replace("    (out/'static.rs').write_text(check)", """    kovik=str(B/'crates/sky-world/src/kovik.rs')
    (out/'static.rs').write_text(check.replace('__KOVIK__',kovik))""")
s=s[:s.index('    packet=B/')] + """    packets=['atlas150/01','atlas154/08']
    for name in packets:
        packet=B/'graphics/assets'/(name+'.z')
        digest=hashlib.sha256(packet.read_bytes()).hexdigest()
        assert digest+'  graphics/assets/'+name+'.z' in (D/'baseline/218.sha256').read_text()
        (out/(packet.stem+'.bin')).write_bytes(zlib.decompress(packet.read_bytes()))
    for name in ['v219.rs','c04b219.rs']:
        (out/name).write_bytes((J.parent/'V1'/name).read_bytes())
    (out/'indirect.rs').write_bytes((J.parent/'V3/indirect.rs').read_bytes())
    fixture=(J/'fixture.rs').read_text().replace('__KOVIK__',kovik)
    fixture=patch._one(fixture,'// MASK_BODY',patch.MASK)
    fixture=patch._one(fixture,'// QUERY_METHOD',patch.QUERY)
    (out/'fixture.rs').write_text(fixture)
    subprocess.run([RUST/'rustc','--edition=2021',out/'fixture.rs','-o',out/'fixture'],check=True)
    for name in packets:
        subprocess.run([out/'fixture',Path(name).name+'.bin'],cwd=out,check=True)
    print('PASS (CPU only)')


if __name__ == '__main__':
    verify()
"""
p.write_text(s)
