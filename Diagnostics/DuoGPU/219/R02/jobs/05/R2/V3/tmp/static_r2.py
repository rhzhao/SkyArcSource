from pathlib import Path
p=Path('static_check.py')
s=p.read_text().replace('01/R1','01/R2').replace("'pipeline.rs','mod.rs'","'pipeline.rs','mod.rs','trial.rs'")
s=s.replace("    files['v219.rs']=", "    files['c04b219.rs']=(J/'V1/c04b219.rs').read_text()\n    files['trial.rs']=module(D/'jobs/01/R2/I2').trial(files['trial.rs'])\n    files['v219.rs']=")
s=s.replace('    if vb:\n        v2=module',"""    files=module(D/'jobs/02/R2/G1').host_sources(files)
    if vb:
        v2=module""")
s=s.replace("    original=files['scene.rs']", """    patch.frozen()
    files['pipeline.rs']=patch.pipeline(files['pipeline.rs'])
    original=files['scene.rs']""")
s=s.replace("    files.update(additions)","""    files.update(additions)
    for token in ['color_attachments','pipes.sky','pipes.facade','probe color','COLOR','bind_rays']:
        assert token not in files['v3.rs']+files.get('v3_vb.rs','')+patch.BEFORE,token
    for token in ['pipe("sky_vs","")','pipe("facade_vs","")','v3_depth: if rt && super::v3::requested()']:
        assert token in files['pipeline.rs']
    assert 'if !m.visit219' in files['scene.rs'] and files['mod.rs'].count('self.gpu.abort_v3(')==3
    assert 'pub fn diagnostic_finished(&mut self, cmd: &CommandBufferRef) {\\n        cmd.wait_until_completed();' in files['trial.rs']""")
s=s.replace('mod world {pub struct Tile{pub far:std::ops::Range<u32>} pub struct Vertex {pub part:f32,pub p:[f32;3]}}','''mod world {pub struct Tile{pub far:std::ops::Range<u32>,pub id:usize,pub center:glam::Vec3,pub reach:f32,pub radius:f32} pub struct Vertex {pub paint:[f32;4],pub part:f32,pub p:[f32;3]}}''')
s=s.replace('pub struct Programs {pub sky:', 'pub struct Programs {pub v3_depth:Option<(RenderPipelineState,RenderPipelineState)>,pub hiz_depth219:Option<Result<(RenderPipelineState,RenderPipelineState),String>>,pub sky:')
s=s.replace('pub size:[f32;4]', 'pub size:[f32;4],pub flap:[f32;4],pub seat:[f32;4]')
s=s.replace('struct Scene {experiment218:', '''struct Trace;
impl Trace{fn sizes_for(&self,_:usize,_:bool,_:bool)->[u32;3]{unimplemented!()}}
struct Inputs;
impl Inputs {fn bind(&self,_:&Encoder){}}
fn send(_:&Encoder,_:&Uniforms){}
struct Scene {inputs:Inputs,block_count:usize,rt:Option<(Programs,Trace)>,daylight:Option<Programs>,nocturnal:Option<Programs>,clear_dusk:Option<Programs>,experiment218:''')
s=s.replace('let (measured,map,hardware,focus,clip)=(true,false,Some(()),(),());','let (measured,map,hardware,focus,clip)=(true,false,self.rt.as_ref(),(),());')
s=s.replace('struct Renderer {scene:Option<Scene>}',"""'''+scene[scene.index('impl Scene {\\n    pub(super) fn v3_city'):]+'''
struct Renderer {scene:Option<Scene>,d:Device}""")
s=s.replace('impl Renderer {\nfn diagnostic',"""impl Renderer {
'''+patch.ABORT+'''
fn diagnostic""")
s=s.replace("        scene.v3_active=scene.v3_probe.is_some() && trial.as_ref().is_some_and(|t| t.diagnostic);\n'''+patch.CANCEL+'''","'''+patch.ENTRY+patch.CANCEL+'''")
s=s.replace("for name in ('metal','bytemuck'):","for name in ('metal','bytemuck','glam','serde_json'):")
s=s.replace("    print('V-B' if vb", """    # E0283 is visible only with serde_json's PartialEq implementations loaded.
    (path/'proof_test.rs').write_text('extern crate serde_json;\\nmod v3_core;\\n')
    subprocess.run(['rustc','--edition','2021','--test','--emit=metadata','proof_test.rs']+cmd[6:],cwd=path,check=True)
    print('V-B' if vb""")
p.write_text(s)
