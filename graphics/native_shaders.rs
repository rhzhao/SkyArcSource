//! Compile the same surveyed materials as Dev to MSL on the build host.
//! Replace the intersection providers *before* parsing. Never ship the Dev
//! traversal functions, even in a pipeline compiled for a device without RT.
use naga::back::msl;
use std::{fs,path::PathBuf};

fn shader(name:&str)->String{
 let path=format!("shaders/{name}.wgsl");
 println!("cargo:rerun-if-changed={path}");
 fs::read_to_string(path).unwrap()
}
fn section<'a>(s:&'a str,start:&str,end:&str)->&'a str{
 let tail=&s[s.find(start).unwrap_or_else(||panic!("missing {start}"))..];
 &tail[..tail.find(end).unwrap_or_else(||panic!("missing {end}"))]
}
fn scene(rt:bool)->String{
 let city=shader("city_rays");
 let sun=shader("sun");
 let reflections=shader("reflections");
 let mut source=String::new();
 for name in ["waves","common","radiance","grove"]{source.push_str(&shader(name));}
 source.push_str(&city[..city.find("fn city_query(").unwrap()]);
 source.push_str(&city[city.find("fn building_light(").unwrap()..]);
 source.push_str(section(&reflections,"@group(0) @binding(9)","fn flight_hit("));
 source.push_str(section(&sun,"fn fuselage_sun(","fn ridge_eclipse("));
 source.push_str(section(&sun,"fn crown_angle(","fn crown_sun("));
 if rt{
 source.push_str(r#"
 @group(0) @binding(10) var<uniform> nativeScene:vec4f;
 @group(0) @binding(11) var<storage,read> surfaceColors:array<vec4f>;
 fn nativeHit(rayStart:vec3f,rayVector:vec3f,rayBound:f32)->vec2f{
   return nativeScene.xy;
 }
 fn material(index:f32)->vec4f{return surfaceColors[u32(index)];}
 "#);
 }else{
 source.push_str(r#"
 fn nativeHit(rayStart:vec3f,rayVector:vec3f,rayBound:f32)->vec2f{return vec2f(rayBound,-1.);}
 fn material(index:f32)->vec4f{return vec4f(0.);}
 "#);
 }
 source.push_str(include_str!("src/apple/lighting.wgsl"));
 source.push_str(section(&reflections,"let h=p+hi*r;","    }\n    if t>=best.d"));
 source.push_str("}\n");
 for name in ["district","vapour","air","scene","traffic","spray","deck"]{source.push_str(&shader(name));}
 // Naga flattens the trail struct and the following sample into one
 // stage_in struct. Give the second set unique Metal member names.
 for word in ["anchor","track","flow"] {
  for prefix in ["@location(3) ","@location(4) ","@location(5) ",&format!("prev.{word},")] {
   let original=format!("{prefix}{word}:vec4f");
   if source.contains(&original){ source=source.replace(&original,&format!("{prefix}next_{word}:vec4f")); }
  }
  source=source.replace(&format!("prev.{word},{word},"),&format!("prev.{word},next_{word},"));
 }
 source=source.replace("if anchor.w-prev.anchor.w","if next_anchor.w-prev.anchor.w");
 for (from,to) in [
 ("arrayLength(&blocks)", "u32(g.canopy_origin.x)"),
 ("let layers=select(c.yw,c.xz,g.sun.w>.5);","let layers=vec2f(periodShade(p,select(c.y,c.x,g.sun.w>.5)),select(c.w,c.z,g.sun.w>.5));"),
 ("let shade=select(fract(v.c.w)*2.,floor(v.c.w)/255.,g.sun.w>.5);","let shade=periodShade(v.p,select(fract(v.c.w)*2.,floor(v.c.w)/255.,g.sun.w>.5));"),
 ("select(v.c.y,v.c.x,g.sun.w>.5)","periodShade(v.p,select(v.c.y,v.c.x,g.sun.w>.5))"),
 ("if v.c.w<=-1.", "if v.c.w<=-1. && !sunset()"),
 ("flight_hit(6u,g.origin.xyz+s.p,rayIn,g.sun.xyz,Bounce(depth/max(.42,-rayIn.y)+.24,vec3f(0.),0.),false)", "reefHit(g.origin.xyz+s.p,rayIn,depth/max(.42,-rayIn.y)+.24)")
 ]{assert!(source.contains(from),"shader interface drift: {from}");source=source.replace(from,to);}
 source
}
fn compile(source:&str,post:bool,rt:bool)->String{
 let module=naga::front::wgsl::parse_str(source).unwrap_or_else(|e|panic!("{}",e.emit_to_string(source)));
 let info=naga::valid::Validator::new(naga::valid::ValidationFlags::all(),naga::valid::Capabilities::empty()).validate(&module).unwrap_or_else(|e|panic!("{}",e.emit_to_string(source)));
 let mut options=msl::Options{lang_version:(2,4),fake_missing_bindings:false,..Default::default()};
 let mut resources=msl::EntryPointResources{sizes_buffer:Some(20),..Default::default()};
 for (_,var) in module.global_variables.iter(){
  let Some(key)=&var.binding else{continue};
  let mut dest=msl::BindTarget::default();
  let name=var.name.as_deref().unwrap();
  match name {
   "g"=>dest.buffer=Some(1),
   "nativeScene"=>dest.buffer=Some(2),
   "surfaceColors"=>dest.buffer=Some(3),
   "blocks"=>dest.buffer=Some(4),
   "repeat_samp"|"linear_sampler"=>dest.sampler=Some(msl::BindSamplerTarget::Resource(0)),
   "shadow_sampler"=>dest.sampler=Some(msl::BindSamplerTarget::Resource(1)),
   "frame_tex"=>dest.texture=Some(0),
   _=>dest.texture=Some(["noise_tex","height_tex","letters","grove_atlas","ridge_mask","shadow_tex","sky_volume","district_depth","reflected"].iter().position(|&s|s==name).unwrap_or_else(||panic!("unknown binding {name}")) as u8)
  }
  resources.resources.insert(key.clone(),dest);
 }
 for entry in &module.entry_points{options.per_entry_point_map.insert(entry.name.clone(),resources.clone());}
 let (mut out,ti)=msl::write_string(&module,&info,&options,&msl::PipelineOptions{vertex_pulling_transform:false,..Default::default()}).unwrap();
 for (ep,actual) in module.entry_points.iter().zip(ti.entry_point_names){assert_eq!(ep.name,actual.unwrap());}
 if rt{
  out=out.replace("constant metal::float4& nativeScene","metal::raytracing::primitive_acceleration_structure nativeScene");
  let start=out.find(" nativeHit(").unwrap();
  let body=start+out[start..].find('{').unwrap()+1;
  let end=body+out[body..].find('}').unwrap();
  out.replace_range(body..end,include_str!("src/apple/intersection.metal"));
  out.insert_str(0,"#include <metal_raytracing>\n");
 }
 let _=post;
 out
}
pub(super) fn generate(){
 println!("cargo:rerun-if-changed=src/apple/lighting.wgsl");
 println!("cargo:rerun-if-changed=src/apple/intersection.metal");
 let dir=PathBuf::from(std::env::var_os("OUT_DIR").unwrap());
 for (name,rt) in [("apple",false),("hardware",true)]{
  fs::write(dir.join(format!("{name}.metal")),compile(&scene(rt),false,rt)).unwrap();
 }
 fs::write(dir.join("post.metal"),compile(&shader("post"),true,false)).unwrap();
}
