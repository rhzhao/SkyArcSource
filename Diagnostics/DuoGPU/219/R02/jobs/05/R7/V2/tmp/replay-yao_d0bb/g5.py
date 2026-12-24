"""V2-only optional offline overlay for one exact C03 R7 + G1 R5 GC3 scene."""
from hashlib import sha256
import patch

SCENE='c9324ac68d2c6e9055cdb4a5c19bddf6817adcff7e2e565a0dc82a82410eafb1'
TELEMETRY="""        if let Some(gp)=gp219_pass {
            gp.fine(serde_json::json!(fine.iter().map(|(tile,m)|
                (tile.id,m.gp219_input,m.gp219_packed,m.cut)).collect::<Vec<_>>()), self.grid.length());
        }
"""

def plan(src):
    scene=src['scene.rs']
    if sha256(scene.encode()).hexdigest()!=SCENE:
        raise ValueError('unrecognized R7 G1 R5 scene')
    # Verify main terrain exactly. Build observer depth replay from 218 independently.
    plain=(patch.BASE/'baseline/src218'/patch.APPLE/'scene.rs').read_text()
    block=patch._terrain(plain)
    land='        e.set_render_pipeline_state(&pipes.land);\n'
    if patch._terrain(scene)!=patch._one(block,land,land+TELEMETRY):
        raise ValueError('terrain or fine list drift')
    edits=patch._adapter(src['mod.rs'],src['geometry.rs'],plain,src['pipeline.rs'],
                         src['render.rs'],src['v219.rs'])
    key='impl Scene {\n'
    head,tail=plain.split(key)
    view=edits['scene.rs']
    if not view.startswith(head+key) or not view.endswith(tail):
        raise ValueError('unexpected observer shape')
    observer=view[len(head+key):-len(tail)]
    if not observer or 'gp219' in observer or 'gp.fine(' in observer:
        raise ValueError('probe leaked into depth replay')
    result=patch._one(scene,key,key+observer)
    if patch._one(result,observer,'')!=scene or patch._terrain(result).count(TELEMETRY)!=1:
        raise ValueError('G1 main path modified')
    edits['scene.rs']=result
    return edits
