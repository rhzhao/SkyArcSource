from pathlib import Path
p=Path("static_check.py")
s=p.read_text().replace("/R2/","/R3/").replace("def before(vb,edge=False):","""REAL=D/'packages/dev221c/proof/src'
def before(vb,edge=False,peers=J):
    import hashlib
    i2=module(D/'jobs/01/R3/I2')""")
a=s.index("    files['render.rs']=module")
b=s.index("    files['geometry.rs'],files",a)
s=s[:a]+"""    assert 'graphics/src/apple/render.rs' not in i2.FILES
    i1=module(D/'jobs/01/R3/I1')
    v1=module(peers/'V1')
    for name,sha in v1.INPUTS.items():
        assert hashlib.sha256((D/'baseline/src218'/name).read_bytes()).hexdigest()==sha,name
    assert hashlib.sha256(files['render.rs'].encode()).hexdigest()==v1.INPUTS[v1.RENDER]
"""+s[b:]
s=s.replace("(J/'V1/","(peers/'V1/").replace("    for f,a,b in module", """    files['render.rs']=i2.render(files['render.rs'])
    for f in ('render.rs','mod.rs'):
        files[f]=i1.transform(f,files[f])
    for f,a,b in module""").replace('g1.host_edits():','g1.host_edits()+g1.installed_edits():').replace('g3=True,gi=True','g3=True,gc3=True')
s=s.replace("    if not vb:\n        assert files['geometry.rs'].replace",'''    if not vb:
        recovered=files['geometry.rs'].replace(patch.EMIT.replace('// VB indirect',patch.DIRECT),'').replace(patch.V3_DRAW,patch.V1_DRAW)
        assert recovered.replace''').replace("assert 'let (ty,buf)=self.witness_indices219();'","assert 'fn v3_indirect('").replace("count('self.gpu.abort_v3(')==3","count('self.gpu.abort_v3(')==2")
s=s.replace("mod frame {pub struct Uniforms", "mod frame {#[repr(C)]#[derive(Clone,Copy)]pub struct Uniforms").replace("pub seat:[f32;4]}}", "pub seat:[f32;4]} unsafe impl bytemuck::Pod for Uniforms{} unsafe impl bytemuck::Zeroable for Uniforms{}}")
s=s.replace("'glam','serde_json'", "'glam','serde_json','flate2'").replace("controls(&[1, 2]", "controls(&[1, 1, 2]").replace("print('R3 apply","print('R4 apply")
s=s.replace("    flight=i2.flight", "    flight=i2.flight")
p.write_text(s)
