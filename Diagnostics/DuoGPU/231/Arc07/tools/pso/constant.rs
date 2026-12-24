use metal::*;
use std::{fs::read_to_string,time::Instant};
fn test(d:&DeviceRef,vs:&FunctionRef,lib:&LibraryRef,entry:&str,mode:Option<bool>)->Result<(u128,u128),String>{
    let t=Instant::now();
    let constants=mode.map(|value|{
        let v=FunctionConstantValues::new();
        v.set_constant_value_at_index((&value as *const bool).cast(), MTLDataType::Bool,231);v
    });
    let fs=lib.get_function(entry,constants)?;
    let make=t.elapsed().as_micros();
    let p=RenderPipelineDescriptor::new();
    p.set_vertex_function(Some(vs));
    p.set_fragment_function(Some(&fs));
    p.set_depth_attachment_pixel_format(MTLPixelFormat::Depth32Float);
    p.color_attachments().object_at(0).unwrap().set_pixel_format(MTLPixelFormat::BGRA8Unorm_sRGB);
    use MTLVertexFormat::*;
    let vd=VertexDescriptor::new();
    let l=vd.layouts().object_at(0).unwrap();
    l.set_stride(24);l.set_step_function(MTLVertexStepFunction::PerVertex);
    for (i,(fmt,offset)) in [(Float3,0),(Char4,12),(Float,16),(Short2,20)].into_iter().enumerate(){
        let a=vd.attributes().object_at(i as u64).unwrap();a.set_buffer_index(0);a.set_offset(offset);a.set_format(fmt);
    }
    p.set_vertex_descriptor(Some(vd));
    let tl=Instant::now();let _pso=d.new_render_pipeline_state(&p)?;Ok((make,tl.elapsed().as_micros()))
}
fn main()->Result<(),String>{
    let d=Device::system_default().unwrap();let opt=CompileOptions::new();
    eprintln!("{} Rust host PSO creation only, no GPU dispatch",d.name());
    println!("library,mode,function,keep31,lib_us,function_us,link_us");
    for name in ["daylight","clear_dusk"]{
        let baseline=read_to_string(format!("work/f231/graphics/src/apple/bench219/F/{name}.metal")).unwrap();
        let t=Instant::now();let base=d.new_library_with_source(&baseline,&opt)?;let us=t.elapsed().as_micros();
        let vs=base.get_function("facade_vs",None)?;
        let (fn_us,link_us)=test(&d,&vs,&base,"facade_fs",None)?;
        println!("{name},F,facade_fs,,{us},{fn_us},{link_us}");
        for arm in ["COPY","TRUE","FALSE","FC"]{
            let source=read_to_string(format!("jobs/B2/constants/out/{name}-{arm}.metal")).unwrap();
            assert_eq!(source.get(..baseline.trim_end().len()),Some(baseline.trim_end()));
            let t=Instant::now();let lib=d.new_library_with_source(&source,&opt)?;let us=t.elapsed().as_micros();
            let states=if arm=="FC"{vec![Some(true),Some(false)]}else{vec![None]};
            for m in states {
                let (f,p)=test(&d,&vs,&lib,"n01_facade_fs",m)?;
                println!("{name},{arm},n01_facade_fs,{m:?},{us},{f},{p}");
            }
            if arm=="FC"{
                let absent=lib.get_function("n01_facade_fs",Some(FunctionConstantValues::new()));
                eprintln!("{name} missing constant rejected={} {:?}",absent.is_err(),absent.err().map(|s|s.chars().take(230).collect::<String>()));
            }
        }
    }
    Ok(())
}
