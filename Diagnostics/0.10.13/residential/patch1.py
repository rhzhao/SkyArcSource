from pathlib import Path
def edit(path,*pairs):
 s=Path(path).read_text()
 for a,b in pairs:
  assert s.count(a)==1,a
  s=s.replace(a,b)
 Path(path).write_text(s)
edit("graphics/native_shaders.rs",('        fs::write(dir.join(format!("{name}.metal")), compile(&scene(rt), rt)).unwrap();','''        let original = compile(&scene(rt), rt);
        fs::write(dir.join(format!("{name}.metal")), &original).unwrap();
        if rt {
            // Same Naga body and RT calls. Only whole-component reads are fixed.
            // Keep the original library (including its vertex functions) intact.
            let mut city = original.replacen("using metal::uint;", r#"using metal::uint;
constant float skySunGain [[function_constant(0)]];
constant float skyLookBits [[function_constant(1)]];
constant float skyReflected [[function_constant(2)]];"#,1);
            for (uniform, value) in [
                ("sun.w", "skySunGain"), ("canopy_origin.w", "skyLookBits"),
                ("origin.w", "skyReflected"), ("optics.x", "1.0f"), ("optics.y", "1.0f"),
            ] {
                let from = format!(" = g.{uniform};");
                assert!(city.contains(&from),"missing {from}");
                city = city.replace(&from,&format!(" = {value};"));
            }
            fs::write(dir.join("city.metal"), city).unwrap();
        }'''))
edit("graphics/src/apple/pipeline.rs",('    let p = RenderPipelineDescriptor::new();','''    make_pair(d,lib,vs,fs,alpha,lib,None)
}
pub(super) fn specialized(d:&DeviceRef,base:&LibraryRef,fragment:&LibraryRef,vs:&str,fs:&str,values:FunctionConstantValues)->Result<Pipe,String>{
    make_pair(d,base,vs,fs,false,fragment,Some(values))
}
fn make_pair(d:&DeviceRef,lib:&LibraryRef,vs:&str,fs:&str,alpha:bool,fragment:&LibraryRef,values:Option<FunctionConstantValues>)->Result<Pipe,String>{
    let p = RenderPipelineDescriptor::new();'''),('lib.get_function(fs, None)?','fragment.get_function(fs, values)?'))
edit("graphics/src/apple/mod.rs",("mod ui;","mod ui;\nmod urban;\nmod frustum;"))
edit("graphics/src/apple/geometry.rs",("    pub facade: bool,","    pub facade: bool,\n    pub frustum: Option<super::frustum::Frustum>,"),("        let count = m.vertices.len();","        let frustum=facade.then(||super::frustum::Frustum::new(&m));\n        let count = m.vertices.len();"),("            above_water,","            above_water,\n            frustum,"))
