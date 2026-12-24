use metal::*;
use std::{fs::read_to_string,env};
fn pso(d:&DeviceRef,lib:&LibraryRef,vs:&str,fs:&str,fmt:&[MTLPixelFormat],stencil:bool)->Result<(),String>{
    use MTLPixelFormat::*;
    let p=RenderPipelineDescriptor::new();
    p.set_label(&format!("{vs}+{fs}"));
    p.set_vertex_function(Some(&*lib.get_function(vs,None)?));
    p.set_fragment_function(Some(&*lib.get_function(fs,None)?));
    if stencil {p.set_depth_attachment_pixel_format(Depth32Float_Stencil8);p.set_stencil_attachment_pixel_format(Depth32Float_Stencil8)}
    else {p.set_depth_attachment_pixel_format(Depth32Float)}
    for (i,&fmt) in fmt.iter().enumerate(){p.color_attachments().object_at(i as u64).unwrap().set_pixel_format(fmt);}
    if vs=="facade_vs"{
        use MTLVertexFormat::*;
        let vd=VertexDescriptor::new();let l=vd.layouts().object_at(0).unwrap();l.set_stride(24);l.set_step_function(MTLVertexStepFunction::PerVertex);
        for (i,(fmt,offset)) in [(Float3,0),(Char4,12),(Float,16),(Short2,20)].into_iter().enumerate(){
            let a=vd.attributes().object_at(i as u64).unwrap();a.set_buffer_index(0);a.set_offset(offset);a.set_format(fmt);
        }
        p.set_vertex_descriptor(Some(vd));
    }
    d.new_render_pipeline_state(&p).map(|_|())
}
fn main()->Result<(),String>{
    let d=Device::system_default().unwrap();let opt=CompileOptions::new();
    let args=env::args().collect::<Vec<_>>();let mode=args[1].as_str();let file=&args[2];let source=read_to_string(file).unwrap();
    println!("{file} {} PSO check only",d.name());
    let lib=d.new_library_with_source(&source,&opt)?;
    use MTLPixelFormat::*;
    let c=BGRA8Unorm_sRGB;
    match mode{
        "x1"=>{
            for (v,f,s) in [("facade_vs","x1_capture",true),("x1_screen","x1_resolve",false),("x1_screen","x1_record_only",false)]{
                let formats=if s{vec![c,RGBA32Uint]}else{vec![c]};
                pso(&d,&lib,v,f,&formats,false)?;
                println!("OK {v} {f} {formats:?}");
            }
        }
        "x2"=>{
            let exact=[c,RGBA32Float,RGBA32Float,RGBA32Float,RG32Float];
            let folded=[c,R32Float,R32Float,RGBA16Float,RG16Snorm];
            for (v,f,formats) in [("facade_vs","x2_store60",exact),("x2_screen","x2_empty60",exact),("x2_screen","x2_resolve60",exact),
                ("facade_vs","x2_store24",folded),("x2_screen","x2_resolve24",folded)]{
                pso(&d,&lib,v,f,&formats,true)?;
                println!("OK {v} {f} {formats:?}");
            }
        },
        "x3"=>{
            for (i,name) in ["classify_and_count","prefix_sum_and_indirect","compact_worklist","noop_writeback","shade_bucket"].iter().enumerate(){
                let fs=format!("x3_{name}_v2");
                for j in 0..(if i>2{5u32}else{1u32}){
                    let c=FunctionConstantValues::new();
                    let v=true;let noop=i==3;let probe=false;
                    c.set_constant_value_at_index((&v as *const bool).cast(),MTLDataType::Bool,0);
                    c.set_constant_value_at_index((&j as *const u32).cast(),MTLDataType::UInt,1);
                    c.set_constant_value_at_index((&noop as *const bool).cast(),MTLDataType::Bool,2);
                    c.set_constant_value_at_index((&probe as *const bool).cast(),MTLDataType::Bool,3);
                    let fun=lib.get_function(&fs,if i==2{None}else{Some(c)})?;
                    let ps=d.new_compute_pipeline_state_with_function(&fun)?;
                    println!("OK {fs} {j} {} {}",ps.thread_execution_width(),ps.max_total_threads_per_threadgroup());
                }
            }
        }
        _=>panic!("unknown"),
    }
    Ok(())
}
