"""Independent mirror Rust type check. No selector or installation."""
import static_check as sc
from pathlib import Path
import subprocess

def check():
    root=sc.OUT/'mirror'
    root.mkdir(exist_ok=True)
    p=sc.J/'V3/mirror'
    (root/'mirror.rs').write_text('#[path="'+str(p/'audit.rs')+'"] mod audit;')
    subprocess.run(['rustc','--edition','2021','--test','-Adead_code','mirror.rs','-o','test'],cwd=root,check=True)
    subprocess.run([str(root/'test')],cwd=root,check=True)
    check=(sc.OUT/'va/check.rs').read_text().replace('pub sky:RenderPipelineState,','pub covered:RenderPipelineState,pub facade_mirror:RenderPipelineState,pub sky:RenderPipelineState,')
    check+='\n#[path="'+str(p/'mod.rs')+'"] mod mirror;\n'
    peer=sc.J/'V1/mirror'
    assert (peer/'c04mirror219.rs').read_bytes()==(sc.J/'C04/src/c04mirror219.rs').read_bytes()
    survey=(sc.REAL/'graphics/src/world/survey.rs').read_text()
    helper=survey[survey.index('pub(crate) fn mirror_runs('):].split('\n}',1)[0]+'\n}'
    check=check.replace('mod world {','mod world {pub mod survey {use super::Tile;use std::ops::Range;'+helper+'}')
    check+='\n#[path="'+str(peer/'mirror_parent.rs')+'"] mod mirror_parent;\n'
    (root/'check.rs').write_text(check)
    geom=(sc.OUT/'va/geometry.rs').read_text().replace('pub(super) struct Geometry {','pub struct MirrorFlags{pub scenery:Box<[bool]>}\npub(super) struct Geometry {pub above_water:MirrorFlags,')
    (root/'geometry.rs').write_text(geom)
    for name in ('v219.rs','v3.rs','v3_close.rs','c04b219.rs','v3_core.rs'):
        (root/name).write_bytes((sc.OUT/'va'/name).read_bytes())
    build=next((sc.D/'target').glob('native-*/release/build'))
    cmd=['rustc','--edition','2021','--crate-type=lib','--emit=metadata','check.rs']
    for name in ('metal','bytemuck','glam','serde_json','flate2'):
        cmd+=['--extern',name+'='+str(sorted((build/name).glob('*/out/lib*.rmeta'))[0])]
    for dep in build.glob('*/*/out'):cmd+=['-L','dependency='+str(dep)]
    subprocess.run(cmd,cwd=root,check=True)
    print('Mirror typed in isolated metadata fixture only. No GPU or executable adapter.')
if __name__=='__main__':check()
