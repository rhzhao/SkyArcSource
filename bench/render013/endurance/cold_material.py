"""Create isolated tests to locate the night cold-frame mismatch. Not a release shader."""
import os
from pathlib import Path
e=Path(os.environ["E"])
folder=e/'coldProbeData/material'
folder.mkdir(exist_ok=False)
base=(Path(os.environ["O"])/'A.metal').read_text()
def inject(s,name,code):
    a=s.index("metal::float3 "+name+"(")
    at=s.index(") {",a)+3
    return s[:at]+"\n    "+code+s[at:]
for name,substitutions in {
    'original':{},
    'no_windows':{'room_light':'return metal::float3(0.0);','kovik_rooms':'return metal::float3(0.0);'},
    'no_lamps':{'lamp_irradiance':'return metal::float3(0.0);'},
    'material':{'night_scene':'return metal::float3(metal::fract(s_20.part*.132f),metal::fract(s_20.paint.w*.291f),.1f);'},
    'flat_normal':{'night_scene':'n_25=metal::float3(1.0,0.0,0.0);'},
    'both_flat':{'night_scene':'n_25=metal::float3(1.0,0.0,0.0); fp_16=1.0;'},
    'flat_aa':{'night_scene':'fp_16=1.0;'},
    'display_normal':{'night_scene':'return n_25*.45f+.5f;'},
    'world':{'night_scene':'return metal::fract(p_56*.73f);'},
    'input_normal':{'night_scene':'return s_20.n*.45f+.5f;'},
    'position':{'night_scene':'return metal::fract(metal::float3(s_20.local)*.73f);'},
    'footprint':{'night_scene':'return metal::float3(metal::fract(fp_16*.7f));'},
}.items():
    s=base
    for fn,body in substitutions.items():
        s=inject(s,fn,body)
    (folder/(name+'.metal')).write_text(s)
p=e/'coldProbe/graphics/src/apple/review.rs'
s=p.read_text()
anchor='        for id in [48usize] {'
assert s.count(anchor)==1
p.write_text(s.replace(anchor,'''        if let Some(file)=std::env::var_os("PROBE_SOURCE") {
            let mut pipes=super::pipeline::Programs::experiment(&d,&std::fs::read_to_string(file).unwrap()).unwrap();
            scene.swap_experiment(&mut pipes);
        }
'''+anchor))
