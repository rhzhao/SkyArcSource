from patchlib import change,Path
import subprocess,os,sys
D=Path(__file__).resolve().parents[1]
tag,src=sys.argv[1:3]
subprocess.run([sys.executable,str(D/'tools/qa.py'),tag,'native',src],check=True)
os.chdir(D/tag/'graphics')
# Pass one diagnostic uniform solely in this nonshipping checkout.
# Use a single compiled shader for all the mutually exclusive tests.
change('src/apple/scene.rs','        let specialized = self.daylight.is_some()', '''        u.canopy_origin[1] = match std::env::var("SHOT_STAGE").as_deref() {
            Ok("noBoat") => 1.,
            Ok("noHorizon") => 2.,
            Ok("oldRange") => 3.,
            _ => 0.,
        };
        let specialized = self.daylight.is_some()''')
change('shaders/scene.wgsl','fn vessel_sun(p:vec3f,bias:f32)->f32{','fn vessel_sun(p:vec3f,bias:f32)->f32{\n if g.canopy_origin.y==1.{return 1.;}')
change('shaders/common.wgsl','fn horizon_coverage(p:vec3f,water:bool)->f32{','fn horizon_coverage(p:vec3f,water:bool)->f32{\n if g.canopy_origin.y==2.{return 0.;}')
change('shaders/scene.wgsl','fn water_shadow(p:vec3f)->f32{','fn water_shadow(p:vec3f)->f32{\n if g.canopy_origin.y==2.{return 0.;}')
for f in ['shaders/grove.wgsl','shaders/sun.wgsl','src/apple/lighting.wgsl']:
 p=Path(f)
 s=p.read_text()
 import re
 for key in ['CROWN_FADE','CROWN_END','TOWN_FADE','TOWN_END','DETAIL_FADE','DETAIL_END']:
  s=re.sub(r'(?<!const )\b'+key+r'\b(?!:)', '('+key+'*select(1.,.5,g.canopy_origin.y==3.))',s)
 p.write_text(s)
