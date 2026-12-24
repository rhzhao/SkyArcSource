"""Type-check the patched upload/draw code against pre-existing host metadata."""
from pathlib import Path
import subprocess
import patch


def check(work, files, rust, baseline):
    builds=sorted((patch.D/"target").glob('native-*/release/build'))
    if not builds:
        print("Host metadata unavailable. Static Metal type check NOT run")
        return
    build=builds[0]
    src=baseline/"graphics/src"
    geom=files[patch.GEOM].split("    pub(super) fn has_trees(")[0]+"}\n"
    world=(src/"world.rs").read_text()
    scene=files[patch.SCENE]
    subset=scene[scene.index("fn subset<'a>("):scene.index('// Same uniforms, material functions, depth state')]
    gates=scene[scene.index("        let clip = planes(v.vp);",scene.index("    fn encode_snapshot(")):scene.index("        let proxy = if quad")]
    planes=scene[scene.index("fn planes("):scene.index("fn send(")]
    city=scene[scene.index("        // V219 city begin"):scene.index("        // V219 city end")]
    unit=work/'types'
    unit.mkdir()
    (unit/'geometry.rs').write_text(geom)
    (unit/'v219.rs').write_text(files[patch.CORE])
    (unit/'c04b219.rs').write_text(files[patch.CUTTER])
    (unit/'survey.rs').write_text((src/"world/survey.rs").read_text())
    (unit/'check.rs').write_text('''#![allow(unused)]
mod world {
    use super::*;
    use std::ops::Range;
    use bytemuck::{Pod,Zeroable};
    use glam::Vec3;
    pub const TILE_COUNT:usize=48*48;
    #[path="'''+str(unit/'survey.rs')+'''"]
    pub mod survey;
'''+world[world.index('#[repr(C)]\n#[derive(Pod, Zeroable, Clone, Copy)]\npub struct Vertex'):world.index("#[derive(Default)]\npub struct Mesh")]+'''
    pub struct Mesh { pub vertices:Vec<Vertex>, pub indices:Vec<u32>, pub scenery:Vec<Tile>,
       pub tiles:Vec<Tile>,pub glass_start:u32,pub cut:u32,pub casters:Range<u32> }
}
mod render {
    use metal::*;
    pub fn buffer(_: &DeviceRef, _: &[u8]) -> Option<Buffer> {unimplemented!()}
    pub fn shared(_: &DeviceRef, _: u64) -> Result<Buffer,String> {unimplemented!()}
}
mod lab218 {
    #[derive(Clone,Copy,PartialEq)]
    pub enum Arm{A,VS,VO,V,G}
    pub fn arm()->Arm{unimplemented!()}
    pub struct Stats { pub batches:u32,pub selected:u64,pub rejected:u32,pub triangles:u64 }
}
mod geometry;
mod scene {
    use super::{geometry::{self, Geometry},world::Tile};
    use std::ops::Range;
    use metal::*;
    use glam::{Mat4,Vec3,Vec4};
    struct Scene{experiment218:super::lab218::Stats,city:Vec<Geometry>,receipt219:Option<geometry::v219::Receipt>,edges219:geometry::v219::Edges}
    struct Pose{p:Vec3}
    struct Uniforms{vp:[f32;16],origin:[f32;4],atmosphere:[f32;4]}
    struct View{preview:bool,map:bool,vp:Mat4}
    struct Pipes{facade:RenderPipelineState}
    type Encoder=RenderCommandEncoderRef;
'''+planes+subset+'''
    impl Scene {
        fn snapshot(&mut self,e:&Encoder,s:&Pose,v:&View,u:&Uniforms,eye:Vec3,
            map:bool,measured:bool,town:&RenderPipelineState,pipes:&Pipes,detail:f32) {
            let absolute=s.p+eye;
'''+gates+city+'''
        }
    }
}
''')
    command=[rust/"rustc","--edition=2021","--crate-type=lib","--emit=metadata","check.rs"]
    for name in ["glam","metal","bytemuck","sky_world","serde_json","flate2"]:
        lib=sorted((build/name.replace("sky_world","sky-world")).glob("*/out/lib"+name+"-*.rmeta"))[0]
        command+=["--extern",f"{name}={lib}"]
    for folder in build.glob("*/*/out"):
        command+=["-L","dependency="+str(folder)]
    subprocess.run(command,cwd=unit,check=True)
    print("Host Metal metadata: upload, survey, subset, gates, planner and submit fragments PASS")
